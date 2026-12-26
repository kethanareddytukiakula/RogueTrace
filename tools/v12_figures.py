"""Figures of the technical report, drawn only from saved result files.

    python tools/v12_figures.py          (needs matplotlib: pip install -e .[report])

Writes docs/report/figures/*.png. Every figure carries the note "simulated data".
"""

from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from roguetrace.sim.suite import CORE, MISMATCH  # noqa: E402
from roguetrace.study_report import METHOD_NAMES, V12  # noqa: E402

RES, OUT = ROOT / "results" / "v1.2", ROOT / "docs" / "report" / "figures"
SLOTS = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2"]
COLOR = dict(zip(METHOD_NAMES, SLOTS))
INK, MUTED, GRID = "#191919", "#666666", "#e2e2e2"
BLUES = matplotlib.colors.LinearSegmentedColormap.from_list("b", ["#eef5fe", "#84b9f3", "#338ced", "#1b64be", "#0e3d7e"])
plt.rcParams.update({"font.size": 9, "axes.spines.top": False, "axes.spines.right": False, "axes.edgecolor": "#bbbbbb", "axes.labelcolor": MUTED,
                     "xtick.color": MUTED, "ytick.color": INK, "axes.titlesize": 10, "axes.titleweight": "bold", "axes.titlelocation": "left", "figure.dpi": 200})


def save(fig, name: str) -> None:
    fig.text(0.995, 0.005, "simulated data", ha="right", va="bottom", fontsize=7, color=MUTED)
    fig.savefig(OUT / f"{name}.png", bbox_inches="tight", facecolor="white")
    plt.close(fig)
    print(name)


def bars(ax, names, values, lo, hi, colors, fmt, show_names=True) -> None:
    y = np.arange(len(names))
    ax.barh(y, values, color=colors, height=0.68)
    ax.errorbar(values, y, xerr=[np.maximum(0, np.subtract(values, lo)), np.maximum(0, np.subtract(hi, values))], fmt="none", ecolor=INK, elinewidth=0.8, capsize=2)
    top = max(max(hi), 1e-9)
    for i, v in enumerate(values):
        ax.text(hi[i] + 0.02 * top, i, fmt(v), va="center", fontsize=7.5, color=INK)
    ax.set_yticks(y, names if show_names else [""] * len(names))
    ax.set_xlim(0, top * 1.18)
    ax.invert_yaxis()
    ax.grid(axis="x", color=GRID, linewidth=0.6)
    ax.set_axisbelow(True)
    ax.tick_params(length=0)


def by_method(groups: dict, keys, titles, name: str, scale) -> None:
    sizes = list(groups)
    fig, axes = plt.subplots(len(keys), len(sizes), figsize=(3.1 * len(sizes) + 1, 2.1 * len(keys)), squeeze=False)
    for r, key in enumerate(keys):
        for c, n in enumerate(sizes):
            ms = [m for m in METHOD_NAMES if m in groups[n]]
            d = [groups[n][m][key] for m in ms]
            mid = "rate" if "rate" in d[0] else "mean"
            k = scale[r]
            bars(axes[r][c], [METHOD_NAMES[m] for m in ms], [k * x[mid] for x in d], [k * x["lo"] for x in d], [k * x["hi"] for x in d], [COLOR[m] for m in ms],
                 lambda v: f"{v:.0f}" if v >= 10 else f"{v:.1f}", c == 0)
            axes[r][c].set_title(f"{titles[r]}, {n} ONUs", fontsize=9)
    fig.tight_layout()
    save(fig, name)


def heat(kinds: dict, names, size: str, metric: str, title: str, name: str) -> None:
    ms = [m for m in METHOD_NAMES if m in kinds[names[0]][size]]
    z = np.array([[100 * kinds[k][size][m][metric]["rate"] for m in ms] for k in names])
    fig, ax = plt.subplots(figsize=(7.4, 0.36 * len(names) + 1.5))
    ax.imshow(z, cmap=BLUES, vmin=0, vmax=100, aspect="auto")
    for i in range(z.shape[0]):
        for j in range(z.shape[1]):
            ax.text(j, i, f"{z[i, j]:.0f}", ha="center", va="center", color="white" if z[i, j] > 50 else INK, fontsize=8)
    ax.set_xticks(range(len(ms)), [METHOD_NAMES[m].replace("RogueTrace ", "").replace(" ", "\n") for m in ms])
    ax.set_yticks(range(len(names)), [k.replace("probe_aware_", "attacker: ").replace("_", " ") for k in names])
    ax.tick_params(length=0)
    for s in ax.spines.values():
        s.set_visible(False)
    ax.set_title(title)
    save(fig, name)


