"""Golden evaluation harness: 60 labelled synthetic cases, 5 gates, measured in Offline mode so results repeat exactly.

    python -m src.evaluation [--report runs/eval_report.md]      # exits 1 if any gate misses
    pytest tests/eval                                             # same gates as assertions

Dimensions (design Section 5): selection recall 20, cycle-time savings (same 20), fact extraction 15, duplicate
triage 20, citation grounding 5 adversarial + every draft the pipeline produced.
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from src import config
from src.agents.diff_risk import DiffRiskAgent
from src.agents.verifier import GuardrailVerifierAgent
from src.diff_parser import parse_unified_diff
from src.orchestrator import PipelineOrchestrator
from src.retrieval import Retriever, classify_similarity
from src.schemas import DraftJiraTicket, FailureFacts, GateStatus, RCATriageAssessment
from src.tools.log_parsers import parse_run


@dataclass
class Gate:
    name: str
    cases: int
    metric: str
    target: str
    value: str
    passed: bool
    failures: list[str] = field(default_factory=list)
    extra: dict = field(default_factory=dict)


@dataclass
class EvalReport:
    gates: list[Gate]
    mode: str = "offline"

    @property
    def passed(self) -> bool:
        return all(g.passed for g in self.gates)

    @property
    def total_cases(self) -> int:
        return sum(g.cases for g in self.gates if g.extra.get("counts_cases", True))

    def to_markdown(self) -> str:
        rows = ["| Dimension | Cases | Metric | Target gate | Result | Status |", "| --- | --- | --- | --- | --- | --- |"]
        for g in self.gates:
            rows.append(f"| {g.name} | {g.cases} | {g.metric} | {g.target} | {g.value} | {'PASS' if g.passed else 'FAIL'} |")
        out = [f"# Golden evaluation ({self.mode} mode, {self.total_cases} labelled cases)", "", *rows, ""]
        for g in self.gates:
            if g.failures:
                out += [f"**{g.name}: cases that missed**", *[f"- {f}" for f in g.failures], ""]
        return "\n".join(out)


def _golden(data_dir: Path | None) -> dict:
    return json.loads(((Path(data_dir) if data_dir else config.DATA_DIR) / "golden_eval_set.json").read_text())


def _root(data_dir: Path | None) -> Path:
    return Path(data_dir).parent if data_dir else config.ROOT


def eval_selection(g: dict, data_dir: Path | None) -> tuple[Gate, Gate]:
    agent = DiffRiskAgent(data_dir)
    root = _root(data_dir)
    hits, misses, saved = 0, [], []
    detail = {}
    for case in g["selection"]:
        d = root / case["dir"]
        meta = json.loads((d / "meta.json").read_text())
        plan = agent.run(parse_unified_diff(meta["pr_id"], (d / meta["diff_file"]).read_text(), meta["author_notes"]))
        ft = meta["fault"]["test_id"]
        if ft in plan.selected_test_ids:
            hits += 1
        else:
            misses.append(f"{case['pr_id']}: fault test {ft} was {plan.tiers[ft]} (R={plan.scores[ft]:.2f}), not selected")
        saved.append(plan.box_hours_saved_pct)
        detail[case["pr_id"]] = dict(selected=len(plan.selected_test_ids), saved=round(plan.box_hours_saved_pct, 4), caught=ft in plan.selected_test_ids)
    n = len(g["selection"])
    lo, hi = config.EVAL_GATES["cycle_time_median_range"]
    med = statistics.median(saved)
    recall = Gate("Test selection recall", n, "Selected subset contains the fault-catching test",
                  f">= {config.EVAL_GATES['selection_recall_min']} / {n}", f"{hits} / {n}", hits >= config.EVAL_GATES["selection_recall_min"], misses,
                  {"per_pr": detail})
    cycle = Gate("Cycle-time savings", n, "Selected box hours vs full suite", f"median {lo:.0%}-{hi:.0%} saved", f"median {med:.1%}",
                 lo <= med <= hi, [], {"counts_cases": False, "median": med, "min": min(saved), "max": max(saved), "per_pr": detail})
    return recall, cycle


def eval_fact_extraction(g: dict, data_dir: Path | None) -> Gate:
    root = _root(data_dir)
    ok, fails = 0, []
    for case in g["fact_extraction"]:
        name = {"hci": "hci.log", "pta": "pta.log", "crash": "crash.log"}[case["format"]]
        with tempfile.TemporaryDirectory() as t:
            (Path(t) / name).write_text((root / case["log"]).read_text())
            facts = parse_run(Path(t))
        bad = []
        if facts is None:
            bad.append("no failure parsed")
        else:
            got = facts.model_dump()
            for k, v in case["expected"].items():
                gv = list(got[k]) if k == "log_line_refs" else got[k]
                if gv != v:
                    bad.append(f"{k}: got {gv!r}, expected {v!r}")
        if bad:
            fails.append(f"{case['case_id']}: " + "; ".join(bad))
        else:
            ok += 1
    n = len(g["fact_extraction"])
    return Gate("Fact extraction", n, "Exact match on status, subsystem, assert file:line, timings", f"{config.EVAL_GATES['fact_extraction_min']} / {n}",
                f"{ok} / {n}", ok >= config.EVAL_GATES["fact_extraction_min"], fails)


def eval_duplicate_triage(g: dict, data_dir: Path | None) -> Gate:
    r = Retriever(data_dir)
    ok, fails, dup_as_new = 0, [], 0
    rows = []
    for case in g["duplicate_triage"]:
        hit = r.search_jira(case["facts"], k=1)
        top = hit[0].similarity if hit else None
        got = classify_similarity(top)
        rows.append(dict(case=case["case_id"], label=case["label"], got=got, top=top))
        if got == case["label"]:
            ok += 1
        else:
            fails.append(f"{case['case_id']}: labelled {case['label']}, got {got} (top similarity {top})")
        if case["label"] == "DUPLICATE" and got == "NEW_DEFECT":
            dup_as_new += 1
    n = len(g["duplicate_triage"])
    passed = ok >= config.EVAL_GATES["duplicate_triage_min"] and dup_as_new == 0
    return Gate("Duplicate triage", n, "Correct class (8 DUPLICATE, 8 NEW, 4 AMBIGUOUS)",
                f">= {config.EVAL_GATES['duplicate_triage_min']} / {n} and no DUPLICATE labelled NEW", f"{ok} / {n}; {dup_as_new} DUPLICATE labelled NEW",
                passed, fails, {"rows": rows, "dup_as_new": dup_as_new})


def _independent_trace(claim, facts: FailureFacts, assessment: RCATriageAssessment, kb_dir: Path) -> bool:
    """Re-check a claim without using the verifier's code path (second pair of eyes for the 'no ungrounded claim' gate)."""
    if claim.kind == "hci_status":
        return claim.value == facts.hci_status_code
    if claim.kind == "metric":
        v = getattr(facts, claim.field or "", None)
        return v is not None and abs(float(claim.value) - float(v)) < 1e-6
    if claim.kind == "assert_location":
        return claim.value == facts.assert_location
    if claim.kind == "spec_quote":
        p = kb_dir / f"{claim.chunk_id}.json"
        return p.exists() and " ".join(claim.value.split()) in " ".join(json.loads(p.read_text())["text"].split())
    if claim.kind == "duplicate_ref":
        return any(d.jira_id == claim.value for d in assessment.duplicate_candidates)
    return False


