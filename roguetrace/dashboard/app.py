"""RogueTrace dashboard (Module 6).

Run:  streamlit run roguetrace/dashboard/app.py

Every view uses real application output: the simulator, the identification
methods and the saved experiment results in ``results/``. There is no mock data.
"""

from __future__ import annotations

import math
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from roguetrace.dashboard.data import (
    load_summary,
    load_trials,
    onu_status,
    ranked_candidates,
    run_case,
    tuned_configs,
)
from roguetrace.environment import action_label
from roguetrace.evaluation import KINDS, METHODS

SERIES = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2"]
METHOD_COLOR = dict(zip(METHODS, SERIES))
NEUTRAL, CRITICAL, GRID = "#9c9c9c", "#dc3c3d", "rgba(128,128,128,0.18)"
SEQ_BLUE = [[0.0, "#eef5fe"], [0.25, "#84b9f3"], [0.5, "#338ced"], [0.75, "#1b64be"], [1.0, "#0e3d7e"]]

st.set_page_config(page_title="RogueTrace", layout="wide")


def layout(fig: go.Figure, height: int, **kw) -> go.Figure:
    fig.update_layout(height=height, margin=dict(l=60, r=20, t=40, b=50), paper_bgcolor="rgba(0,0,0,0)",
                      plot_bgcolor="rgba(0,0,0,0)", **kw)
    fig.update_xaxes(gridcolor=GRID, zeroline=False)
    fig.update_yaxes(gridcolor=GRID, zeroline=False)
    return fig


@st.cache_data(show_spinner="Running the simulator and the method...")
def cached_case(kind, seed, n, method, eps, q, use_tuned):
    cfgs = tuned_configs().get(method) if use_tuned else None
    return run_case(kind, seed, n, method, eps, q, cfgs)


# ------------------------------------------------------------------ sidebar
st.sidebar.title("RogueTrace")
st.sidebar.caption("Bayesian adaptive identification of rogue ONUs (V1)")
st.sidebar.subheader("Experiment configuration")
n = st.sidebar.select_slider("ONUs on the PON", [8, 16, 32, 64], 16)
kind = st.sidebar.selectbox("Scenario kind", KINDS, index=KINDS.index("random_intermittent"))
seed = int(st.sidebar.number_input("Scenario seed", 0, 1_000_000, 100_000,
                                   help="Reporting seeds start at 100000, tuning seeds at 0."))
method = st.sidebar.selectbox("Method", METHODS)
with st.sidebar.expander("Simulator noise (model mismatch)"):
    sim_eps = st.slider("Simulator ε (false-error rate)", 0.0, 0.2, 0.05, 0.01)
    sim_q = st.slider("Simulator q (detection chance)", 0.5, 1.0, 0.9, 0.05)
    st.caption("Methods always assume ε = 0.05 and q = 0.9.")
summary_available = load_summary() is not None
use_tuned = st.sidebar.toggle("Use tuned settings from the last experiment run", value=summary_available,
                              disabled=not summary_available)
reveal = st.sidebar.toggle("Reveal ground truth", value=False, help="Off by default, as an operator would see it.")

case = cached_case(kind, seed, n, method, sim_eps, sim_q, use_tuned)
out, sc = case.outcome, case.scenario

tab_inv, tab_cmp, tab_res = st.tabs(["Investigation", "Compare methods on this scenario", "Experiment results"])

