import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import pandas as pd  # noqa: E402
import streamlit as st  # noqa: E402

from app.common import sidebar_picker  # noqa: E402

st.set_page_config(page_title="Agent Trace Inspector", layout="wide")
st.title("Agent Trace Inspector")
run = sidebar_picker()

st.subheader("Stages (typed contract at every handoff)")
st.dataframe(pd.DataFrame([{"stage": s.name, "contract": s.contract, "status": s.status, "ms": round(s.ms, 1), "router tier": s.tier,
                            "tokens in": s.tokens_in, "tokens out": s.tokens_out, "detail": s.detail} for s in run.stages]),
             hide_index=True, use_container_width=True)

t = run.totals or {}
c1, c2, c3, c4 = st.columns(4)
c1.metric("LLM router calls", t.get("calls", 0))
c2.metric("Tokens in / out", f"{t.get('tokens_in', 0)} / {t.get('tokens_out', 0)}")
c3.metric("Est. cost (USD)", f"{t.get('cost_usd', 0):.4f}")
c4.metric("Stage time", f"{t.get('stage_ms', 0):.0f} ms")

st.subheader("Router calls")
if run.router_trace:
    st.dataframe(pd.DataFrame(run.router_trace), hide_index=True, use_container_width=True)
else:
    st.info("No LLM router calls: Offline mode runs the deterministic rule templates and BM25 only (LLM_MODE=offline, the default).")

st.subheader("Contract inspector")
if run.payload:
    with st.expander("I1 PRDiffPayload"):
        st.json(run.payload.model_dump(mode="json"))
if run.plan:
    with st.expander("I2 SelectedTestPlan (summary)"):
        d = run.plan.model_dump(mode="json", exclude={"scores", "rationale", "tiers"})
        st.json({**d, "selected_test_ids": d["selected_test_ids"][:10] + ["..."], "deferred_test_ids": d["deferred_test_ids"][:5] + ["..."]})
for o in run.outcomes:
    with st.expander(f"I3 FailureFacts (frozen): {o.facts.test_id}"):
        st.json(o.facts.model_dump(mode="json", exclude_none=True))
    with st.expander("I4 RCATriageAssessment"):
        st.json(o.assessment.model_dump(mode="json"))
    with st.expander("I5 DraftJiraTicket"):
        st.json(o.draft.model_dump(mode="json"))
    with st.expander("I6 VerifiedTriageResult (audit trail)"):
        st.json(o.verified.model_dump(mode="json", exclude={"draft"}))
