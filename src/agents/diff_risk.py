"""Agent 1: DiffRiskAgent. Parses the PR diff, scores every catalog test with the transparent composite

    R(t) = 0.45*D(t) + 0.25*H(t) + 0.15*E(t) + 0.15*C(t)

applies the compliance floor, an optional bounded LLM adjustment (Live mode only), and tiers the result.
The scoring core is a pure function so the data generators can calibrate against exactly this code.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from pydantic import BaseModel, Field

from src import config
from src.data_access import DependencyMap, TestCase, load_catalog, load_dependency_map, load_failure_days
from src.schemas import PRDiffPayload, SelectedTestPlan


@dataclass(frozen=True)
class ScoreParts:
    d: float
    d_reason: str
    h: float
    e: float
    c: float
    r_raw: float
    r: float  # after compliance floor
    floor_applied: bool


def tier_of(r: float) -> str:
    if r >= config.TIER_CRITICAL_MIN:
        return "critical"
    if r >= config.TIER_MEDIUM_MIN:
        return "medium"
    return "low"


def criticality(subsystem: str) -> float:
    return config.SUBSYSTEM_CRITICALITY.get(subsystem, config.DEFAULT_CRITICALITY)


def history_rate(days: list[int] | None) -> float:
    if not days:
        return 0.0
    return len([d for d in days if d <= config.HISTORY_RUNS]) / config.HISTORY_RUNS


def recency_boost(days: list[int] | None) -> float:
    if not days:
        return 0.0
    newest = min(days)
    w7, w30 = config.RECENCY_WINDOWS_DAYS
    if newest <= w7:
        return config.RECENCY_SCORES["last_7_days"]
    if newest <= w30:
        return config.RECENCY_SCORES["last_30_days"]
    return config.RECENCY_SCORES["older"]


def compute_scores(
    catalog: list[TestCase],
    dep: DependencyMap,
    failure_days: dict[str, list[int]],
    changed_files: list[str],
    changed_symbols: list[str],
) -> dict[str, ScoreParts]:
    fn_tests: set[str] = set()
    subsystems: set[str] = set()
    for sym in changed_symbols:
        entry = dep.symbols.get(sym)
        if entry:
            fn_tests.update(entry["tests"])
            subsystems.add(entry["subsystem"])
    file_tests: set[str] = set()
    for f in changed_files:
        entry = dep.files.get(f)
        if entry:
            file_tests.update(entry["tests"])
            subsystems.add(entry["subsystem"])
    ds = config.DEPENDENCY_SCORES
    w = config.RISK_WEIGHTS
    out: dict[str, ScoreParts] = {}
    for t in catalog:
        if t.test_id in fn_tests:
            d, why = ds["function"], "covers a changed function"
        elif t.test_id in file_tests:
            d, why = ds["file"], "covers a changed file"
        elif t.subsystem in subsystems:
            d, why = ds["subsystem"], "same subsystem as the change"
        else:
            d, why = ds["none"], "no dependency on the change"
        days = failure_days.get(t.test_id)
        h, e, c = history_rate(days), recency_boost(days), criticality(t.subsystem)
        raw = w["D"] * d + w["H"] * h + w["E"] * e + w["C"] * c
        floored = t.floor_applies and raw < config.COMPLIANCE_FLOOR
        out[t.test_id] = ScoreParts(d, why, h, e, c, raw, max(raw, config.COMPLIANCE_FLOOR) if t.floor_applies else raw, floored)
    return out


def changed_symbols_of(payload: PRDiffPayload) -> list[str]:
    seen: list[str] = []
    for h in payload.diff_hunks:
        if h.function and h.function not in seen:
            seen.append(h.function)
    return seen


class _Adjustment(BaseModel):
    test_id: str
    delta: float = Field(ge=-1, le=1)
    reason: str = ""


class RiskReview(BaseModel):
    adjustments: list[_Adjustment] = Field(default_factory=list)


class DiffRiskAgent:
    name = "DiffRiskAgent"

    def __init__(self, data_dir: Path | None = None, router=None):
        self.data_dir = data_dir
        self.router = router
        self.catalog = load_catalog(data_dir)
        self.dep = load_dependency_map(data_dir)
        self.failure_days = load_failure_days(data_dir)
        self.by_id = {t.test_id: t for t in self.catalog}

    # ------------------------------------------------------------------ public
    def run(self, payload: PRDiffPayload) -> SelectedTestPlan:
        symbols = changed_symbols_of(payload)
        parts = compute_scores(self.catalog, self.dep, self.failure_days, payload.changed_files, symbols)
        scores = {tid: p.r for tid, p in parts.items()}
        adjustments: dict[str, float] = {}
        adj_reason: dict[str, str] = {}
        mode_used = "offline"
        if self.router is not None:
            adjustments, adj_reason, mode_used = self._llm_adjust(payload, symbols, parts)
            for tid, delta in adjustments.items():
                p = parts[tid]
                new = min(1.0, max(0.0, p.r + delta))
                if self.by_id[tid].floor_applies:  # the floor is a floor: LLM can never push a mandatory test below it
                    new = max(new, config.COMPLIANCE_FLOOR)
                scores[tid] = new
        tiers = {tid: tier_of(r) for tid, r in scores.items()}
        selected = sorted((tid for tid, t in tiers.items() if t == "critical"), key=lambda x: (-scores[x], x))
        deferred = sorted((tid for tid, t in tiers.items() if t == "medium"), key=lambda x: (-scores[x], x))
        skipped = len(tiers) - len(selected) - len(deferred)
        rationale = {tid: self._rationale(parts[tid], scores[tid], adjustments.get(tid), adj_reason.get(tid)) for tid in scores}
        hours = {t.test_id: t.duration_min / 60.0 for t in self.catalog}
        return SelectedTestPlan(
            pr_id=payload.pr_id,
            selected_test_ids=selected,
            deferred_test_ids=deferred,
            skipped_count=skipped,
            scores={k: round(v, 4) for k, v in scores.items()},
            rationale=rationale,
            est_box_hours_full=round(sum(hours.values()), 2),
            est_box_hours_selected=round(sum(hours[t] for t in selected), 2),
            llm_mode_used=mode_used,
            tiers=tiers,
            llm_adjustments={k: round(v, 4) for k, v in adjustments.items()},
            changed_symbols=symbols,
        )

    # ------------------------------------------------------------------ internals
    @staticmethod
    def _rationale(p: ScoreParts, final: float, adj: float | None, adj_reason: str | None) -> str:
        s = f"D={p.d:.1f} ({p.d_reason}); H={p.h:.2f}; E={p.e:.1f}; C={p.c:.1f}; R={p.r_raw:.2f}"
        if p.floor_applied:
            s += f"; compliance floor lifts R to {config.COMPLIANCE_FLOOR:.2f}"
        if adj:
            s += f"; LLM {adj:+.2f} ({adj_reason or 'no reason given'}) -> {final:.2f}"
        return s

    def _llm_adjust(self, payload, symbols, parts):
        """Live mode only. The LLM sees a compact summary (never the full diff) and the borderline tests,
        and may move R by at most +/-LLM_ADJUSTMENT_MAX per test. Any failure leaves scores untouched."""
        borderline = sorted(
            (tid for tid, p in parts.items() if abs(p.r - config.TIER_CRITICAL_MIN) <= 0.15 or abs(p.r - config.TIER_MEDIUM_MIN) <= 0.10),
            key=lambda x: x,
        )[:20]
        summary = "; ".join(
            f"{h.file}:{h.function or '?'} (+{len(h.added)}/-{len(h.removed)}) added: " + " | ".join(a.strip()[:80] for a in h.added[:3])
            for h in payload.diff_hunks
        )
        prompt = (
            f"PR {payload.pr_id}. Notes: {payload.author_notes[:200]}\nChanges: {summary[:900]}\n"
            f"Borderline tests: " + ", ".join(f"{t}({self.by_id[t].title[:50]}; R={parts[t].r:.2f})" for t in borderline)
            + f"\nReturn adjustments within +/-{config.LLM_ADJUSTMENT_MAX} with a one-line reason."
        )
        try:
            res = self.router.complete("risk_review", prompt, RiskReview, offline=lambda: RiskReview())
        except Exception:  # router already falls back; this is belt and braces
            return {}, {}, "offline"
        adjustments: dict[str, float] = {}
        reasons: dict[str, str] = {}
        cap = config.LLM_ADJUSTMENT_MAX
        for a in res.value.adjustments:
            if a.test_id in parts:
                adjustments[a.test_id] = max(-cap, min(cap, a.delta))
                reasons[a.test_id] = a.reason
        return adjustments, reasons, res.tier