# ------------------------------------------------------------- investigation
with tab_inv:
    st.header("Rogue ONU investigation")
    c = st.columns(6)
    det = case.detection
    c[0].metric("Alarm", "raised" if det.alarm else "not raised",
                help=f"Threshold rule: {det.threshold} errored windows in the last 20.")
    verdict = {"rogue": f"ONU {out.onu}", "no_rogue": "No rogue ONU", "inconclusive": "Escalate"}[out.verdict]
    c[1].metric("Verdict", verdict, help="Reason: " + out.reason.replace("_", " "))
    c[2].metric("Tests run", out.n_tests)
    c[3].metric("Time to decision", f"{out.time_s:.0f} s")
    c[4].metric("Disrupted ONU-s", f"{out.disrupted_onu_s:.0f}")
    c[5].metric("Confidence", "n/a" if out.confidence is None else f"{out.confidence:.1%}")
    st.caption(("Alarm raised after " + f"{det.time_s:.0f} s" if det.alarm else "No alarm within the detection horizon; "
                "investigated anyway, as in the evaluation") + f" · {method} ended with **{out.reason.replace('_', ' ')}**.")
    if reveal:
        truth = "no rogue" if sc.rogue is None else (
            f"ONU {sc.rogue_onu}, {sc.rogue.mode.value}, duty {sc.rogue.activity.duty:.2f}, "
            f"{'obeys' if sc.rogue.obeys_disable else 'ignores'} disable")
        if sc.faults:
            f = sc.faults[0]
            truth += f"; fibre fault at {f.location.value}" + (f" (ONU {f.onu})" if f.onu else "")
        st.info(f"Ground truth: {truth}. Scored as **{case.result.replace('_', ' ')}**. "
                f"Healthy ONU-seconds disrupted: {out.healthy_disrupted_onu_s:.0f}.")

    T = out.n_tests
    step = st.slider("Replay: state after test", 0, T, T, help="0 = before any test.") if T else 0
    cur = out.steps[step - 1] if step else None
    st.caption(f"Test {step}: **{cur.label}** ({cur.purpose}); interference in "
               f"**{cur.errored_windows}/{cur.windows}** windows." if cur else "Before any test.")

    status = onu_status(case, step)
    probs = [r["P(rogue)"] or 0.0 for r in status]

    def topology() -> go.Figure:
        cols = 1 if n <= 16 else 2 if n <= 32 else 4
        per = math.ceil(n / cols)
        xs = [2.0 + 1.4 * ((i - 1) // per) for i in range(1, n + 1)]
        ys = [1 - 2 * (((i - 1) % per) / max(per - 1, 1)) for i in range(1, n + 1)]
        fig = go.Figure()
        for i in range(n):
            off = status[i]["Status"] != "in service"
            fig.add_trace(go.Scatter(x=[0.8, xs[i]], y=[0, ys[i]], mode="lines", hoverinfo="skip", showlegend=False,
                                     line=dict(color="rgba(156,156,156,0.35)" if off else NEUTRAL, width=1, dash="dot" if off else "solid")))
        fig.add_trace(go.Scatter(x=[0, 0.8], y=[0, 0], mode="lines+markers+text", text=["OLT", "splitter"],
                                 textposition="bottom center", marker=dict(symbol=["square", "diamond"], size=[22, 12], color="#4d4d4d"),
                                 line=dict(color="#4d4d4d", width=3), hoverinfo="skip", showlegend=False))
        color = probs if out.belief_history else [1.0 if r["Tested so far"] else 0.0 for r in status]
        fig.add_trace(go.Scatter(
            x=xs, y=ys, mode="markers+text", textposition="middle right", showlegend=False,
            text=[f"{i}" + (f" · {p:.0%}" if out.belief_history and n <= 32 else "") for i, p in zip(range(1, n + 1), probs)],
            marker=dict(size=[12 + 20 * p for p in probs] if out.belief_history else 12, color=color, cmin=0, cmax=1,
                        colorscale=SEQ_BLUE, line=dict(width=[3 if r["Status"] != "in service" else 1 for r in status],
                                                       color=["#191919" if r["Status"] != "in service" else "#ffffff" for r in status]),
                        colorbar=dict(title="P(rogue)" if out.belief_history else "tested", thickness=10, len=0.7)),
            hovertext=[f"ONU {r['ONU']}: {r['Status']}" + (f", P(rogue) {r['P(rogue)']:.1%}" if r["P(rogue)"] is not None else "") for r in status],
            hoverinfo="text"))
        if reveal and sc.rogue_onu:
            i = sc.rogue_onu - 1
            fig.add_trace(go.Scatter(x=[xs[i]], y=[ys[i]], mode="markers", hoverinfo="skip", showlegend=False,
                                     marker=dict(size=34, symbol="circle-open", color=CRITICAL, line=dict(width=2.5))))
        fig.update_xaxes(visible=False, range=[-0.3, max(xs) + 1.3])
        fig.update_yaxes(visible=False, range=[-1.15, 1.15])
        return layout(fig, max(360, 14 * min(n, 32)), title="Network overview (ring = out of service in this test)")

    left, right = st.columns([1, 1.2])
    with left:
        st.plotly_chart(topology(), use_container_width=True, theme=None)
        with st.expander("ONU status table"):
            st.dataframe(pd.DataFrame(status), hide_index=True, use_container_width=True,
                         column_config={"P(rogue)": st.column_config.ProgressColumn(format="percent", min_value=0, max_value=1)})
    with right:
        if out.belief_history:
            hist = np.array(out.belief_history)
            top_ids = [int(i) + 1 for i in np.argsort(-hist[-1, :n])[:4]]
            fig = go.Figure()
            for k, i in enumerate(top_ids):
                fig.add_trace(go.Scatter(y=hist[:, i - 1], name=f"ONU {i}", mode="lines+markers", line=dict(color=SERIES[k])))
            fig.add_trace(go.Scatter(y=hist[:, :n].sum(1) - hist[:, [i - 1 for i in top_ids]].sum(1), name="other ONUs",
                                     mode="lines", line=dict(color=NEUTRAL, dash="dot")))
            fig.add_trace(go.Scatter(y=hist[:, n], name="no rogue", mode="lines", line=dict(color=SERIES[6])))
            fig.add_hline(y=case.configs.roguetrace.stopping.tau, line=dict(color=NEUTRAL, dash="dash"),
                          annotation_text="τ = 0.95")
            fig.add_vline(x=step, line=dict(color="rgba(128,128,128,0.6)"))
            fig.update_yaxes(tickformat=".0%", range=[0, 1.02], title="Probability")
            fig.update_xaxes(title="After test #")
            st.plotly_chart(layout(fig, 340, title="Bayesian beliefs over time", legend=dict(orientation="h", y=-0.3)),
                            use_container_width=True, theme=None)
            hm = go.Figure(go.Heatmap(z=hist[:, :n].T, y=[f"ONU {i}" for i in range(1, n + 1)], colorscale=SEQ_BLUE,
                                      zmin=0, zmax=1, colorbar=dict(title="P", thickness=10)))
            hm.update_yaxes(autorange="reversed")
            hm.update_xaxes(title="After test #")
            st.plotly_chart(layout(hm, 120 + 9 * n, title="Every ONU, probability by test"), use_container_width=True, theme=None)
        else:
            st.info(f"{method} is a fixed-rule baseline: it keeps no probabilities. "
                    "Pick 'roguetrace' to see Bayesian beliefs.")

    st.subheader("Investigation history")
    rows = []
    for s in out.steps:
        e = s.extra
        rows.append({"#": s.index + 1, "Purpose": s.purpose, "Test": s.label,
                     "Interference": f"{s.errored_windows}/{s.windows}", "Idle light": s.idle_light_windows,
                     "Expected gain (bits)": round(e["info_gain"], 3) if "info_gain" in e else None,
                     "Cost": round(e["cost"], 3) if "cost" in e else None,
                     "Entropy after": round(e["entropy_after"], 2) if "entropy_after" in e else None,
                     "Bayes factor": round(e["bayes_factor"], 2) if "bayes_factor" in e else None,
                     "Disrupted ONU-s": s.disrupted_onu_s, "Elapsed s": s.elapsed_s})
    st.dataframe(pd.DataFrame(rows), hide_index=True, use_container_width=True, height=min(420, 40 + 35 * max(1, len(rows))))

    if method == "roguetrace" and T:
        st.subheader("Diagnostic test selection")
        pick = st.slider("Planner's ranking before test", 1, T, min(step if step else 1, T), key="plan_step")
        cands = ranked_candidates(case, pick - 1)
        chosen = out.steps[pick - 1]
        st.caption(f"Ran: **{chosen.label}** ({chosen.purpose}). Score = expected information gain − λ × cost; "
                   "confirmation tests are chosen by the stopping rule, not the planner.")
        st.dataframe(pd.DataFrame([{"Candidate": action_label(c.action), "Expected gain (bits)": round(c.info_gain, 4),
                                    "Cost": round(c.cost, 4), "Score": round(c.score, 4)} for c in cands]),
                     hide_index=True, use_container_width=True)

# ----------------------------------------------------------------- compare
with tab_cmp:
    st.header(f"All methods on {sc.name}")
    st.caption("Same scenario, same random draws, same safety filter and budgets.")
    rows = []
    for m in METHODS:
        cm = cached_case(kind, seed, n, m, sim_eps, sim_q, use_tuned)
        o = cm.outcome
        rows.append({"Method": m, "Verdict": o.verdict, "Named ONU": o.onu, "Reason": o.reason,
                     "Result": cm.result if reveal else "(reveal truth)", "Tests": o.n_tests, "Time s": o.time_s,
                     "Disrupted ONU-s": o.disrupted_onu_s,
                     "Healthy disrupted ONU-s": o.healthy_disrupted_onu_s if reveal else None})
    st.dataframe(pd.DataFrame(rows), hide_index=True, use_container_width=True)

# ----------------------------------------------------------------- results
with tab_res:
    summary = load_summary()
    if summary is None:
        st.warning("No experiment results found. Run `python -m roguetrace.experiments --out results` first.")
    else:
        meta, S = summary["meta"], summary["summary"]
        st.header("Experiment results")
        st.caption(f"{meta['report_trials']} reporting trials ({meta['seeds_per_cell']} seeds per cell, seeds "
                   f"{meta['reporting_seeds'][0]}..{meta['reporting_seeds'][1]}); tuned on seeds "
                   f"{meta['tuning_seeds'][0]}..{meta['tuning_seeds'][1]}. Generated {meta['date']}.")
        size = st.radio("PON size", [str(s) for s in meta["sizes"]], horizontal=True)
        ov = S["overall"][size]
        table = pd.DataFrame([{
            "Method": m, "Accuracy": ov[m]["correct_rate"], "False ID": ov[m]["false_id_rate"],
            "Inconclusive": ov[m]["inconclusive_rate"], "Tests": ov[m]["n_tests"],
            "Time to decision s": ov[m]["time_to_decision_s"], "Disrupted ONU-s": ov[m]["disrupted_onu_s"],
            "Healthy disrupted ONU-s": ov[m]["healthy_disrupted_onu_s"]} for m in METHODS])
        st.dataframe(table, hide_index=True, use_container_width=True, column_config={
            **{k: st.column_config.NumberColumn(format="percent") for k in ("Accuracy", "False ID", "Inconclusive")},
            **{k: st.column_config.NumberColumn(format="%.1f") for k in ("Tests", "Time to decision s", "Disrupted ONU-s", "Healthy disrupted ONU-s")}})

        a, b = st.columns(2)
        with a:
            fig = go.Figure()
            for k, metric in enumerate(("correct", "false_id", "inconclusive")):
                fig.add_trace(go.Bar(name=metric.replace("_", " "), x=list(METHODS), y=[ov[m][f"{metric}_rate"] for m in METHODS],
                                     error_y=dict(type="data", symmetric=False,
                                                  array=[ov[m][f"{metric}_ci"][1] - ov[m][f"{metric}_rate"] for m in METHODS],
                                                  arrayminus=[ov[m][f"{metric}_rate"] - ov[m][f"{metric}_ci"][0] for m in METHODS]),
                                     marker_color=[SERIES[2], CRITICAL, NEUTRAL][k]))
            fig.update_yaxes(tickformat=".0%", title="Share of trials")
            st.plotly_chart(layout(fig, 360, title=f"Outcomes, {size} ONUs (95% CI)", barmode="group"), use_container_width=True, theme=None)
        with b:
            fig = go.Figure()
            for m in METHODS:
                fig.add_trace(go.Scatter(x=[ov[m]["n_tests"]], y=[ov[m]["healthy_disrupted_onu_s"]], mode="markers+text",
                                         text=[m], textposition="top center", marker=dict(size=14, color=METHOD_COLOR[m]), showlegend=False))
            fig.update_xaxes(title="Mean tests", range=[0, max(ov[m]["n_tests"] for m in METHODS) * 1.25])
            fig.update_yaxes(range=[0, max(ov[m]["healthy_disrupted_onu_s"] for m in METHODS) * 1.2])
            fig.update_yaxes(title="Mean healthy disrupted ONU-s")
            st.plotly_chart(layout(fig, 360, title="Diagnostic effort vs service disruption"), use_container_width=True, theme=None)

        st.subheader("By scenario kind")
        bk = S["by_kind"][size]
        metric = st.radio("Metric", ["correct_rate", "false_id_rate", "n_tests", "healthy_disrupted_onu_s"], horizontal=True)
        fig = go.Figure()
        for m in METHODS:
            fig.add_trace(go.Bar(name=m, x=list(KINDS), y=[bk[k][m][metric] for k in KINDS], marker_color=METHOD_COLOR[m]))
        if metric.endswith("rate"):
            fig.update_yaxes(tickformat=".0%")
        st.plotly_chart(layout(fig, 380, barmode="group", legend=dict(orientation="h", y=-0.25)), use_container_width=True, theme=None)

        c1, c2 = st.columns(2)
        with c1:
            st.subheader("Alarm stage")
            st.dataframe(pd.DataFrame([{"ONUs": s, "Detection rate": d["detection_rate"], "False alarms": d["false_alarm_rate"],
                                        "Mean detection time s": d["detection_time_s"]} for s, d in S["detection"].items()]),
                         hide_index=True, use_container_width=True,
                         column_config={k: st.column_config.NumberColumn(format="percent") for k in ("Detection rate", "False alarms")})
        with c2:
            st.subheader("Confidence calibration (RogueTrace)")
            cal = S["calibration"]
            st.caption(f"{cal['reports']} reports, Brier score {cal['brier']:.4f}")
            st.dataframe(pd.DataFrame(cal["bins"]), hide_index=True, use_container_width=True)

        st.subheader("Model mismatch (16 ONUs)")
        mm = S["mismatch"]
        st.dataframe(pd.DataFrame([{"Kind": k, "Method": m, "Accuracy": mm[k][m]["correct_rate"], "False ID": mm[k][m]["false_id_rate"],
                                    "Tests": mm[k][m]["n_tests"]} for k in mm for m in METHODS]),
                     hide_index=True, use_container_width=True,
                     column_config={k: st.column_config.NumberColumn(format="percent") for k in ("Accuracy", "False ID")})
        with st.expander("Raw trials"):
            trials = pd.DataFrame(load_trials())
            st.dataframe(trials, use_container_width=True, height=360)
