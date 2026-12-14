import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import pandas as pd  # noqa: E402
import streamlit as st  # noqa: E402

from app.common import GATE_COLORS, badge, sidebar_picker  # noqa: E402
from src import config  # noqa: E402
from src.integrations.jira_adapter import (  # noqa: E402
    JiraCloudAdapter,
    JiraError,
    MockJiraAdapter,
    NotApprovedError,
)

st.set_page_config(page_title="Jira Review", layout="wide")
st.title("Jira Review: nothing is filed without the verifier")
run = sidebar_picker()
if not run.outcomes:
    st.warning(run.halted or "No failures to triage.")
    st.stop()

cloud = JiraCloudAdapter()
for i, o in enumerate(run.outcomes):
    v = o.verified
    st.markdown(f"### {o.facts.test_id}  " + badge(v.gate_status.value, GATE_COLORS[v.gate_status.value]), unsafe_allow_html=True)
    if v.violation_reasons:
        st.markdown("**Why an engineer must review this:**")
        for r in v.violation_reasons:
            st.warning(r)
    st.markdown("**Audit trail**")
    st.dataframe(pd.DataFrame([{"check": a.check, "passed": a.passed, "detail": a.detail} for a in v.audit_trail]), hide_index=True, use_container_width=True)

    d = v.approved_ticket or v.draft
    st.markdown(f"**{'Approved ticket' if v.approved_ticket else 'Blocked draft (not fileable)'}**")
    st.markdown(f"**{d.summary}**  \nPriority `{d.priority}` · Severity `{d.severity}` · Component `{d.component}`"
                + (f" · Duplicate of `{d.linked_issue_id}`" if d.linked_issue_id else ""))
    st.code(d.evidence_block, language="text")
    st.markdown("Repro steps: " + "  \n".join(f"{n}. {s}" for n, s in enumerate(d.repro_steps, 1)))
    ungrounded = set(v.ungrounded_claims)
    st.dataframe(pd.DataFrame([{"kind": c.kind, "value": c.value[:80], "traced": (c.text or f"{c.kind}={c.value}") not in ungrounded} for c in d.claims]),
                 hide_index=True, use_container_width=True)

    ready = v.approved_ticket is not None
    target = st.radio("File to", ["Mock outbox (default)", "Jira Cloud demo site"], key=f"t{i}", horizontal=True)
    live = target.startswith("Jira Cloud")
    if live and not cloud.configured:
        st.info("Jira Cloud is not configured: set JIRA_BASE_URL, JIRA_EMAIL, JIRA_API_TOKEN and JIRA_PROJECT_KEY in the environment.")
    if st.button("File to Jira", key=f"f{i}", disabled=not ready or (live and not cloud.configured)):
        adapter = cloud if live else MockJiraAdapter()
        try:
            filed = adapter.file(v, pr_id=run.pr_id, test_id=o.facts.test_id, confirmed=True)
            st.success(f"Filed {filed.key} via {filed.adapter}: {filed.url}" + (f" (linked to {filed.linked_to})" if filed.linked_to else ""))
        except (NotApprovedError, JiraError) as e:
            st.error(str(e))
    if not ready:
        st.caption("The button is disabled: only READY_FOR_FILING tickets can be filed.")
    st.markdown("---")
st.caption(f"Jira project key: {config.jira_settings()['project']}. Live filing happens only on this click, never automatically.")
