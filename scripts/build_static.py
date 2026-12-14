"""Export every PR's offline pipeline result to web/data.json for the static Vercel dashboard.

Deterministic (offline mode, fixed seeds). `--check` fails if web/data.json would change.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
from pathlib import Path

os.environ["LLM_MODE"] = "offline"

from src import config  # noqa: E402
from src.evaluation import run_all  # noqa: E402
from src.orchestrator import PipelineOrchestrator  # noqa: E402

OUT = config.ROOT / "web" / "data.json" if hasattr(config, "ROOT") else Path(__file__).resolve().parents[1] / "web" / "data.json"
TOP_TESTS = 60


def _pr_dirs() -> dict[str, Path]:
    out = {p.name: p for p in sorted(config.SAMPLE_PR_DIR.glob("PR-*"))}
    out.update({p.name: p for p in sorted((config.DATA_DIR / "eval_prs").glob("PR-E*"))})
    return out


def _export_run(run, tmp: str, title: str = "") -> dict:
    def clean(x):  # replace the temp run directory so output is stable
        return json.loads(json.dumps(x, default=str).replace(tmp, "runs"))

    p = run.plan
    plan = None
    if p:
        ranked = sorted(p.scores.items(), key=lambda kv: (-kv[1], kv[0]))[:TOP_TESTS]
        plan = dict(
            total=len(p.scores), selected=len(p.selected_test_ids), deferred=len(p.deferred_test_ids),
            box_hours_full=round(p.est_box_hours_full, 1), box_hours_selected=round(p.est_box_hours_selected, 1),
            saved_pct=round(p.box_hours_saved_pct * 100, 1), changed_symbols=p.changed_symbols,
            top=[dict(test_id=t, risk=r, tier=p.tiers.get(t, ""), selected=t in set(p.selected_test_ids),
                      why=p.rationale.get(t, "")) for t, r in ranked])
    outcomes = []
    for o in run.outcomes:
        v = o.verified
        outcomes.append(dict(
            facts=clean(o.facts.model_dump()), classification=v.classification.value, confidence=v.confidence,
            confidence_breakdown=v.confidence_breakdown.model_dump(), gate_status=v.gate_status.value,
            violation_reasons=v.violation_reasons, root_cause=v.root_cause_hypothesis,
            citations=[c.model_dump() for c in v.spec_citations],
            duplicates=[d.model_dump(mode="json") for d in v.duplicate_candidates],
            audit=[a.model_dump(mode="json") for a in v.audit_trail], draft=clean(o.draft.model_dump()) if o.draft else None))
    return dict(
        pr_id=run.pr_id, title=title,
        files=run.payload.changed_files if run.payload else [], author_notes=run.payload.author_notes if run.payload else "",
        plan=plan, fault_test=run.fault_test_id, fault_caught=run.fault_caught, halted=run.halted,
        failing=run.sim.failing_tests if run.sim else [],
        stages=[dict(name=s.name, contract=s.contract, status=s.status, tier=s.tier, detail=clean(s.detail)) for s in run.stages],
        outcomes=outcomes)


def build() -> str:
    prs = {}
    for pr_id, d in _pr_dirs().items():
        with tempfile.TemporaryDirectory() as tmp:
            run = PipelineOrchestrator(runs_dir=Path(tmp)).run_pr_dir(d)
            prs[pr_id] = _export_run(run, tmp, json.loads((d / "meta.json").read_text()).get("title", ""))
    rep = run_all()
    gates = [dict(name=g.name, cases=g.cases, metric=g.metric, target=g.target, value=g.value, passed=g.passed,
                  misses=g.failures) for g in rep.gates]
    return json.dumps(dict(default_pr="PR-102", prs=prs, gates=gates, total_cases=rep.total_cases),
                      indent=1, sort_keys=True, ensure_ascii=False) + "\n"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args(argv)
    text = build()
    if a.check:
        if not OUT.exists() or OUT.read_text() != text:
            print("web/data.json is stale; run `make web`", file=sys.stderr)
            return 1
        print("web-check ok")
        return 0
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(text)
    print(f"wrote {OUT} ({len(text) // 1024} KiB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
