"""Cross-environment check: run RogueTrace (v1 and v1.0.1) on 350 fixed trials and
dump the decisions, then compare dumps made on different machines or library builds.

    python tools/envcheck.py dump here.json          # on each machine (about 2 minutes)
    python tools/envcheck.py compare a.json b.json   # anywhere

Decision columns: verdict, named ONU, stopping reason, tests, disrupted ONU-s, result.
The final confidence is compared separately (last-bit differences are expected).
"""
import json
import platform
import sys

MODELS = ("v1", "v1.0.1")
COLS = ("verdict", "named_onu", "reason", "n_tests", "disrupted_onu_s", "result")


def dump(path):
    import numpy
    import scipy

    from roguetrace.evaluation import KINDS, MethodConfigs, run_trial
    from roguetrace.investigation import RogueTraceConfig
    from roguetrace.planner import PlannerConfig
    from roguetrace.stopping import StoppingConfig

    out = {"numpy": numpy.__version__, "scipy": scipy.__version__, "python": platform.python_version(),
           "machine": platform.machine(), "system": platform.system(), "rows": {}}
    for model in MODELS:
        cfg = MethodConfigs(roguetrace=RogueTraceConfig(planner=PlannerConfig(lam=1.0), stopping=StoppingConfig(stall_tests=8), model=model))
        for kind in KINDS:
            for s in range(100000, 100050):
                r = run_trial(kind, s, 16, "roguetrace", cfg)
                out["rows"][f"{model}|{kind}|{s}"] = [r[c] for c in COLS] + [repr(r["confidence"])]
    with open(path, "w") as f:
        json.dump(out, f)
    print("wrote", path, out["system"], out["machine"], "numpy", out["numpy"], "scipy", out["scipy"])


def compare(a_path, b_path):
    a, b = (json.load(open(p)) for p in (a_path, b_path))
    print("A:", {k: a.get(k) for k in ("system", "machine", "numpy", "scipy")})
    print("B:", {k: b.get(k) for k in ("system", "machine", "numpy", "scipy")})
    for model in MODELS:
        keys = [k for k in a["rows"] if k.startswith(model + "|")]
        dec = [k for k in keys if a["rows"][k][:6] != b["rows"][k][:6]]
        conf = [k for k in keys if a["rows"][k][6] != b["rows"][k][6]]
        print(f"{model}: {len(dec)} of {len(keys)} trials differ in a decision column; "
              f"{len(conf)} differ in the last bits of the final confidence")
        for k in dec[:5]:
            print("   ", k, a["rows"][k][:6], "vs", b["rows"][k][:6])


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "dump":
        dump(sys.argv[2])
    elif len(sys.argv) == 4 and sys.argv[1] == "compare":
        compare(sys.argv[2], sys.argv[3])
    else:
        sys.exit(__doc__)
