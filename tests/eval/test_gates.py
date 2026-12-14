"""Golden gates (design Section 5). `pytest tests/eval` fails the build if any gate misses."""

import pytest

from src import config
from src.evaluation import run_all


@pytest.fixture(scope="module")
def report():
    return run_all()


def gate(report, name):
    return next(g for g in report.gates if g.name == name)


def test_60_labelled_cases(report):
    assert report.total_cases == 60


def test_selection_recall(report):
    g = gate(report, "Test selection recall")
    assert g.passed, g.failures
    assert g.cases == 20


def test_cycle_time_median_in_band(report):
    g = gate(report, "Cycle-time savings")
    lo, hi = config.EVAL_GATES["cycle_time_median_range"]
    assert lo <= g.extra["median"] <= hi, g.value


def test_fact_extraction_15_of_15(report):
    g = gate(report, "Fact extraction")
    assert g.passed and g.value == "15 / 15", g.failures


def test_duplicate_triage(report):
    g = gate(report, "Duplicate triage")
    assert g.passed, g.failures
    assert g.extra["dup_as_new"] == 0


def test_citation_grounding(report):
    g = gate(report, "Citation grounding")
    assert g.passed, g.failures
    assert g.extra["pipeline_drafts"] >= 15


def test_results_repeat_exactly(report):
    again = run_all()
    assert [(g.name, g.value, g.passed) for g in again.gates] == [(g.name, g.value, g.passed) for g in report.gates]