def dev_rows(name: str) -> list[dict]:
    return list(csv.DictReader(open(RES / "dev" / f"{name}.csv", newline="", encoding="utf-8")))


def dev_summary(rows, configs, size: str):
    get = lambda c, f: [f(r) for r in rows if r["config"] == c and r["n_onus"] == size]
    return {k: [float(np.mean(get(c, f))) for c in configs] for k, f in {
        "correct": lambda r: 100 * (r["result"] == "correct"), "false_id": lambda r: 100 * (r["result"] == "false_id"),
        "onu_s": lambda r: float(r["healthy_onu_s"])}.items()}


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    S = json.loads((RES / "summary.json").read_text(encoding="utf-8"))
    P = S["parts"]["main"]
    core = P["groups"]["core"]
    by_method(core, ["correct", "false_id"], ["Correct %", "False ID %"], "outcomes", [100, 100])
    by_method(core, ["healthy_onu_s", "time_s"], ["Healthy ONU-s lost", "Seconds to finish"], "effort", [1, 1])
    heat(P["kinds"], [k for k in P["kinds"] if k in CORE], "32", "correct", "Correct %, core scenarios, 32 ONUs", "core-by-scenario")
    heat(P["kinds"], [k for k in P["kinds"] if k in MISMATCH], "32", "correct", "Correct %, model-mismatch scenarios, 32 ONUs", "mismatch-by-scenario")
    attack = [k for k in P["kinds"] if k.startswith("probe_aware")]
    heat(P["kinds"], ["random_intermittent", *attack], "32", "false_id", "False ID %, attackers against an ordinary rogue, 32 ONUs", "attack-false-id")

    fig, axes = plt.subplots(1, 3, figsize=(9, 3.1), sharey=True)
    for ax, n in zip(axes, core):
        ax.plot([0, 1], [0, 1], "--", color="#aaaaaa", linewidth=1)
        for m in (V12, "roguetrace_v1.1", "roguetrace_v1.0.1"):
            b = core[n][m]["reliability"]
            ax.plot([x["mean_stated"] for x in b], [x["observed"] for x in b], "o-", color=COLOR[m], linewidth=1.8, markersize=5, label=METHOD_NAMES[m])
        ax.set_title(f"{n} ONUs")
        ax.set_xlabel("Stated probability")
        ax.grid(color=GRID, linewidth=0.6)
    axes[0].set_ylabel("Share that was right")
    axes[0].legend(frameon=False, fontsize=7.5)
    save(fig, "calibration")

    rows = dev_rows("lambda")
    cfgs = list(dict.fromkeys(r["config"] for r in rows))
    fig, axes = plt.subplots(1, 3, figsize=(9, 2.8))
    for j, (k, t) in enumerate((("correct", "Correct %"), ("false_id", "False ID %"), ("onu_s", "Healthy ONU-s lost"))):
        for i, n in enumerate(("16", "64")):
            axes[j].plot(range(len(cfgs)), dev_summary(rows, cfgs, n)[k], "o-", color=SLOTS[i], linewidth=1.8, label=f"{n} ONUs")
        axes[j].set_xticks(range(len(cfgs)), [c.split("=")[1] for c in cfgs])
        axes[j].set_xlabel("Cost weight λ")
        axes[j].set_title(t)
        axes[j].set_ylim(*{"correct": (0, 100), "false_id": (-0.1, 5)}.get(k, (0, None)))
        axes[j].grid(color=GRID, linewidth=0.6)
    axes[0].legend(frameon=False)
    fig.tight_layout()
    save(fig, "lambda-sweep")

    rows = dev_rows("ablation")
    cfgs = list(dict.fromkeys(r["config"] for r in rows))
    fig, axes = plt.subplots(1, 3, figsize=(9.5, 2.4))
    for j, (k, t) in enumerate((("correct", "Correct %"), ("false_id", "False ID %"), ("onu_s", "Healthy ONU-s lost"))):
        a, b = dev_summary(rows, cfgs, "16")[k], dev_summary(rows, cfgs, "32")[k]
        y = np.arange(len(cfgs))
        axes[j].barh(y - 0.19, a, 0.35, color=SLOTS[0], label="16 ONUs")
        axes[j].barh(y + 0.19, b, 0.35, color=SLOTS[1], label="32 ONUs")
        for i in y:
            for d, v in ((-0.19, a[i]), (0.19, b[i])):
                axes[j].text(v, i + d, f" {v:.1f}", va="center", fontsize=7)
        axes[j].set_yticks(y, cfgs if j == 0 else [""] * len(cfgs))
        axes[j].invert_yaxis()
        axes[j].set_title(t)
        axes[j].set_xlim(0, max(a + b) * 1.2 + 0.1)
        axes[j].tick_params(length=0)
    axes[2].legend(frameon=False, fontsize=7.5, loc="upper left", bbox_to_anchor=(1.0, 1.0))
    fig.tight_layout()
    save(fig, "ablation")

    A = json.loads((RES / "alarm" / "summary.json").read_text(encoding="utf-8"))
    kinds = list(A["by_kind"]["threshold"])
    fig, axes = plt.subplots(1, 2, figsize=(9, 4.6), sharey=True)
    y = np.arange(len(kinds))
    for ax, key, t in ((axes[0], "fired", "Alarm fired, % of scenarios"), (axes[1], "delay", "Mean delay when fired, windows")):
        for i, (m, label) in enumerate((("threshold", "Threshold rule"), ("logistic (interference)", "Learned alarm"))):
            v = [(A["by_kind"][m][k][key] or 0) * (100 if key == "fired" else 1) for k in kinds]
            ax.barh(y + (i - 0.5) * 0.38, v, 0.35, color=SLOTS[i], label=label)
        ax.set_title(t)
        ax.grid(axis="x", color=GRID, linewidth=0.6)
        ax.set_axisbelow(True)
        ax.tick_params(length=0)
    axes[0].set_yticks(y, [k.replace("_", " ") for k in kinds])
    axes[0].invert_yaxis()
    axes[1].legend(frameon=False, loc="lower right", bbox_to_anchor=(1.0, 1.04), ncols=2)
    fig.tight_layout()
    save(fig, "alarms")

    from roguetrace.dashboard import lab_data as lab
    case = lab.run_lab_case(lab.named_scenario("bursty", 16, lab.DEMO_SEED + 1))
    h = np.array(case.outcome.cause_history)
    space = lab.HypothesisSpace(16)
    fig, ax = plt.subplots(figsize=(8, 3))
    for i, c in enumerate(np.argsort(-h.max(0), kind="stable")[:4]):
        ax.plot(h[:, c] * 100, "o-", color=SLOTS[i], linewidth=1.8, markersize=4, label=space.cause_name(int(c)))
    ax.axhline(95, linestyle="--", color="#aaaaaa", linewidth=1)
    ax.set_xticks(range(len(h)))
    ax.set_xticklabels(["start"] + [{"observe": "watch", "slot_move": "slots", "disable_group": "disable", "pause_grants": "pause", "silent_window": "silent"}[s.kind]
                                    + ("*" if s.purpose == "confirm" else "") for s in case.outcome.steps], rotation=60, ha="right", fontsize=7.5)
    ax.set_ylabel("Probability %")
    ax.set_title(f"One investigation: bursty rogue, 16 ONUs, seed {case.scenario.seed} (true rogue: ONU {case.scenario.rogue_onu}; * = confirmation)")
    ax.legend(frameon=False, fontsize=8, ncols=2)
    ax.grid(axis="y", color=GRID, linewidth=0.6)
    save(fig, "example")


if __name__ == "__main__":
    main()
