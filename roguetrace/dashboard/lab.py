"""RogueTrace dashboard for V1.2.

Run:  streamlit run roguetrace/dashboard/lab.py

The V1 dashboard is still available as roguetrace/dashboard/app.py.
"""

from __future__ import annotations

import json
import math

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from roguetrace.dashboard import lab_data as lab
from roguetrace.sim.suite import ATTACKERS, CORE, MISMATCH, SUITE
from roguetrace.study import STUDY_METHODS, V12
from roguetrace.study_report import METHOD_NAMES

SLOTS = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2"]
COLOR = dict(zip(STUDY_METHODS, SLOTS))
GRAY, CRITICAL, GRID = "#8c8c8c", "#dc3c3d", "rgba(128,128,128,0.2)"
BLUES = [[0.0, "#cce3fd"], [0.25, "#84b9f3"], [0.5, "#338ced"], [0.75, "#1b64be"], [1.0, "#0e3d7e"]]
FULL = {"width": "stretch"} if tuple(map(int, st.__version__.split(".")[:2])) >= (1, 50) else {"use_container_width": True}
VERDICT = {"rogue": "Rogue found", "no_rogue": "No rogue ONU", "inconclusive": "Escalate"}

st.set_page_config(page_title="RogueTrace", layout="wide")


def show(fig: go.Figure, height: int, key: str, **kw) -> None:
    fig.update_layout(height=height, margin=dict(l=10, r=10, t=44, b=10), paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)", **kw)
    fig.update_xaxes(gridcolor=GRID, zeroline=False, automargin=True)
    fig.update_yaxes(gridcolor=GRID, zeroline=False, automargin=True)
    st.plotly_chart(fig, key=key, **FULL)


def table(rows, **kw) -> None:
    st.dataframe(pd.DataFrame(rows), hide_index=True, **FULL, **kw)


def pct(label: str | None = None):
    return st.column_config.NumberColumn(label, format="percent")


@st.cache_data(show_spinner="Running the simulated investigation...", max_entries=64)
def cached_case(spec: str, method: str, limits: str):
    s = json.loads(spec)
    sc = lab.custom_scenario(**s["custom"]) if "custom" in s else lab.named_scenario(**s["named"])
    return lab.run_lab_case(sc, method, lab.study_config(**json.loads(limits)))


@st.cache_data(show_spinner="Running both alarms...", max_entries=64)
def cached_alarms(spec: str):
    s = json.loads(spec)
    return lab.alarm_traces(lab.custom_scenario(**s["custom"]) if "custom" in s else lab.named_scenario(**s["named"]))


# ------------------------------------------------------------------ controls
side = st.sidebar
side.title("RogueTrace V1.2")
side.caption("Simulated data. No real network is connected.")
source = side.radio("Scenario", ["From the test suite", "Build my own"], horizontal=True)
n = side.select_slider("ONUs on the PON", [8, 16, 32, 64, 128], 16)
seed = int(side.number_input("Seed", 0, 10_000_000, lab.DEMO_SEED + 1, help="The same seed always gives the same run. 900000 and up is never used for tuning or evaluation."))
eps = side.slider("False-error rate", 0.0, 0.3, 0.05, 0.01, help="Share of windows with an error that nothing caused. The model assumes 0.05.")
q = side.slider("Detection chance", 0.4, 1.0, 0.9, 0.05, help="Chance that a rogue transmission is noticed. The model assumes 0.9.")
if source == "From the test suite":
    name = side.selectbox("Fault scenario", SUITE, index=SUITE.index("random_intermittent"), format_func=lambda k: k.replace("_", " "))
    # At the slider defaults a suite scenario keeps its own noise level.
    spec = {"named": {"name": name, "n_onus": n, "seed": seed, "eps": None if eps == 0.05 else eps, "q": None if q == 0.9 else q}}
    if name in ATTACKERS:
        side.warning("Adversarial stress test: this rogue watches the tests and reacts to them.")
    elif name in MISMATCH:
        side.info("This scenario breaks one of the model's assumptions on purpose.")
