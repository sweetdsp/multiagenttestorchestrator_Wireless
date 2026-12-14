import json

import pytest
from pydantic import ValidationError

from src import config
from src.agents.diff_risk import DiffRiskAgent
from src.diff_parser import parse_unified_diff
from src.tools.log_parsers import parse_crash_log, parse_hci_log, parse_pta_log, parse_run
from src.tools.sim_runner import WirelessSimRunner

GOLD = json.loads((config.DATA_DIR / "golden_eval_set.json").read_text())["fact_extraction"]


@pytest.mark.parametrize("case", GOLD, ids=lambda c: c["case_id"])
def test_fact_extraction_exact(case, tmp_path):
    """Acceptance: 15 / 15 labelled logs parse to exactly the expected values."""
    text = (config.ROOT / case["log"]).read_text()
    name = {"hci": "hci.log", "pta": "pta.log", "crash": "crash.log"}[case["format"]]
    (tmp_path / name).write_text(text)
    facts = parse_run(tmp_path)
    assert facts is not None
    got = facts.model_dump()
    for k, v in case["expected"].items():
        if k == "log_line_refs":
            assert list(got[k]) == v, k
        else:
            assert got[k] == v, f"{case['case_id']}: {k}: {got[k]!r} != {v!r}"


def test_passing_logs_yield_no_failure(tmp_path):
    from src.tools.sim_runner import render_hci_pass_log, render_pta_pass_log

    (tmp_path / "hci.log").write_text(render_hci_pass_log("T1", "BLE_ACL_LINK"))
    (tmp_path / "pta.log").write_text(render_pta_pass_log("T1", "COEX_PTA"))
    assert parse_run(tmp_path) is None


def test_pr101_facts_match_design_example(tmp_path):
    d = config.SAMPLE_PR_DIR / "PR-101"
    meta = json.loads((d / "meta.json").read_text())
    plan = DiffRiskAgent().run(parse_unified_diff("PR-101", (d / "change.diff").read_text()))
    res = WirelessSimRunner().run(plan, meta["fault"], tmp_path / "PR-101")
    assert res.executed == 168 and res.failing_tests == ["TC_BLE_CONN_0412"]
    f = parse_run(tmp_path / "PR-101" / "TC_BLE_CONN_0412")
    assert (f.hci_status_code, f.hci_status_name) == ("0x08", "Connection Timeout")
    assert (f.conn_interval_ms, f.peripheral_latency, f.supervision_timeout_ms) == (7.5, 0, 100.0)
    assert (f.rssi_dbm, f.pta_denials_per_s) == (-84, 19)
    assert f.log_line_refs == (412, 418, 431) and f.assert_location is None
    with pytest.raises(ValidationError):
        f.rssi_dbm = 0  # frozen


def test_fault_not_injected_when_test_not_selected(tmp_path):
    d = config.SAMPLE_PR_DIR / "PR-101"
    plan = DiffRiskAgent().run(parse_unified_diff("PR-101", (d / "change.diff").read_text()))
    res = WirelessSimRunner().run(plan, {**json.loads((d / "meta.json").read_text())["fault"], "test_id": "NOT_SELECTED"}, tmp_path)
    assert not res.fault_injected and res.failing_tests == []


def test_pr103_crash_facts(tmp_path):
    d = config.SAMPLE_PR_DIR / "PR-103"
    meta = json.loads((d / "meta.json").read_text())
    plan = DiffRiskAgent().run(parse_unified_diff("PR-103", (d / "change.diff").read_text()))
    WirelessSimRunner().run(plan, meta["fault"], tmp_path)
    f = parse_run(tmp_path / meta["fault"]["test_id"])
    assert f.assert_location == "ble_gatt_server.c:287" and "null_deref" in f.symptom and "large_write" in f.symptom


def test_parsers_ignore_garbage():
    assert parse_hci_log("garbage\nmore garbage\n")["failed"] is False
    assert parse_pta_log("nothing here\n")["failed"] is False
    assert parse_crash_log("no dump\n")["failed"] is False
