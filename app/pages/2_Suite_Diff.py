import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import pandas as pd  # noqa: E402
import plotly.express as px  # noqa: E402
import streamlit as st  # noqa: E402

from app.common import TIER_COLORS, sidebar_picker  # noqa: E402
from src.data_access import cached_catalog  # noqa: E402

st.set_page_config(page_title="Suite Diff", layout="wide")
st.title("Suite Diff: what runs, what waits, what is skipped")
run = sidebar_picker()
if not run.plan:
    st.warning(run.halted or "No plan.")
    st.stop()

plan = run.plan
cat = {t.test_id: t for t in cached_catalog()}
df = pd.DataFrame([{"test_id": tid, "subsystem": cat[tid].subsystem, "tier": plan.tiers[tid], "R": plan.scores[tid], "minutes": cat[tid].duration_min,
                    "rationale": plan.rationale[tid]} for tid in plan.scores])

c1, c2 = st.columns(2)
tiers = df.groupby("tier").size().reindex(["critical", "medium", "low"]).reset_index(name="tests")
c1.plotly_chart(px.bar(tiers, x="tier", y="tests", color="tier", color_discrete_map=TIER_COLORS, title="Tests per tier (R ≥ 0.65 / ≥ 0.35 / below)"),
                use_container_width=True)
hours = pd.DataFrame({"suite": ["Full suite", "Selected (Critical)"], "box hours": [plan.est_box_hours_full, plan.est_box_hours_selected]})
c2.plotly_chart(px.bar(hours, x="suite", y="box hours", title=f"Box hours: {plan.box_hours_saved_pct:.1%} saved"), use_container_width=True)

by_sub = df.groupby(["subsystem", "tier"]).size().reset_index(name="tests")
st.plotly_chart(px.bar(by_sub, x="subsystem", y="tests", color="tier", color_discrete_map=TIER_COLORS, title="Selection by subsystem"),
                use_container_width=True)

st.caption(f"Changed symbols: {', '.join(plan.changed_symbols) or '-'}  ·  Scoring mode: {plan.llm_mode_used}  ·  "
           "R = 0.45·D + 0.25·H + 0.15·E + 0.15·C; compliance and escaped-defect tests are floored at 0.65.")
tier_pick = st.radio("Show", ["critical", "medium", "low"], horizontal=True)
st.dataframe(df[df.tier == tier_pick].sort_values("R", ascending=False), hide_index=True, use_container_width=True, height=360)
