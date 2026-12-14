import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pandas as pd  # noqa: E402
import streamlit as st  # noqa: E402

from app.common import GATE_COLORS, badge, sidebar_picker  # noqa: E402

st.set_page_config(page_title="Wireless QA Intelligence Platform", layout="wide")
st.title("Wireless QA Intelligence Platform")
st.caption("Code-change-driven regression selection → simulated execution → RAG root-cause analysis → gated Jira triage. Synthetic data only.")

run = sidebar_picker()
meta_title = run.payload.pr_id if run.payload else run.pr_id
st.subheader(f"{meta_title}: pipeline result")

if run.halted:
    st.warning(run.halted)

if run.plan:
    p = run.plan
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Tests selected (Critical)", f"{len(p.selected_test_ids)} / {len(p.scores)}", help=f"{len(p.selected_test_ids) / len(p.scores):.0%} of the suite runs on the PR")
    c2.metric("Deferred to nightly", len(p.deferred_test_ids))
    c3.metric("Box time saved", f"{p.box_hours_saved_pct:.1%}", help=f"{p.est_box_hours_selected:.0f} h selected vs {p.est_box_hours_full:.0f} h full suite")
    c4.metric("Failures observed", len(run.sim.failing_tests) if run.sim else 0)

if run.fault_caught is False:
    st.error("The injected fault was NOT caught by the selected tests (selection miss). The nightly full run would find it.")

if run.payload:
    with st.expander("PR diff (I1 PRDiffPayload)", expanded=False):
        for h in run.payload.diff_hunks:
            st.code(f"{h.file}  {h.header}\n" + "\n".join(["- " + x for x in h.removed] + ["+ " + x for x in h.added]), language="diff")
        st.caption(f"Author notes: {run.payload.author_notes}")

for o in run.outcomes:
    v = o.verified
    st.markdown(f"#### {o.facts.test_id}  " + badge(v.gate_status.value, GATE_COLORS[v.gate_status.value]), unsafe_allow_html=True)
    a, b = st.columns([3, 2])
    with a:
        st.markdown(f"**Classification:** {v.classification.value} &nbsp; **Confidence:** {v.confidence:.2f}")
        st.write(v.root_cause_hypothesis)
        if v.violation_reasons:
            for r in v.violation_reasons:
                st.warning(r)
    with b:
        st.markdown("**Confidence breakdown** (0.4·retrieval + 0.4·grounding + 0.2·rule agreement)")
        st.dataframe(pd.DataFrame([v.confidence_breakdown.model_dump()]), hide_index=True, use_container_width=True)
        st.markdown("**Closest past tickets**")
        st.dataframe(pd.DataFrame([d.model_dump() for d in v.duplicate_candidates]), hide_index=True, use_container_width=True)

st.markdown("---")
st.caption("Pages: Agent Trace · Suite Diff · Jira Review · KPI Scorecard (left sidebar).")
