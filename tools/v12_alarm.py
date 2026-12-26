"""Train and evaluate the V1.2 machine-learning alarm against the threshold alarm.

    python tools/v12_alarm.py            (needs scikit-learn: pip install -e .[ml])

Seeds are split by scenario: training 400000.., development 410000.., test
420000... No scenario contributes windows to two splits. Half of the scenario
types never appear in training.

Two tasks are scored:
  interference  anything wrong (rogue or fibre fault) against a clean network
  rogue         a rogue ONU against everything else, ordinary fibre faults included
"""

from __future__ import annotations

import csv
import json
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sklearn.ensemble import IsolationForest, RandomForestClassifier  # noqa: E402
from sklearn.linear_model import LogisticRegression  # noqa: E402
from sklearn.metrics import average_precision_score  # noqa: E402
from sklearn.pipeline import make_pipeline  # noqa: E402
from sklearn.preprocessing import StandardScaler  # noqa: E402
from sklearn.svm import OneClassSVM  # noqa: E402

from roguetrace.alarm import FEATURES, MIN_WINDOWS, MODEL_PATH, LinearAlarm, passive_stream, stream_features, threshold_scores  # noqa: E402
from roguetrace.detection import DetectorConfig, noise_threshold  # noqa: E402
from roguetrace.evaluation import wilson  # noqa: E402
from roguetrace.sim import PonSimulator  # noqa: E402
from roguetrace.stats import holm, mcnemar  # noqa: E402
from roguetrace.sim.suite import suite_scenario  # noqa: E402

OUT = Path(__file__).resolve().parent.parent / "results" / "v1.2" / "alarm"
HORIZON = 200
SEEN = ("continuous", "periodic", "random_intermittent", "grant_tied", "drop_fault", "feeder_fault", "no_rogue")
UNSEEN = ("bursty", "heavy_tail_burst", "noisy_rogue", "light_traffic", "skewed_victims", "rogue_plus_drop", "attack_low_slow",
          "bursty_feeder", "noisy_link")
FIBRE = ("drop_fault", "feeder_fault", "bursty_feeder")
CLEAN = ("no_rogue",)
SPLITS = {"train": 400_000, "dev": 410_000, "test": 420_000}
SIZES = (16, 32, 64)


def stream(args: tuple[str, int, int]) -> tuple[np.ndarray, np.ndarray]:
    kind, seed, n = args
    sc = suite_scenario(kind, seed, n)
    v, light = passive_stream(PonSimulator(sc, run_seed=seed), HORIZON)
    return stream_features(v, light), threshold_scores(v, light)


def build(split: str, kinds: tuple[str, ...], per_cell: int, pool) -> dict:
    # The clean network gets as many scenarios as all others together would need for a tight false-alarm estimate.
    cells = [(k, SPLITS[split] + s, n) for k in kinds for n in SIZES for s in range(per_cell * (6 if k == "no_rogue" else 1))]
    got = list(pool.map(stream, cells, chunksize=16))
    return {"cells": cells, "kind": np.array([c[0] for c in cells]), "x": np.array([g[0] for g in got]), "count": np.array([g[1] for g in got])}


def is_rogue(kind: np.ndarray) -> np.ndarray:
    return ~np.isin(kind, FIBRE + CLEAN + ("noisy_link",))


