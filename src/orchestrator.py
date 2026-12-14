"""PipelineOrchestrator: a deterministic finite-state coordinator (not a swarm).

    VALIDATE (I1) -> DIFF_RISK (I2) -> SIMULATE -> PARSE (I3) -> TRIAGE (I4) -> DRAFT (I5) -> VERIFY (I6) -> DONE

Runs the 4 agents and 2 tool services in fixed order, validates each contract, records timing, tokens and router
tier per stage, and falls back on errors: a failing triage stage becomes an AMBIGUOUS / confidence-0 assessment, so
nothing ever reaches Jira without passing the verifier.
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from pathlib import Path

from pydantic import ValidationError

from src import config
from src.agents.diff_risk import DiffRiskAgent
from src.agents.jira_copilot import JiraCopilotAgent
from src.agents.triage_rca import LogTriageRCAAgent
from src.agents.verifier import GuardrailVerifierAgent
from src.diff_parser import DiffParseError, parse_unified_diff
from src.llm_router import DualModeLLMRouter
from src.retrieval import Retriever
from src.schemas import (
    Classification,
    ConfidenceBreakdown,
    DraftJiraTicket,
    FailureFacts,
    PRDiffPayload,
    RCATriageAssessment,
    SelectedTestPlan,
    VerifiedTriageResult,
)
from src.tools.log_parsers import parse_failures
from src.tools.sim_runner import RunResult, WirelessSimRunner


@dataclass
class StageRecord:
    name: str
    contract: str
    status: str  # ok | failed | skipped
    ms: float
    tier: str = "-"
    tokens_in: int = 0
    tokens_out: int = 0
    detail: str = ""


@dataclass
class FailureOutcome:
    facts: FailureFacts
    assessment: RCATriageAssessment
    draft: DraftJiraTicket
    verified: VerifiedTriageResult


@dataclass
class PipelineRun:
    pr_id: str
    payload: PRDiffPayload | None = None
    plan: SelectedTestPlan | None = None
    sim: RunResult | None = None
    outcomes: list[FailureOutcome] = field(default_factory=list)
    stages: list[StageRecord] = field(default_factory=list)
    router_trace: list[dict] = field(default_factory=list)
    totals: dict = field(default_factory=dict)
    halted: str | None = None  # plain-English reason the pipeline stopped early
    fault_test_id: str | None = None

    @property
    def fault_caught(self) -> bool | None:
        if self.fault_test_id is None or self.sim is None:
            return None
        return self.fault_test_id in self.sim.failing_tests


class PipelineOrchestrator:
    def __init__(self, data_dir: Path | None = None, router: DualModeLLMRouter | None = None, runs_dir: Path | None = None):
        self.data_dir = data_dir
        self.runs_dir = Path(runs_dir) if runs_dir else config.RUNS_DIR
        self.router = router or DualModeLLMRouter()
        retriever = Retriever(data_dir)
        live = self.router if self.router.mode != "offline" else None  # offline: agents use their rule templates
        self.diff_risk = DiffRiskAgent(data_dir, router=live)
        self.sim = WirelessSimRunner(data_dir)
        self.triage = LogTriageRCAAgent(data_dir, router=live, retriever=retriever)
        self.copilot = JiraCopilotAgent(router=live)
        self.verifier = GuardrailVerifierAgent(data_dir, retriever=retriever)

    # ------------------------------------------------------------------ entry points
    def run_pr_dir(self, pr_dir: Path) -> PipelineRun:
        """Load a sample PR folder (change.diff + meta.json) and run it end to end."""
        pr_dir = Path(pr_dir)
        meta = json.loads((pr_dir / "meta.json").read_text())
        run = PipelineRun(pr_id=meta["pr_id"])
        try:
            payload = parse_unified_diff(meta["pr_id"], (pr_dir / meta["diff_file"]).read_text(), meta.get("author_notes", ""))
        except (DiffParseError, ValidationError, ValueError) as e:
            run.stages.append(StageRecord("PRDiffPayload", "I1", "failed", 0.0, detail=str(e)[:300]))
            run.halted = f"Input validation failed: {str(e)[:200]}"
            return run
        return self.run(payload, meta.get("fault"), run)

    def run(self, payload: PRDiffPayload, fault: dict | None = None, run: PipelineRun | None = None) -> PipelineRun:
        run = run or PipelineRun(pr_id=payload.pr_id)
        run.payload = payload
        run.fault_test_id = fault["test_id"] if fault else None
        run.stages.append(StageRecord("PRDiffPayload", "I1", "ok", 0.0, detail=f"{len(payload.changed_files)} file(s), {len(payload.diff_hunks)} hunk(s)"))
        mark = len(self.router.trace)

        # DIFF_RISK -> I2
        plan = self._stage(run, "DiffRiskAgent", "I2", mark, lambda: self.diff_risk.run(payload),
                           lambda p: f"{len(p.selected_test_ids)}/{len(p.scores)} selected, {p.box_hours_saved_pct:.1%} box time saved")
        if plan is None:
            run.halted = "DiffRiskAgent failed; no test plan."
            return self._finish(run)
        run.plan = plan
        mark = len(self.router.trace)

        # SIMULATE
        out_dir = self.runs_dir / payload.pr_id
        sim = self._stage(run, "WirelessSimRunner", "logs", mark, lambda: self.sim.run(plan, fault, out_dir),
                          lambda r: f"{r.executed} tests run, {len(r.failing_tests)} failing")
        if sim is None:
            run.halted = "WirelessSimRunner failed."
            return self._finish(run)
        run.sim = sim

        # PARSE -> I3
        facts_list = self._stage(run, "LogParsers", "I3", mark, lambda: parse_failures(sim.out_dir, sim.results),
                                 lambda fl: f"{len(fl)} FailureFacts (frozen)")
        if not facts_list:
            run.halted = ("No failures observed: the injected fault was not caught by the selected tests."
                          if fault and not sim.fault_injected else "No failures observed.")
            return self._finish(run)

        for facts in facts_list:
            mark = len(self.router.trace)
            assessment = self._stage(run, "LogTriageRCAAgent", "I4", mark, lambda f=facts: self.triage.run(f),
                                     lambda a: f"{a.classification.value}, confidence {a.confidence:.2f}")
            if assessment is None:  # fallback policy: failure => AMBIGUOUS, confidence 0
                assessment = RCATriageAssessment(
                    classification=Classification.AMBIGUOUS, root_cause_hypothesis="Triage stage failed.", confidence=0.0,
                    confidence_breakdown=ConfidenceBreakdown(retrieval=0.0, grounding=0.0, rule_agreement=0.0))
            mark = len(self.router.trace)
            draft = self._stage(run, "JiraCopilotAgent", "I5", mark, lambda f=facts, a=assessment: self.copilot.run(f, a),
                                lambda d: f"{d.priority} {d.component}, {len(d.claims)} claims")
            if draft is None:
                run.halted = "JiraCopilotAgent failed; nothing to verify."
                return self._finish(run)
            verified = self._stage(run, "GuardrailVerifierAgent", "I6", len(self.router.trace),
                                   lambda f=facts, a=assessment, d=draft: self.verifier.verify(d, f, a),
                                   lambda v: f"{v.gate_status.value}, {len(v.violation_reasons)} violation(s)")
            if verified is None:
                run.halted = "GuardrailVerifierAgent failed; the draft is withheld."
                return self._finish(run)
            run.outcomes.append(FailureOutcome(facts, assessment, draft, verified))
        return self._finish(run)

    # ------------------------------------------------------------------ internals
    def _stage(self, run: PipelineRun, name: str, contract: str, trace_mark: int, fn, describe):
        t0 = time.perf_counter()
        try:
            out = fn()
        except Exception as e:  # noqa: BLE001 - recorded, then the caller applies the stage's fallback policy
            run.stages.append(StageRecord(name, contract, "failed", (time.perf_counter() - t0) * 1000, detail=f"{type(e).__name__}: {str(e)[:200]}"))
            return None
        new = self.router.trace[trace_mark:]
        tier = ("+".join(sorted({t.tier for t in new}))) if new else "deterministic"
        run.stages.append(StageRecord(name, contract, "ok", (time.perf_counter() - t0) * 1000, tier,
                                      sum(t.tokens_in for t in new), sum(t.tokens_out for t in new), describe(out) if out else "nothing to do"))
        return out

    def _finish(self, run: PipelineRun) -> PipelineRun:
        run.router_trace = self.router.trace_dicts()
        run.totals = {**self.router.totals(), "stage_ms": round(sum(s.ms for s in run.stages), 2)}
        return run
