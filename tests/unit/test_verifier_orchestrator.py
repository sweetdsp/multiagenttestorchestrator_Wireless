import json

import pytest

from src import config
from src.agents.jira_copilot import JiraCopilotAgent
from src.agents.triage_rca import LogTriageRCAAgent
from src.agents.verifier import GuardrailVerifierAgent
from src.orchestrator import PipelineOrchestrator
from src.retrieval import Retriever
from src.schemas import DraftJiraTicket, FailureFacts, GateStatus, RCATriageAssessment
from tests.helpers import facts_for

GOLD = json.loads((config.DATA_DIR / "golden_eval_set.json").read_text())


@pytest.fixture(scope="module")
def verifier():
    return GuardrailVerifierAgent(retriever=Retriever())


def parts(case):
    return (DraftJiraTicket(**case["draft"]), FailureFacts(**{**case["facts"], "log_line_refs": tuple(case["facts"]["log_line_refs"])}),
            RCATriageAssessment(**case["assessment"]))


def test_clean_reference_draft_passes(verifier):
    r = verifier.verify(*parts(GOLD["clean_reference"]))
    assert r.gate_status == GateStatus.READY_FOR_FILING, r.violation_reasons
    assert r.approved_ticket is not None and r.citation_check_passed and not r.ungrounded_claims


@pytest.mark.parametrize("case", GOLD["citation_adversarial"], ids=lambda c: c["case_id"])
def test_adversarial_drafts_blocked_with_right_reason(verifier, case):
    """Acceptance: 5 / 5 adversarial drafts end NEEDS_ENGINEER_TRIAGE with the right violation reason."""
    r = verifier.verify(*parts(case))
    assert r.gate_status == GateStatus.NEEDS_ENGINEER_TRIAGE and r.approved_ticket is None
    assert any(case["expect"] in v for v in r.violation_reasons), r.violation_reasons
    assert r.ungrounded_claims


def test_free_text_hex_code_is_caught(verifier):
    case = GOLD["clean_reference"]
    d, f, a = parts(case)
    d = d.model_copy(update={"summary": d.summary + " (also 0x1F Unspecified Error)"})
    r = verifier.verify(d, f, a)
    assert r.gate_status == GateStatus.NEEDS_ENGINEER_TRIAGE and any("0x1F" in v for v in r.violation_reasons)


def test_low_confidence_blocks(verifier):
    d, f, a = parts(GOLD["clean_reference"])
    a = a.model_copy(update={"confidence_breakdown": a.confidence_breakdown.model_copy(update={"retrieval": 0.1, "rule_agreement": 0.5})})
    r = verifier.verify(d, f, a)
    assert r.confidence < config.CONFIDENCE_GATE
    assert any("below the 0.80 gate" in v for v in r.violation_reasons)


def test_confidence_recomputed_with_formula(verifier):
    r = verifier.verify(*parts(GOLD["clean_reference"]))
    bd = r.confidence_breakdown
    assert r.confidence == pytest.approx(0.4 * bd.retrieval + 0.4 * bd.grounding + 0.2 * bd.rule_agreement, abs=1e-3)


def test_real_drafts_have_no_ungrounded_claims_and_ambiguous_blocks(tmp_path, verifier):
    triage = LogTriageRCAAgent(retriever=verifier.retriever)
    for pr, gate in (("PR-101", GateStatus.READY_FOR_FILING), ("PR-102", GateStatus.READY_FOR_FILING), ("PR-103", GateStatus.NEEDS_ENGINEER_TRIAGE)):
        f = facts_for(pr, tmp_path)
        a = triage.run(f)
        r = verifier.verify(JiraCopilotAgent().run(f, a), f, a)
        assert r.gate_status == gate, (pr, r.violation_reasons)
        assert not r.ungrounded_claims
        if gate == GateStatus.NEEDS_ENGINEER_TRIAGE:
            assert "ambiguous band" in r.violation_reasons[0]


@pytest.mark.parametrize("pr,cls,gate", [("PR-101", "NEW_DEFECT", "READY_FOR_FILING"), ("PR-102", "DUPLICATE", "READY_FOR_FILING"),
                                         ("PR-103", "AMBIGUOUS", "NEEDS_ENGINEER_TRIAGE")])
def test_full_pipeline_end_to_end(tmp_path, pr, cls, gate):
    run = PipelineOrchestrator(runs_dir=tmp_path).run_pr_dir(config.SAMPLE_PR_DIR / pr)
    assert run.halted is None and run.fault_caught
    assert [s.contract for s in run.stages] == ["I1", "I2", "logs", "I3", "I4", "I5", "I6"]
    assert all(s.status == "ok" for s in run.stages)
    o = run.outcomes[0]
    assert o.verified.classification.value == cls and o.verified.gate_status.value == gate
    assert run.totals["tiers"] == {"offline": 0} or run.totals["calls"] == 0  # offline path makes no router calls


def test_pr101_matches_design_example(tmp_path):
    o = PipelineOrchestrator(runs_dir=tmp_path).run_pr_dir(config.SAMPLE_PR_DIR / "PR-101").outcomes[0]
    v = o.verified
    assert o.facts.log_line_refs == (412, 418, 431)
    assert v.approved_ticket.priority == "P1-High" and v.approved_ticket.component == "FW-BLE-Controller"
    assert v.approved_ticket.summary.startswith("[BLE/ACL] 0x08 Connection Timeout: LSTO at 100 ms minimum")
    assert v.duplicate_candidates[0].jira_id == "WCONN-418" and v.duplicate_candidates[0].similarity < config.AMBIGUOUS_MIN_SIMILARITY
    assert v.confidence >= config.CONFIDENCE_GATE


def test_empty_diff_halts_with_validation_error(tmp_path):
    d = tmp_path / "PR-X"
    d.mkdir()
    (d / "change.diff").write_text("")
    (d / "meta.json").write_text(json.dumps({"pr_id": "PR-X", "diff_file": "change.diff", "author_notes": ""}))
    run = PipelineOrchestrator(runs_dir=tmp_path / "runs").run_pr_dir(d)
    assert run.halted and "validation" in run.halted.lower() and run.plan is None


def test_missed_fault_reports_no_failure(tmp_path):
    run = PipelineOrchestrator(runs_dir=tmp_path).run_pr_dir(config.DATA_DIR / "eval_prs" / "PR-E17")
    assert run.fault_caught is False and run.halted and "not caught" in run.halted