def main() -> None:
    t0 = time.time()
    OUT.mkdir(parents=True, exist_ok=True)
    with ProcessPoolExecutor() as pool:
        train = build("train", SEEN, 40, pool)
        dev = build("dev", SEEN, 40, pool)
        test = build("test", SEEN + UNSEEN, 50, pool)
    stride = slice(None, None, 10)  # neighbouring look-backs overlap almost fully
    flat = lambda d, m=slice(None): d["x"][m][:, stride].reshape(-1, len(FEATURES))
    reps = train["x"][:, stride].shape[1]
    y_rogue = np.repeat(is_rogue(train["kind"]), reps)
    y_any = np.repeat(~np.isin(train["kind"], CLEAN), reps)
    x = flat(train)
    clean = flat(train, np.isin(train["kind"], CLEAN))
    rng = np.random.default_rng(1)
    models = {
        "logistic (interference)": make_pipeline(StandardScaler(), LogisticRegression(class_weight="balanced", max_iter=2000)).fit(x, y_any),
        "logistic (rogue)": make_pipeline(StandardScaler(), LogisticRegression(class_weight="balanced", max_iter=2000)).fit(x, y_rogue),
        "random forest (rogue)": RandomForestClassifier(n_estimators=200, min_samples_leaf=20, class_weight="balanced", random_state=1, n_jobs=-1).fit(x, y_rogue),
        "isolation forest": IsolationForest(n_estimators=200, random_state=1, n_jobs=-1).fit(clean),
        "one-class SVM": make_pipeline(StandardScaler(), OneClassSVM(nu=0.01, gamma="scale")).fit(clean[rng.permutation(len(clean))[:3000]]),
    }

    def scores(name: str, d: dict) -> np.ndarray:
        if name == "threshold":
            return d["count"]
        m, xs = models[name], d["x"].reshape(-1, len(FEATURES))
        s = m.predict_proba(xs)[:, 1] if hasattr(m, "predict_proba") else -m.score_samples(xs)
        return np.round(s, 9).reshape(d["x"].shape[:2])  # threads add trees in any order; rounding hides that

    cfg = DetectorConfig()
    m0 = noise_threshold(cfg.window, 0.05, cfg.alpha)
    names = ["threshold", *models]
    dev_s, test_s = {n: scores(n, dev) for n in names}, {n: scores(n, test) for n in names}
    # Every learned alarm gets the largest false-alarm rate on clean development
    # networks that does not exceed the threshold alarm's own rate.
    dev_clean = np.isin(dev["kind"], CLEAN)
    allowed = int((dev_s["threshold"][dev_clean].max(1) >= m0).sum())
    cut = {"threshold": float(m0)}
    for n in models:
        peak = np.sort(dev_s[n][dev_clean].max(1))[::-1]
        cut[n] = float(np.nextafter(peak[allowed], np.inf))

    kinds = test["kind"]
    tasks = {"interference": (~np.isin(kinds, CLEAN), kinds != "noisy_link"), "rogue": (is_rogue(kinds), np.ones(len(kinds), bool))}
    summary: dict = {"threshold_m": m0, "cut": cut, "dev_clean": [allowed, int(dev_clean.sum())], "tasks": {}, "by_kind": {}, "seen": {}}
    rows = []
    for n in names:
        fired = test_s[n] >= cut[n]
        alarm = fired.any(1)
        first = np.where(alarm, fired.argmax(1) + MIN_WINDOWS, np.nan)
        for c, a, f, peak in zip(test["cells"], alarm, first, test_s[n].max(1)):
            rows.append({"alarm": n, "kind": c[0], "seed": c[1], "n_onus": c[2], "fired": bool(a), "delay_windows": None if np.isnan(f) else int(f), "peak_score": float(peak)})
        for task, (pos, use) in tasks.items():
            p, a = pos[use], alarm[use]
            tp, fp, fn, tn = int((a & p).sum()), int((a & ~p).sum()), int((~a & p).sum()), int((~a & ~p).sum())
            prec, rec = tp / max(tp + fp, 1), tp / max(tp + fn, 1)
            summary["tasks"].setdefault(task, {})[n] = {
                "tp": tp, "fp": fp, "fn": fn, "tn": tn, "precision": prec, "recall": rec, "recall_ci": wilson(tp, tp + fn),
                "fpr": fp / max(fp + tn, 1), "fpr_ci": wilson(fp, fp + tn), "f1": 2 * prec * rec / max(prec + rec, 1e-12),
                "pr_auc": float(average_precision_score(p, test_s[n].max(1)[use])),
                "delay": float(np.nanmean(first[use][p & a])) if (p & a).any() else None}
        summary["by_kind"][n] = {k: {"fired": float(alarm[kinds == k].mean()), "n": int((kinds == k).sum()),
                                     "delay": None if not alarm[kinds == k].any() else float(np.nanmean(first[kinds == k]))} for k in SEEN + UNSEEN}

    # Paired comparison with the threshold rule on the same scenarios: right = fired exactly when it should.
    pairs = []
    for task, (pos, use) in tasks.items():
        ok = {n: ((test_s[n] >= cut[n]).any(1) == pos)[use] for n in names}
        pairs += [(task, n, *mcnemar(ok[n], ok["threshold"])) for n in models]
    summary["mcnemar"] = [{"task": t, "alarm": n, "only_ml_right": i, "only_threshold_right": j, "p_holm": h}
                          for (t, n, i, j, _), h in zip(pairs, holm([q[4] for q in pairs]))]

    # Calibration of the shipped probability, per look-back, on the test split without noisy links.
    # Training weighted "clean" and "interference" equally, so the two classes get equal weight here too.
    ship = "logistic (interference)"
    use = kinds != "noisy_link"
    p = test_s[ship][use][:, stride].ravel()
    y = np.repeat(~np.isin(kinds[use], CLEAN), test_s[ship][:, stride].shape[1])
    w = np.where(y, 0.5 / y.sum(), 0.5 / (~y).sum())
    edges = (0, 0.1, 0.25, 0.5, 0.75, 0.9, 1.0 + 1e-9)
    bins = []
    for lo, hi in zip(edges[:-1], edges[1:]):
        m = (p >= lo) & (p < hi)
        bins.append({"bin": f"{lo:g}-{min(hi, 1):g}", "n": int(m.sum()), "weight": float(w[m].sum()),
                     "mean_stated": float(np.average(p[m], weights=w[m])), "observed": float(np.average(y[m], weights=w[m]))})
    summary["calibration"] = {"model": ship, "brier": float(np.sum(w * (p - y) ** 2)),
                              "ece": sum(b["weight"] * abs(b["mean_stated"] - b["observed"]) for b in bins), "bins": bins}
    pipe = models[ship]
    model = LinearAlarm(tuple(map(float, pipe[0].mean_)), tuple(map(float, pipe[0].scale_)), tuple(map(float, pipe[1].coef_[0])),
                        float(pipe[1].intercept_[0]), cut[ship],
                        "Logistic regression, interference vs clean network, simulated data only. Trained by tools/v12_alarm.py on seeds 400000+.")
    MODEL_PATH.write_text(model.to_json() + "\n", encoding="utf-8", newline="\n")
    assert np.allclose(model.probability(test["x"][0]), test_s[ship][0], atol=1e-8)
    summary["weights"] = dict(zip(FEATURES, model.coef))

    with open(OUT / "alarms.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    (OUT / "summary.json").write_text(json.dumps(summary, indent=1), encoding="utf-8", newline="\n")
    pc = lambda v: f"{100 * v:.1f}"
    ci = lambda c: f"({100 * c[0]:.1f}-{100 * c[1]:.1f})"
    md = ["# Alarm study: threshold rule against learned alarms", "",
          "Simulated traffic only. `python tools/v12_alarm.py`. One decision per scenario: did the alarm fire within 200 windows of ordinary traffic?",
          f"Test split: {len(kinds)} scenarios (seeds 420000+, 16/32/64 ONUs), {len(UNSEEN)} of {len(SEEN + UNSEEN)} scenario types never seen in training.",
          f"Threshold rule: at least {m0} bad windows in the last 20. Every learned alarm was set, on development networks, to at most the rule's own "
          f"false-alarm count ({allowed} of {int(dev_clean.sum())} clean networks).", ""]
    for task, res in summary["tasks"].items():
        md += [f"## Task: {task}", "", "| Alarm | Precision % | Recall % (95% CI) | False-positive rate % (95% CI) | F1 | PR-AUC | Mean delay (windows) |", "|---|---|---|---|---|---|---|"]
        for n, r in res.items():
            md.append(f"| {n} | {pc(r['precision'])} | {pc(r['recall'])} {ci(r['recall_ci'])} | {pc(r['fpr'])} {ci(r['fpr_ci'])} | {r['f1']:.3f} | {r['pr_auc']:.3f} | {r['delay']:.1f} |")
        md.append("")
    md += ["## Share of scenarios in which the alarm fired (%)", "", "| Scenario | " + " | ".join(names) + " |", "|---|" + "---|" * len(names)]
    for k in SEEN + UNSEEN:
        md.append(f"| {k}{'' if k in SEEN else ' (unseen)'} | " + " | ".join(pc(summary["by_kind"][n][k]["fired"]) for n in names) + " |")
    md += ["", "## Mean delay when it fired (windows)", "", "| Scenario | " + " | ".join(names) + " |", "|---|" + "---|" * len(names)]
    for k in SEEN + UNSEEN:
        md.append(f"| {k} | " + " | ".join("-" if summary["by_kind"][n][k]["delay"] is None else f"{summary['by_kind'][n][k]['delay']:.1f}" for n in names) + " |")
    c = summary["calibration"]
    md += ["", f"## Calibration of the shipped model ({ship})", "", f"Per look-back, clean and faulty networks weighted equally as in training: Brier {c['brier']:.3f}, ECE {c['ece']:.3f}. "
           "A look-back that falls into a quiet spell of a faulty network still counts as faulty, so no alarm can reach a Brier score of 0. "
           "The stated probability is not valid for another mix of clean and faulty networks without adjusting the prior odds.", "",
           "| Stated | Look-backs | Mean stated | Observed |", "|---|---|---|---|"]
    md += [f"| {b['bin']} | {b['n']} | {b['mean_stated']:.3f} | {b['observed']:.3f} |" for b in bins]
    md += ["", "## Paired comparison with the threshold rule (exact McNemar, Holm-adjusted)", "",
           "| Task | Alarm | Only this alarm right | Only the threshold right | Adjusted p |", "|---|---|---|---|---|"]
    md += [f"| {r['task']} | {r['alarm']} | {r['only_ml_right']} | {r['only_threshold_right']} | {r['p_holm']:.2g} |" for r in summary["mcnemar"]]
    md += ["", "## Weights of the shipped model (standardised features)", "", "| Feature | Weight |", "|---|---|"] + [f"| {k} | {v:+.2f} |" for k, v in summary["weights"].items()]
    (OUT / "REPORT.md").write_text("\n".join(md) + "\n", encoding="utf-8", newline="\n")
    print("\n".join(md), f"\n{time.time() - t0:.0f} s")


if __name__ == "__main__":
    main()
