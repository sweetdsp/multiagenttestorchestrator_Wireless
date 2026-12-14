import json

import pytest

from src import config
from src.agents.diff_risk import DiffRiskAgent, tier_of
from src.data_access import load_catalog
from src.diff_parser import DiffParseError, parse_unified_diff


@pytest.fixture(scope="module")
def agent():
    return DiffRiskAgent()


def load_pr(pr):
    d = config.SAMPLE_PR_DIR / pr
    meta = json.loads((d / "meta.json").read_text())
    return parse_unified_diff(pr, (d / "change.diff").read_text(), meta["author_notes"]), meta


@pytest.mark.parametrize("pr,count", [("PR-101", 168), ("PR-102", 214), ("PR-103", 142)])
def test_named_prs_select_exact_counts(agent, pr, count):
    payload, meta = load_pr(pr)
    plan = agent.run(payload)
    assert len(plan.selected_test_ids) == count
    assert meta["fault"]["test_id"] in plan.selected_test_ids
    assert plan.llm_mode_used == "offline"
    assert len(plan.selected_test_ids) + len(plan.deferred_test_ids) + plan.skipped_count == 1200
    assert 0.75 < plan.box_hours_saved_pct < 0.92


def test_compliance_tests_always_selected(agent):
    floor_ids = {t.test_id for t in load_catalog() if t.floor_applies}
    assert len(floor_ids) == 46
    for pr in ("PR-101", "PR-102", "PR-103"):
        plan = agent.run(load_pr(pr)[0])
        assert floor_ids <= set(plan.selected_test_ids)
        assert all(plan.scores[t] >= config.COMPLIANCE_FLOOR for t in floor_ids)


def test_tier_boundaries():
    assert tier_of(0.65) == "critical" and tier_of(0.6499) == "medium"
    assert tier_of(0.35) == "medium" and tier_of(0.3499) == "low"


def test_rationale_explains_terms(agent):
    plan = agent.run(load_pr("PR-101")[0])
    r = plan.rationale[plan.selected_test_ids[0]]
    assert "D=" in r and "H=" in r and "E=" in r and "C=" in r and "R=" in r


def test_parser_extracts_function_and_file():
    p, _ = load_pr("PR-101")
    assert p.changed_files == ["hci_acl.c"]
    assert p.diff_hunks[0].function == "hci_acl_default_conn_params"
    assert any("supervision_timeout" in a for a in p.diff_hunks[0].added)


@pytest.mark.parametrize("text", ["", "   \n", "not a diff at all", "--- a/x.c\n+++ b/x.c\n"])
def test_empty_or_unparsable_diff_halts(text):
    with pytest.raises((DiffParseError, ValueError)):
        parse_unified_diff("PR-X", text)
