import pytest

from src.agents.jira_copilot import JiraCopilotAgent
from src.agents.triage_rca import LogTriageRCAAgent, compute_confidence
from src.retrieval import Retriever
from src.schemas import Classification
from tests.helpers import facts_for


@pytest.fixture(scope="module")
def triage():
    return LogTriageRCAAgent(retriever=Retriever())


@pytest.mark.parametrize("pr,cls,top", [("PR-101", Classification.NEW_DEFECT, "WCONN-418"),
                                        ("PR-102", Classification.DUPLICATE, "WCONN-312"),
                                        ("PR-103", Classification.AMBIGUOUS, "WCONN-355")])
def test_phase6_acceptance_classes(triage, tmp_path, pr, cls, top):
    a = triage.run(facts_for(pr, tmp_path))
    assert a.classification == cls
    assert a.duplicate_candidates[0].jira_id == top
    assert a.spec_citations, "every RCA cites at least one retrieved clause"


def test_pr101_rca_reasoning_matches_design(triage, tmp_path):
    a = triage.run(facts_for("PR-101", tmp_path))
    h = a.root_cause_hypothesis
    assert "spec minimum of 100 ms" in h and "about 13 consecutive missed connection events" in h
    assert "-84 dBm" in h and "19 PTA denials per second" in h and "0x08" in h
    cites = {c.chunk_id for c in a.spec_citations}
    assert {"core_v4_partE_7.8.12", "core_v6_partB_4.5.2", "core_v1_partF_0x08"} <= cites
    quote = next(c.text for c in a.spec_citations if c.chunk_id == "core_v4_partE_7.8.12")
    assert "Supervision_Timeout range 0x000A to 0x0C80 (100 ms to 32 s)" in quote


def test_confidence_formula_and_llm_never_sets_it():
    c, bd = compute_confidence(0.82, 1.0, 1.0)
    assert c == pytest.approx(0.4 * 0.82 + 0.4 * 1.0 + 0.2 * 1.0)
    assert bd.rule_agreement == 1.0


def test_retrieval_failure_policy(tmp_path):
    class Broken(Retriever):
        def search_kb(self, *a, **k):
            raise RuntimeError("index down")

    a = LogTriageRCAAgent(retriever=Broken()).run(facts_for("PR-101", tmp_path))
    assert a.classification == Classification.AMBIGUOUS and a.confidence == 0.0


def test_copilot_drafts_grounded_claims(triage, tmp_path):
    f = facts_for("PR-101", tmp_path)
    d = JiraCopilotAgent().run(f, triage.run(f))
    assert d.summary.startswith("[BLE/ACL] 0x08 Connection Timeout: LSTO at 100 ms minimum")
    assert (d.priority, d.component, d.linked_issue_id) == ("P1-High", "FW-BLE-Controller", None)
    kinds = {c.kind for c in d.claims}
    assert {"hci_status", "metric", "spec_quote"} <= kinds
    assert f.raw_log_path in d.evidence_block and len(d.repro_steps) >= 4


def test_copilot_links_duplicate_and_not_ambiguous(triage, tmp_path):
    f2 = facts_for("PR-102", tmp_path)
    d2 = JiraCopilotAgent().run(f2, triage.run(f2))
    assert d2.linked_issue_id == "WCONN-312" and any(c.kind == "duplicate_ref" for c in d2.claims)
    f3 = facts_for("PR-103", tmp_path)
    d3 = JiraCopilotAgent().run(f3, triage.run(f3))
    assert d3.linked_issue_id is None and d3.priority == "P1-High" and "ble_gatt_server.c:287" in d3.summary