def eval_citation_grounding(g: dict, data_dir: Path | None, selection_cases: list[dict]) -> Gate:
    ver = GuardrailVerifierAgent(data_dir)
    kb_dir = (Path(data_dir) if data_dir else config.DATA_DIR) / "bt_specs_kb"
    caught, fails = 0, []
    for case in g["citation_adversarial"]:
        d = DraftJiraTicket(**case["draft"])
        f = FailureFacts(**{**case["facts"], "log_line_refs": tuple(case["facts"]["log_line_refs"])})
        res = ver.verify(d, f, RCATriageAssessment(**case["assessment"]))
        if res.gate_status == GateStatus.NEEDS_ENGINEER_TRIAGE and any(case["expect"] in v for v in res.violation_reasons):
            caught += 1
        else:
            fails.append(f"{case['case_id']}: planted '{case['plant']}' not caught with reason containing '{case['expect']}'")
    # every draft the pipeline itself produces (one per caught fault in the 20 PR pairs): no ungrounded claim may be READY
    ungrounded_ready, drafts, ready = 0, 0, 0
    with tempfile.TemporaryDirectory() as t:
        orch = PipelineOrchestrator(data_dir=data_dir, runs_dir=Path(t))
        root = _root(data_dir)
        for case in selection_cases:
            run = orch.run_pr_dir(root / case["dir"])
            for o in run.outcomes:
                drafts += 1
                if o.verified.gate_status == GateStatus.READY_FOR_FILING:
                    ready += 1
                    bad = [c for c in o.draft.claims if not _independent_trace(c, o.facts, o.assessment, kb_dir)]
                    ungrounded_ready += len(bad)
                    fails += [f"{case['pr_id']}: READY draft has ungrounded claim {c.kind}={c.value}" for c in bad]
    n = len(g["citation_adversarial"])
    need = config.EVAL_GATES["citation_adversarial_min"]
    return Gate("Citation grounding", n, "Fabrications caught; ungrounded claims in READY_FOR_FILING",
                f"{need} / {n} caught; 0 ungrounded claims in READY", f"{caught} / {n} caught; {ungrounded_ready} ungrounded in {ready} READY of {drafts} pipeline drafts",
                caught >= need and ungrounded_ready == 0, fails, {"pipeline_drafts": drafts, "ready": ready})


def run_all(data_dir: Path | None = None) -> EvalReport:
    g = _golden(data_dir)
    recall, cycle = eval_selection(g, data_dir)
    return EvalReport([recall, cycle, eval_fact_extraction(g, data_dir), eval_duplicate_triage(g, data_dir),
                       eval_citation_grounding(g, data_dir, g["selection"])])


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--report", type=Path, default=None)
    args = ap.parse_args(argv)
    rep = run_all()
    md = rep.to_markdown()
    print(md)
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(md)
    return 0 if rep.passed else 1


if __name__ == "__main__":
    sys.exit(main())
