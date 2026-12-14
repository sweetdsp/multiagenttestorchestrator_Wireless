import json
from pathlib import Path

from src import config
from src.agents.diff_risk import DiffRiskAgent
from src.diff_parser import parse_unified_diff
from src.schemas import FailureFacts
from src.tools.log_parsers import parse_failures
from src.tools.sim_runner import WirelessSimRunner

_AGENT = None


def pr_dir(pr: str) -> Path:
    named = config.SAMPLE_PR_DIR / pr
    return named if named.exists() else config.DATA_DIR / "eval_prs" / pr


def facts_for(pr: str, tmp_path: Path) -> FailureFacts:
    global _AGENT
    _AGENT = _AGENT or DiffRiskAgent()
    d = pr_dir(pr)
    meta = json.loads((d / "meta.json").read_text())
    plan = _AGENT.run(parse_unified_diff(pr, (d / "change.diff").read_text(), meta["author_notes"]))
    res = WirelessSimRunner().run(plan, meta["fault"], tmp_path / pr)
    return parse_failures(res.out_dir, res.results)[0]