else:
    fault = side.selectbox("Fault type", list(lab.FAULT_TYPES))
    onu = int(side.number_input("Faulty ONU", 1, n, min(7, n), disabled=fault.startswith(("Nothing", "Fault on the shared"))))
    activity = side.selectbox("Activity pattern", lab.ACTIVITIES)
    duty = side.slider("Share of time active", 0.05, 0.6, 0.25, 0.05, disabled=activity == "continuous")
    burst = side.slider("Mean burst length (windows)", 2, 20, 6, disabled=activity in ("continuous", "random"))
    comply = side.slider("Obeys disable commands", 0.0, 1.0, 1.0, 0.25, disabled=not fault.startswith("Rogue"), help="1 always, 0 never.")
    spec = {"custom": dict(fault=fault, onu=onu, activity=activity, duty=duty, burst=float(burst), compliance=comply, n_onus=n, seed=seed, eps=eps, q=q)}
method = side.selectbox("Method", STUDY_METHODS, format_func=METHOD_NAMES.get)
defaults = lab.study_config().adaptive.planner
with side.expander("Safety limits and cost"):
    lam = st.slider("Weight of disruption (λ)", 0.0, 4.0, float(defaults.lam), 0.25)
    frac = st.slider("Largest group, share of ONUs", 0.05, 0.5, defaults.limits.max_group_fraction, 0.05)
    per_test = st.slider("Limit per test (ONU-seconds)", 8, 256, int(defaults.limits.max_test_disruption_onu_s), 8)
    per_onu = st.slider("Total limit (seconds x number of ONUs)", 1.0, 20.0, defaults.limits.disruption_budget_per_onu_s, 1.0)
    max_time = st.slider("Time budget (s)", 60, 900, 600, 60)
    st.caption("λ and the disruption limits apply to V1.2. The time budget applies to every method.")
limits = json.dumps(dict(lam=lam, group_fraction=frac, per_test=float(per_test), per_onu=per_onu, max_time_s=float(max_time)))
reveal = side.toggle("Show the true cause", value=False, help="Hidden from every method. Off by default, as an engineer would see it.")
spec_key = json.dumps(spec)
case = cached_case(spec_key, method, limits)
out, sc, rec = case.outcome, case.scenario, case.record

tabs = st.tabs(["Live investigation", "Compare methods", "Alarms", "Evaluation results", "Run experiments"])


