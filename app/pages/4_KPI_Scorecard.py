import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import pandas as pd  # noqa: E402
import plotly.express as px  # noqa: E402
import streamlit as st  # noqa: E402

from src.evaluation import run_all  # noqa: E402

st.set_page_config(page_title="KPI Scorecard", layout="wide")
st.title("KPI Scorecard: 60-case golden evaluation (Offline mode)")


@st.cache_data(show_spinner="Running the 60 labelled cases...")
def report():
    r = run_all()
    return r.to_markdown(), [(g.name, g.cases, g.metric, g.target, g.value, g.passed, g.failures, g.extra) for g in r.gates], r.passed, r.total_cases


md, gates, passed, total = report()
(st.success if passed else st.error)(f"{'All gates met' if passed else 'A gate is missing'} across {total} labelled cases. Results repeat exactly in Offline mode.")
cols = st.columns(len(gates))
for col, (name, n, _metric, target, value, ok, _f, _x) in zip(cols, gates, strict=True):
    short = value.split(";")[0].replace("median ", "").replace(" caught", "")
    col.metric(name + (" (median)" if "median" in value else ""), short)
    col.markdown(f"**{'✅ PASS' if ok else '❌ FAIL'}**  \n{n} cases · gate: {target}")
st.dataframe(pd.DataFrame([{"Dimension": g[0], "Cases": g[1], "Metric": g[2], "Target gate": g[3], "Result": g[4], "Status": "PASS" if g[5] else "FAIL"} for g in gates]),
             hide_index=True, use_container_width=True)

sel = next(g for g in gates if g[0] == "Cycle-time savings")[7]["per_pr"]
df = pd.DataFrame([{"PR": k, "saved %": v["saved"] * 100, "selected tests": v["selected"], "fault caught": v["caught"]} for k, v in sel.items()])
st.plotly_chart(px.bar(df, x="PR", y="saved %", color="fault caught", title="Box time saved per PR (the red bar is the designed selection miss)",
                       color_discrete_map={True: "#1e8449", False: "#c0392b"}), use_container_width=True)
misses = [f for g in gates for f in g[6]]
if misses:
    st.markdown("**Cases that missed (kept on purpose; each fails safe):**")
    for m in misses:
        st.markdown(f"- {m}")
