"""`make eval-live`: informational only, never gates the build.

Runs the three demo PRs through the pipeline in Live mode (OpenAI -> Gemini -> Offline) and prints, per PR, the tier
each router call used, the contracts' key outputs and whether they match the Offline result. Without keys/models
every call reports why it fell back to Offline.
"""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

from src import config
from src.llm_router import DualModeLLMRouter
from src.orchestrator import PipelineOrchestrator


def main() -> int:
    os.environ["LLM_MODE"] = "live"
    print("| PR | classification | gate | confidence | tiers used | tokens in/out | fallback reasons |")
    print("| --- | --- | --- | --- | --- | --- | --- |")
    for pr in ("PR-101", "PR-102", "PR-103"):
        router = DualModeLLMRouter("live")
        with tempfile.TemporaryDirectory() as t:
            run = PipelineOrchestrator(router=router, runs_dir=Path(t)).run_pr_dir(config.SAMPLE_PR_DIR / pr)
        if not run.outcomes:
            print(f"| {pr} | - | - | - | - | - | {run.halted} |")
            continue
        v = run.outcomes[0].verified
        tot = router.totals()
        reasons = sorted({t.fallback_reason for t in router.trace if t.fallback_reason})
        print(f"| {pr} | {v.classification.value} | {v.gate_status.value} | {v.confidence:.2f} | {tot['tiers']} | "
              f"{tot['tokens_in']}/{tot['tokens_out']} | {'; '.join(reasons)[:140] or '-'} |")
    return 0


if __name__ == "__main__":
    sys.exit(main())
