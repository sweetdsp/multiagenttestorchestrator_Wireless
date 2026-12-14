"""Shared helpers for the Streamlit pages: PR picker, cached pipeline runs, small formatting helpers."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import streamlit as st  # noqa: E402

from src import config  # noqa: E402
from src.llm_router import DualModeLLMRouter  # noqa: E402
from src.orchestrator import PipelineOrchestrator, PipelineRun  # noqa: E402

TIER_COLORS = {"critical": "#c0392b", "medium": "#d68910", "low": "#95a5a6"}
GATE_COLORS = {"READY_FOR_FILING": "#1e8449", "NEEDS_ENGINEER_TRIAGE": "#b9770e"}
DEFAULT_PR = "PR-102"


def pr_choices() -> dict[str, Path]:
    out = {p.name: p for p in sorted(config.SAMPLE_PR_DIR.glob("PR-*"))}
    out.update({p.name: p for p in sorted((config.DATA_DIR / "eval_prs").glob("PR-E*"))})
    return out


def run_pr(pr_id: str) -> PipelineRun:
    """Run (and remember) the pipeline for one PR in this browser session."""
    runs = st.session_state.setdefault("runs", {})
    if pr_id not in runs:
        orch = PipelineOrchestrator(router=DualModeLLMRouter())
        runs[pr_id] = orch.run_pr_dir(pr_choices()[pr_id])
    return runs[pr_id]


def sidebar_picker() -> PipelineRun:
    choices = list(pr_choices())
    default = st.session_state.get("pr_id", DEFAULT_PR)
    with st.sidebar:
        st.markdown("### Pull request")
        pr_id = st.selectbox("PR to analyse", choices, index=choices.index(default) if default in choices else 0)
        st.session_state["pr_id"] = pr_id
        if st.button("Re-run pipeline", use_container_width=True):
            st.session_state.setdefault("runs", {}).pop(pr_id, None)
        st.caption(f"LLM mode: **{config.llm_mode()}** (OpenAI → Gemini → Offline). Demo data is synthetic.")
    return run_pr(pr_id)


def badge(text: str, color: str) -> str:
    return f"<span style='background:{color};color:white;padding:2px 10px;border-radius:10px;font-size:0.85em'>{text}</span>"
