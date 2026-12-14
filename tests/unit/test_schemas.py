import pytest
from pydantic import ValidationError

from src import config
from src.schemas import (
    Claim,
    Classification,
    ConfidenceBreakdown,
    DiffHunk,
    DraftJiraTicket,
    FailureFacts,
    GateStatus,
    PRDiffPayload,
    RCATriageAssessment,
    SelectedTestPlan,
    VerifiedTriageResult,
)


def hunk(**kw):
    base = dict(file="hci_acl.c", header="@@ -1 +1 @@ f()", function="f", added=["x"], removed=["y"])
    base.update(kw)
    return DiffHunk(**base)


def facts(**kw):
    base = dict(test_id="TC_BLE_CONN_0412", subsystem="BLE_ACL_LINK", hci_status_code="0x08",
                hci_status_name="Connection Timeout", conn_interval_ms=7.5, peripheral_latency=0,
                supervision_timeout_ms=100, rssi_dbm=-84, pta_denials_per_s=19, assert_location=None,
                raw_log_path="runs/x/hci.log", log_line_refs=(412, 418, 431))
    base.update(kw)
    return FailureFacts(**base)


# --- I1
def test_i1_valid():
    p = PRDiffPayload(pr_id="PR-1", changed_files=["hci_acl.c"], diff_hunks=[hunk()])
    assert p.pr_id == "PR-1"


@pytest.mark.parametrize("kw", [
    dict(changed_files=[]), dict(diff_hunks=[]), dict(pr_id=""),
    dict(diff_hunks=[hunk(file="other.c")]),
    dict(diff_hunks=[hunk(added=[], removed=[])]),
])
def test_i1_invalid(kw):
    base = dict(pr_id="PR-1", changed_files=["hci_acl.c"], diff_hunks=[hunk()])
    base.update(kw)
    with pytest.raises(ValidationError):
        PRDiffPayload(**base)


# --- I2
def test_i2_valid_and_savings():
    plan = SelectedTestPlan(selected_test_ids=["a"], deferred_test_ids=[], skipped_count=3, scores={"a": 0.9},
                            rationale={"a": "r"}, est_box_hours_full=10, est_box_hours_selected=2,
                            llm_mode_used="offline")
    assert plan.box_hours_saved_pct == pytest.approx(0.8)


def test_i2_missing_field():
    with pytest.raises(ValidationError):
        SelectedTestPlan(selected_test_ids=[], deferred_test_ids=[], skipped_count=0, scores={}, rationale={},
                         est_box_hours_full=1, est_box_hours_selected=1)


# --- I3
def test_i3_valid_normalises_code():
    assert facts(hci_status_code="0x3e").hci_status_code == "0x3E"


def test_i3_invalid_code():
    with pytest.raises(ValidationError):
        facts(hci_status_code="8")


def test_i3_frozen_mutation_raises():
    f = facts()
    with pytest.raises(ValidationError):
        f.rssi_dbm = -10
    with pytest.raises(AttributeError):
        f.log_line_refs.append(1)  # tuple: no append


def test_i3_optional_fields_for_crash_dump():
    f = FailureFacts(test_id="t", subsystem="BLE_GATT", raw_log_path="p", assert_location="ble_gatt_server.c:287")
    assert f.hci_status_code is None


# --- I4 / I5 / I6
def breakdown():
    return ConfidenceBreakdown(retrieval=0.8, grounding=1.0, rule_agreement=1.0)


def test_i4_rejects_bad_classification():
    with pytest.raises(ValidationError):
        RCATriageAssessment(classification="MAYBE", root_cause_hypothesis="h", confidence=0.5,
                            confidence_breakdown=breakdown())


def test_i4_confidence_range():
    with pytest.raises(ValidationError):
        RCATriageAssessment(classification="NEW_DEFECT", root_cause_hypothesis="h", confidence=1.5,
                            confidence_breakdown=breakdown())


def draft():
    return DraftJiraTicket(summary="s", priority="P1-High", severity="Major", component="FW",
                           repro_steps=["a"], evidence_block="e", claims=[Claim(kind="hci_status", value="0x08")])


def test_i5_claim_kind_validated():
    with pytest.raises(ValidationError):
        Claim(kind="vibes", value="x")


def test_i6_ready_requires_ticket():
    with pytest.raises(ValidationError):
        VerifiedTriageResult(gate_status=GateStatus.READY_FOR_FILING, citation_check_passed=True,
                             classification=Classification.NEW_DEFECT, confidence=0.9,
                             confidence_breakdown=breakdown())


def test_i6_blocked_cannot_carry_approved_ticket():
    with pytest.raises(ValidationError):
        VerifiedTriageResult(gate_status=GateStatus.NEEDS_ENGINEER_TRIAGE, citation_check_passed=False,
                             violation_reasons=["x"], approved_ticket=draft(),
                             classification=Classification.AMBIGUOUS, confidence=0.1,
                             confidence_breakdown=breakdown())


def test_i6_ready_ok():
    r = VerifiedTriageResult(gate_status=GateStatus.READY_FOR_FILING, citation_check_passed=True,
                             approved_ticket=draft(), classification=Classification.NEW_DEFECT,
                             confidence=0.9, confidence_breakdown=breakdown())
    assert r.gate_status == GateStatus.READY_FOR_FILING


def test_config_thresholds_match_design():
    assert config.TIER_CRITICAL_MIN == 0.65 and config.TIER_MEDIUM_MIN == 0.35
    assert config.COMPLIANCE_FLOOR == 0.65
    assert (config.DUPLICATE_MIN_SIMILARITY, config.AMBIGUOUS_MIN_SIMILARITY) == (0.85, 0.65)
    assert sum(config.RISK_WEIGHTS.values()) == pytest.approx(1.0)
    assert sum(config.CONFIDENCE_WEIGHTS.values()) == pytest.approx(1.0)