# ------------------------------------------------------- A-D: live investigation
def topology(step: int) -> go.Figure:
    status = lab.onu_states(case, step)
    probs = [r["P(rogue)"] or 0.0 for r in status]
    believes = out.belief_history is not None
    cols = 1 if n <= 16 else 2 if n <= 32 else 4 if n <= 64 else 8
    per = math.ceil(n / cols)
    xs = [2.0 + 1.3 * (i // per) for i in range(n)]
    ys = [1 - 2 * ((i % per) / max(per - 1, 1)) for i in range(n)]
    off = [r["Status"] != "in service" for r in status]
    fig = go.Figure()
    for flag, dash in ((False, "solid"), (True, "dot")):
        px, py = [], []
        for i in range(n):
            if off[i] == flag:
                px += [0.8, xs[i], None]
                py += [0, ys[i], None]
        fig.add_trace(go.Scatter(x=px, y=py, mode="lines", line=dict(color="rgba(140,140,140,0.45)", width=1, dash=dash), hoverinfo="skip", showlegend=False))
    fig.add_trace(go.Scatter(x=[0, 0.8], y=[0, 0], mode="lines+markers+text", text=["OLT", "Splitter"], textposition="bottom center",
                             marker=dict(symbol=["square", "diamond"], size=[22, 13], color="#5c5c5c"), line=dict(color="#5c5c5c", width=3), hoverinfo="skip", showlegend=False))
    lead = int(np.argmax(probs)) if believes else -1
    fig.add_trace(go.Scatter(
        x=xs, y=ys, mode="markers+text", textposition="middle right", showlegend=False, hoverinfo="text",
        text=[f"{i + 1}" + (f"  {probs[i]:.0%}" if believes and (probs[i] >= 0.1 or i == lead) else "") for i in range(n)],
        hovertext=[f"ONU {r['ONU']}: {r['Status']}<br>damaged bursts seen: {r['Damaged bursts seen']}" + (f"<br>P(rogue) {r['P(rogue)']:.1%}" if believes else "") for r in status],
        marker=dict(size=[10 + 14 * p for p in probs], color=probs if believes else [float(r["Tested"]) for r in status], cmin=0, cmax=1, colorscale=BLUES,
                    symbol=["x" if o else "circle" for o in off], line=dict(width=1, color="#ffffff"),
                    colorbar=dict(title="P(rogue)" if believes else "tested", thickness=10, len=0.6, tickformat=".0%"))))
    truth = sc.rogue_onu or (sc.faults[0].onu if sc.faults else None)
    if reveal and truth:
        fig.add_trace(go.Scatter(x=[xs[truth - 1]], y=[ys[truth - 1]], mode="markers", hoverinfo="skip", showlegend=False,
                                 marker=dict(size=32, symbol="circle-open", color=CRITICAL, line=dict(width=2.5))))
    fig.update_xaxes(visible=False, range=[-0.3, max(xs) + 1.2])
    fig.update_yaxes(visible=False, range=[-1.2, 1.12])
    fig.update_layout(title="Network (x = taken out of service by this test)")
    return fig


def truth_text() -> str:
    if sc.rogue is not None:
        r = sc.rogue
        text = f"ONU {r.onu} is the rogue ({r.mode.value.replace('_', ' ')}, active {r.activity.duty:.0%} of the time, obeys disable: {r.compliance:.0%})"
    else:
        text = "no rogue ONU"
    for f in sc.faults:
        text += f"; {f.location.value} fibre fault" + (f" at ONU {f.onu}" if f.onu else "")
    return text


with tabs[0]:
    st.header("Live investigation")
    c = st.columns(6)
    c[0].metric("Named rogue" if out.onu else "Result", f"ONU {out.onu}" if out.onu else VERDICT[out.verdict])
    lead = "none given"
    if out.location_hint:
        kind, _, where = out.location_hint.partition(":")
        lead = {"rogue": "ONU ", "drop": "Drop fibre ", "branch": "Branch ", "feeder": "Feeder fibre", "none": "Nothing wrong"}[kind] + where
    c[1].metric("Leading explanation", lead, help=None if out.location_prob is None else f"Probability {out.location_prob:.1%}")
    c[2].metric("Tests", out.n_tests)
    c[3].metric("Time", f"{out.time_s:.0f} s")
    c[4].metric("Service lost", f"{out.disrupted_onu_s:.0f} ONU-s", help="ONU-seconds without upstream service, all ONUs.")
    c[5].metric("Model fit", "n/a" if out.mismatch_z is None else ("poor" if out.mismatch_flag else "ok"),
                help="Compares how surprising the data were with how surprising the model expected them to be.")
    st.write(f"**Why it stopped:** {lab.reason_text(out.reason)}.")
    if reveal:
        st.info(f"True cause: {truth_text()}. Scored as **{rec['result'].replace('_', ' ')}**. Healthy ONU-seconds lost: {rec['healthy_onu_s']:.0f}.")

    T = out.n_tests
    step = st.slider("Replay: after test", 0, T, T) if T else 0
    cur = out.steps[step - 1] if step else None
    st.caption(f"Test {step}: {cur.label} ({cur.purpose}). Interference in {cur.errored_windows} of {cur.windows} windows; {cur.disrupted_onu_s:.0f} ONU-s without service."
               if cur else "Before any test.")
    left, right = st.columns([1, 1.15])
    with left:
        show(topology(step), max(400, 15 * min(n, 32)), "topology")
    with right:
        if out.cause_history:
            hist = np.array(out.cause_history)
            ids = [int(i) for i in np.argsort(-hist.max(0), kind="stable")[:5]]
            space = lab.HypothesisSpace(n)
            fig = go.Figure()
            for k, i in enumerate(ids):
                fig.add_trace(go.Scatter(y=hist[:, i], name=space.cause_name(i), mode="lines+markers", line=dict(color=SLOTS[k], width=2), marker=dict(size=7)))
            fig.add_trace(go.Scatter(y=1 - hist[:, ids].sum(1), name="everything else", mode="lines", line=dict(color=GRAY, width=2, dash="dot")))
            fig.add_hline(y=0.95, line=dict(color=GRAY, dash="dash", width=1), annotation_text="95% needed", annotation_position="bottom left")
            fig.add_vline(x=step, line=dict(color=GRAY, width=1))
            fig.update_yaxes(tickformat=".0%", range=[0, 1.04])
            fig.update_xaxes(title="After test")
            show(fig, 400, "beliefs", title="Probability of each explanation", hovermode="x unified", legend=dict(orientation="h", y=-0.22))
        elif out.belief_history:
            hist = np.array(out.belief_history)
            fig = go.Figure()
            for k, i in enumerate(int(j) for j in np.argsort(-hist.max(0), kind="stable")[:5]):
                fig.add_trace(go.Scatter(y=hist[:, i], name="no ONU at fault" if i == n else f"ONU {i + 1}", mode="lines+markers", line=dict(color=SLOTS[k], width=2)))
            fig.update_yaxes(tickformat=".0%", range=[0, 1.04])
            show(fig, 400, "beliefs", title="Probability of each culprit", hovermode="x unified", legend=dict(orientation="h", y=-0.22))
        else:
            st.info(f"{METHOD_NAMES[method]} follows fixed rules and keeps no probabilities.")

    if out.cause_history:
        a, b = st.columns(2)
        with a:
            st.subheader("Explanations now")
            table(lab.causes(case, step), column_config={"probability": st.column_config.ProgressColumn(format="percent", min_value=0, max_value=1)})
            if step and cur:
                mech = cur.extra["mechanisms_after"]
                st.caption("By type: " + ", ".join(f"{k.replace('_', ' ')} {v:.0%}" for k, v in sorted(mech.items(), key=lambda t: -t[1]) if v >= 0.005))
        with b:
            st.subheader("What the last test changed")
            if step:
                table(lab.belief_change(case, step), column_config={k: pct() for k in ("before", "after", "change")})
                vic = cur.extra["victims"]
                st.caption("Damaged bursts in this test: " + (", ".join(f"ONU {k} x{v}" for k, v in vic.items()) or "none"))
            else:
                st.caption("Move the replay slider to a test.")

        st.subheader("How the planner chose")
        picks = [s.index + 1 for s in out.steps if s.extra.get("candidates")]
        if step in picks:
            cands = lab.explain_candidates(cur.extra["candidates"], lam)
            st.write(f"**Test {step}: {cur.label}.** Expected to teach {cur.extra['info_gain']:.2f} bit at a cost of {lam * cur.extra['cost']:.2f} bit.")
            table(cands, height=300, column_config={k: st.column_config.NumberColumn(format="%.3f") for k in ("Information gain (bit)", "Cost", "Score")}
                  | {"Healthy ONU-s": st.column_config.NumberColumn(format="%.0f"), "Reason": st.column_config.TextColumn(width="large")})
        elif cur is not None and cur.purpose == "confirm":
            bf = cur.extra.get("bayes_factor")
            st.write(f"Test {step} is a confirmation of ONU {cur.extra['suspect']}. The stopping rule asks for it, not the planner."
                     + (f" The confirmation windows favour this ONU by a factor of {bf:,.3g}; at least 3 is needed." if bf is not None else ""))
        else:
            st.caption("Move the replay slider to a test.")

    st.subheader("Evidence so far")
    table([{"Test": s.index + 1, "Purpose": s.purpose, "Action": s.label, "Bad windows": f"{s.errored_windows}/{s.windows}", "Stray light": s.idle_light_windows,
            "ONU-s lost": s.disrupted_onu_s, "Uncertainty after (bit)": s.extra.get("entropy_after"), "Fit (Z)": s.extra.get("mismatch_z"), "Elapsed s": s.elapsed_s}
           for s in out.steps[:step]] or [{"Test": "none yet"}],
          column_config={"Uncertainty after (bit)": st.column_config.NumberColumn(format="%.2f"), "Fit (Z)": st.column_config.NumberColumn(format="%.1f")})
    st.download_button("Download this log", lab.case_log(case), f"{sc.name}-{method}.txt")

# ----------------------------------------------------------------- compare
with tabs[1]:
    st.header("Every method on this scenario")
    st.caption("Same scenario, same random draws, same shared budgets. One run is an example, not evidence; see Evaluation results.")
    if st.toggle("Run all methods", value=False, key="compare", help="Takes a few seconds, longer above 64 ONUs."):
        rows = []
        for m in STUDY_METHODS:
            x = cached_case(spec_key, m, limits)
            rows.append({"Method": METHOD_NAMES[m], "Result": VERDICT[x.outcome.verdict], "Named ONU": x.outcome.onu, "Scored": x.record["result"].replace("_", " ") if reveal else "hidden",
                         "Tests": x.outcome.n_tests, "Time s": x.outcome.time_s, "ONU-s without service": x.outcome.disrupted_onu_s, "Stopped because": x.outcome.reason.replace("_", " ")})
        table(rows)
        if not reveal:
            st.caption("Turn on 'Show the true cause' to see which answers are right.")

# ------------------------------------------------------------------ E: alarms
with tabs[2]:
    st.header("Threshold alarm and learned alarm")
    st.caption("An alarm only says that something is wrong. It never names an ONU. The threshold rule is the default.")
    tr = cached_alarms(spec_key)
    truth = tr["something_wrong"]

    def verdict_of(at: int | None) -> str:
        said = f"fired after {at} windows" if at else "stayed quiet"
        if not reveal:
            return said
        return said + {(True, True): " (correct)", (True, False): " (false alarm)", (False, True): " (missed)", (False, False): " (correct)"}[(at is not None, truth)]

    a, b = st.columns(2)
    for col, title, y, limit, at, key in ((a, "Threshold rule: bad windows in the last 20", tr["count"], tr["count_limit"], tr["threshold_alarm_at"], "al1"),
                                          (b, "Learned alarm: probability of interference", tr["probability"], tr["probability_limit"], tr["ml_alarm_at"], "al2")):
        with col:
            st.write(f"**{title.split(':')[0]}** {verdict_of(at)}.")
            fig = go.Figure(go.Scatter(x=tr["window"], y=y, mode="lines", line=dict(color=SLOTS[0], width=2), name="score"))
            fig.add_hline(y=limit, line=dict(color=GRAY, dash="dash", width=1), annotation_text="alarm level")
            if at:
                fig.add_trace(go.Scatter(x=[at], y=[y[at - tr["window"][0]]], mode="markers", marker=dict(size=11, color=CRITICAL), name="alarm"))
            fig.update_xaxes(title="Window")
            show(fig, 300, key, title=title, showlegend=False)
    contrib = sorted(tr["contributions"].items(), key=lambda t: -abs(t[1]))
    st.write(f"**What the learned alarm looked at** (window {tr['explain_at']})")
    table([{"Feature": k.replace("_", " "), "Value": tr["features"][k], "Pushes towards": "alarm" if v > 0 else "no alarm", "Strength (log-odds)": v} for k, v in contrib],
          column_config={k: st.column_config.NumberColumn(format="%.2f") for k in ("Value", "Strength (log-odds)")})
    study = lab.load_json("summary.json", lab.RESULTS / "alarm")
    if study:
        st.subheader("Alarm study, unseen seeds and fault types")
        task = st.radio("Question", ["interference", "rogue"], horizontal=True, format_func={"interference": "Is anything wrong?", "rogue": "Is a rogue ONU present?"}.get)
        table([{"Alarm": k, "Precision": v["precision"], "Recall": v["recall"], "F1": v["f1"], "PR-AUC": v["pr_auc"], "False alarms": v["fp"], "False-alarm rate": v["fpr"], "Missed": v["fn"], "Mean delay (windows)": v["delay"]}
               for k, v in study["tasks"][task].items()],
              column_config={k: pct() for k in ("Precision", "Recall", "False-alarm rate")} | {k: st.column_config.NumberColumn(format="%.3f") for k in ("F1", "PR-AUC")}
              | {"Mean delay (windows)": st.column_config.NumberColumn(format="%.1f")})
        kinds = list(study["by_kind"]["threshold"])
        fig = go.Figure()
        for k, m in enumerate(("threshold", "logistic (interference)")):
            fig.add_trace(go.Bar(x=[x.replace("_", " ") for x in kinds], y=[study["by_kind"][m][x]["fired"] for x in kinds], name=["Threshold rule", "Learned alarm (logistic)"][k], marker_color=SLOTS[k]))
        fig.update_yaxes(tickformat=".0%")
        show(fig, 360, "alarmkinds", title="How often each alarm fired (no rogue and noisy link: lower is better)", barmode="group", legend=dict(orientation="h", y=-0.45))

# ----------------------------------------------------------------- F: results
with tabs[3]:
    st.header("Evaluation results")
    S = lab.load_json("summary.json")
    if S is None:
        st.warning("No saved evaluation yet. Run `python tools/v12_evaluate.py run`, then `python tools/v12_evaluate.py report`.")
    else:
        r1, r2, r3 = st.columns(3)
        titles = {"main": "Main study", "large": "128 ONUs", "shared": "Same hard limits for all"}
        part = r1.radio("Study", list(S["parts"]), horizontal=True, format_func=lambda k: titles.get(k, k))
        P = S["parts"][part]
        group = r2.radio("Scenarios", list(P["groups"]), horizontal=True, format_func={"core": "Core", "mismatch": "Model mismatch", "attack": "Attackers"}.get)
        size = r3.radio("ONUs", list(P["groups"][group]), horizontal=True)
        G = P["groups"][group][size]
        ms = [m for m in STUDY_METHODS if m in G]
        st.caption(f"Simulated data. {P['trials']:,} trials in this study, {P['seeds_per_cell']} seeds per cell. Bars show 95% intervals.")
        cols = st.columns(3)
        for col, key, title in zip(cols, ("correct", "false_id", "inconclusive"), ("Correct", "Wrong ONU accused", "Rogue not named")):
            with col:
                fig = go.Figure(go.Bar(y=[METHOD_NAMES[m] for m in ms], x=[G[m][key]["rate"] for m in ms], orientation="h", marker_color=[COLOR[m] for m in ms],
                                       error_x=dict(type="data", symmetric=False, thickness=1, array=[G[m][key]["hi"] - G[m][key]["rate"] for m in ms], arrayminus=[G[m][key]["rate"] - G[m][key]["lo"] for m in ms])))
                fig.update_yaxes(autorange="reversed")
                fig.update_xaxes(tickformat=".0%", range=[0, 1])
                show(fig, 300, f"res-{key}", title=title, showlegend=False)
        cols = st.columns(3)
        for col, key, title in zip(cols, ("healthy_onu_s", "time_s", "n_tests"), ("Healthy ONU-seconds lost", "Seconds to finish", "Tests")):
            with col:
                fig = go.Figure(go.Bar(y=[METHOD_NAMES[m] for m in ms], x=[G[m][key]["mean"] for m in ms], orientation="h", marker_color=[COLOR[m] for m in ms],
                                       error_x=dict(type="data", symmetric=False, thickness=1, array=[G[m][key]["hi"] - G[m][key]["mean"] for m in ms], arrayminus=[G[m][key]["mean"] - G[m][key]["lo"] for m in ms])))
                fig.update_yaxes(autorange="reversed")
                show(fig, 300, f"res-{key}", title=title, showlegend=False)
        st.subheader("All numbers")
        table([{"Method": METHOD_NAMES[m], "Correct": G[m]["correct"]["rate"], "False ID": G[m]["false_id"]["rate"], "Inconclusive": G[m]["inconclusive"]["rate"],
                "Right decision": G[m]["right_decision"]["rate"], "Lead right": (G[m]["lead_right"] or {}).get("rate"), "Tests": G[m]["n_tests"]["mean"], "Time s": G[m]["time_s"]["mean"],
                "Healthy ONU-s": G[m]["healthy_onu_s"]["mean"], "Worst test ONU-s": G[m]["worst_test_onu_s"]["mean"], "Brier": G[m]["brier"], "ECE": G[m]["ece"]} for m in ms],
              column_config={k: pct() for k in ("Correct", "False ID", "Inconclusive", "Right decision", "Lead right")}
              | {k: st.column_config.NumberColumn(format="%.1f") for k in ("Tests", "Time s", "Healthy ONU-s", "Worst test ONU-s")} | {k: st.column_config.NumberColumn(format="%.3f") for k in ("Brier", "ECE")})
        a, b = st.columns(2)
        with a:
            metric = st.radio("By scenario", ["correct", "false_id"], horizontal=True, format_func={"correct": "Correct", "false_id": "False ID"}.get)
            ks = [k for k in P["kinds"] if size in P["kinds"][k] and k in {"core": CORE, "mismatch": MISMATCH}.get(group, [x for x in P["kinds"] if x.startswith("probe_aware")])]
            z = [[P["kinds"][k][size][m][metric]["rate"] for m in ms] for k in ks]
            fig = go.Figure(go.Heatmap(z=z, x=[METHOD_NAMES[m].replace("RogueTrace ", "") for m in ms], y=[k.replace("probe_aware_", "").replace("_", " ") for k in ks], colorscale=BLUES, zmin=0, zmax=1,
                                       texttemplate="%{z:.0%}", colorbar=dict(thickness=10, tickformat=".0%")))
            fig.update_yaxes(autorange="reversed")
            show(fig, 130 + 32 * len(ks), "bykind")
        with b:
            fig = go.Figure(go.Scatter(x=[0, 1], y=[0, 1], mode="lines", line=dict(color=GRAY, dash="dash", width=1), hoverinfo="skip", name="perfect"))
            for m in ("roguetrace_v12", "roguetrace_v1.1", "roguetrace_v1.0.1"):
                if m in G and G[m]["reliability"]:
                    rb = G[m]["reliability"]
                    fig.add_trace(go.Scatter(x=[x["mean_stated"] for x in rb], y=[x["observed"] for x in rb], mode="lines+markers", name=METHOD_NAMES[m], line=dict(color=COLOR[m], width=2),
                                             marker=dict(size=9), text=[f"{x['n']} trials" for x in rb], hovertemplate="stated %{x:.1%}, right %{y:.1%}<br>%{text}"))
            fig.update_xaxes(tickformat=".0%", range=[0, 1.03], title="Stated probability of the leading explanation")
            fig.update_yaxes(tickformat=".0%", range=[0, 1.03], title="How often it was right")
            show(fig, 440, "calib", title="Calibration", legend=dict(orientation="h", y=-0.25))
        for key, title, col in (("weaknesses", "Where another method was right significantly more often than V1.2", "correct"),
                                ("false_id_weaknesses", "Where another method accused a wrong ONU significantly less often than V1.2", "false ID")):
            if P.get(key):
                st.subheader(title)
                table([{"Scenario": w["kind"].replace("_", " "), "ONUs": w["n_onus"], "Method": METHOD_NAMES[w["other"]], f"V1.2 {col}": w["ours"], f"Its {col}": w["theirs"],
                        "p (adjusted)": "<0.001" if w["p_holm"] < 0.001 else f"{w['p_holm']:.3f}"} for w in P[key]],
                      column_config={f"V1.2 {col}": pct(), f"Its {col}": pct()})

# ------------------------------------------------------------- G: experiments
with tabs[4]:
    st.header("Run experiments")
    with st.form("batch"):
        a, b = st.columns(2)
        kinds = a.multiselect("Scenarios", SUITE, ["random_intermittent", "bursty", "drop_fault"], format_func=lambda k: k.replace("_", " "))
        methods = b.multiselect("Methods", STUDY_METHODS, [V12, "roguetrace_v1.0.1", "group_testing"], format_func=METHOD_NAMES.get)
        a, b, c3 = st.columns(3)
        sizes = a.multiselect("ONUs", [16, 32, 64], [16])
        first = int(b.number_input("First seed", 0, 10_000_000, lab.DEMO_SEED))
        count = int(c3.number_input("Seeds per scenario", 1, 100, 5))
        go_run = st.form_submit_button("Run batch")
    st.caption("Uses the safety limits set in the sidebar for V1.2.")
    if go_run:
        total = len(kinds) * len(methods) * len(sizes) * count
        if not total:
            st.error("Choose at least one scenario, one method and one size.")
        else:
            bar, done = st.progress(0.0, "Running..."), []
            for row in lab.run_batch(kinds, sizes, methods, first, count, lab.study_config(**json.loads(limits))):
                done.append(row)
                bar.progress(len(done) / total, f"{len(done)} of {total} trials")
            bar.empty()
            st.session_state["batch_rows"] = done
            st.session_state["batch_setup"] = dict(scenarios=kinds, methods=methods, sizes=sizes, first_seed=first, seeds=count, limits=json.loads(limits))
    rows = st.session_state.get("batch_rows")
    if rows:
        df = pd.DataFrame(rows)
        st.write(f"**{len(rows)} simulated trials.** Small batches have wide uncertainty.")
        agg = df.assign(correct=df.result == "correct", false_id=df.result == "false_id").groupby("method", sort=False)[["correct", "false_id", "n_tests", "time_s", "healthy_onu_s"]].mean()
        cols = st.columns(3)
        for col, key, title in zip(cols, ("correct", "false_id", "healthy_onu_s"), ("Correct", "Wrong ONU accused", "Healthy ONU-seconds lost")):
            with col:
                fig = go.Figure(go.Bar(y=[METHOD_NAMES[m] for m in agg.index], x=agg[key], orientation="h", marker_color=[COLOR[m] for m in agg.index]))
                fig.update_yaxes(autorange="reversed")
                if key != "healthy_onu_s":
                    fig.update_xaxes(tickformat=".0%", range=[0, 1])
                show(fig, 240, f"batch-{key}", title=title, showlegend=False)
        a, b, _ = st.columns([1, 1, 3])
        a.download_button("Download CSV", lab.to_csv(rows), "roguetrace-simulated-trials.csv", "text/csv")
        b.download_button("Download JSON", lab.to_json(rows, st.session_state["batch_setup"]), "roguetrace-simulated-trials.json", "application/json")
        st.caption("Evaluation view: these rows and both downloads contain the hidden true cause (rogue_onu, fault_onu) and the score of each trial.")
        st.dataframe(df, hide_index=True, height=320, **FULL)
