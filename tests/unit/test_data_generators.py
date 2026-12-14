import json
from collections import Counter

from scripts import generate_all
from src import config
from src.data_access import load_catalog, load_failure_days, load_json, load_kb_chunks


def test_catalog_counts_and_pins():
    cat = load_catalog()
    assert len(cat) == 1200
    assert len({t.test_id for t in cat}) == 1200
    c = Counter(t.subsystem for t in cat)
    assert c["COEX_PTA"] == 220 and c["BLE_ACL_LINK"] == 260 and c["BLE_GATT"] == 180
    assert any(t.test_id == "TC_BLE_CONN_0412" and t.subsystem == "BLE_ACL_LINK" for t in cat)
    assert sum(t.mandatory_oem_compliance for t in cat) == 36
    assert sum(t.escaped_defect_id is not None for t in cat) == 10


def test_history_is_30_run_window():
    days = load_failure_days()
    assert all(1 <= d <= config.HISTORY_RUNS for v in days.values() for d in v)
    assert sum(1 for v in days.values() if v) > 100


def test_kb_chunks_have_ids_and_text():
    chunks = load_kb_chunks()
    assert len(chunks) >= 20
    assert any(c["chunk_id"] == "core_v4_partE_7.8.12" for c in chunks)
    assert all(c["text"] and c["section"] and "verified" in c for c in chunks)
    # unchecked chunks must say so: verified chunks name their source, unverified ones explain why
    assert all(c["verified_against"] for c in chunks if c["verified"])
    assert all(c["provenance"] for c in chunks if not c["verified"])
    assert {c["chunk_id"] for c in chunks if not c["verified"]} == {"core_v6_partA_rf", "coex_pta_overview", "a2dp_v1.3_sbc_streaming"}


def test_jira_history_has_anchor_tickets():
    ids = {t["jira_id"] for t in load_json("jira_history.json")}
    assert {"WCONN-312", "WCONN-418", "WCONN-355"} <= ids


def test_sample_prs_present():
    for pr in ("PR-101", "PR-102", "PR-103"):
        meta = json.loads((config.SAMPLE_PR_DIR / pr / "meta.json").read_text())
        assert meta["pr_id"] == pr and (config.SAMPLE_PR_DIR / pr / "change.diff").exists()
    assert len(list((config.DATA_DIR / "eval_prs").glob("PR-E*"))) == 17


def test_regeneration_is_identical():
    """Acceptance: re-running the generators reproduces the committed files (sqlite compared by content)."""
    files = generate_all.build_all()
    for rel, data in files.items():
        old = (config.ROOT / rel).read_bytes()
        assert generate_all.same(rel, data, old), rel
    assert generate_all.main(["--check"]) == 0
