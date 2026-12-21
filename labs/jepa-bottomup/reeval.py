import json
import sys
from multiprocessing import Pool
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from body import A_DIM, S_DIM
from bujepa import Learner
from life import CFG, Babble, run_trial
from bench import REFS

SEEDS = list(range(9101, 9121))
SECONDS = 20.0


def job(item):
    kind, name, path, seed = item
    if kind == "actor":
        L = Learner(S_DIM, A_DIM, seed=1)
        L.set_actor(np.load(path))
        r = run_trial(L.act, seed, SECONDS)
    elif kind == "babble":
        r = run_trial(Babble(seed * 13 + 1, CFG["babble_theta"], CFG["babble_sigma"]), seed, SECONDS)
    else:
        pol, raw = REFS[name]
        r = run_trial(pol, seed, SECONDS, raw=raw)
    return name, seed, r


def main():
    runs = [Path(p) for p in sys.argv[1:]]
    items = []
    for run in runs:
        for d in sorted(run.glob("*/life.json")):
            arm = d.parent.name.split("-")[0]
            name = f"{run.name}/{d.parent.name}"
            for sd in SEEDS:
                items.append(("babble" if arm == "A" else "actor", name, str(d.parent / "deployed_actor.npy"), sd))
    for ref in REFS:
        for sd in SEEDS:
            items.append(("ref", ref, "", sd))
    with Pool(16) as pool:
        res = pool.map(job, items, chunksize=4)
    out = {}
    for name, sd, r in res:
        out.setdefault(name, []).append(r)
    by_arm = {}
    for name, trials in out.items():
        key = name.split("/")[-1].split("-")[0] if "/" in name else name
        grp = (name.split("/")[0], key) if "/" in name else ("reference", key)
        by_arm.setdefault(grp, []).append(trials)
    rows = ["| run | arm/ref | robots | feet-only s /20 | longest s | trials ≥10 s | full 20 s | falls/trial | nonfoot ticks |",
            "|---|---|---|---|---|---|---|---|---|"]
    summ = {}
    for (run, key), lives in sorted(by_arm.items()):
        flat = [t for tr in lives for t in tr]
        st = {"robots": len(lives), "trials": len(flat),
              "feet_only_s": float(np.mean([t["feet_only_stand_s"] for t in flat])),
              "feet_only_s_robot_sd": float(np.std([np.mean([t["feet_only_stand_s"] for t in tr]) for tr in lives])),
              "longest_s": float(np.mean([t["longest_feet_only_s"] for t in flat])),
              "sustained_10s": int(sum(t["longest_feet_only_s"] >= 10.0 for t in flat)),
              "full": int(sum(t["longest_feet_only_s"] >= SECONDS - 0.05 for t in flat)),
              "falls": float(np.mean([t["falls"] for t in flat])),
              "nonfoot": int(sum(t["upright_nonfoot_contact_ticks"] for t in flat)),
              "nan": int(sum(t["nan_events"] for t in flat))}
        summ[f"{run}/{key}"] = st
        rows.append(f"| {run} | {key} | {st['robots']} | {st['feet_only_s']:.3f} ± {st['feet_only_s_robot_sd']:.3f} | "
                    f"{st['longest_s']:.3f} | {st['sustained_10s']}/{st['trials']} | {st['full']}/{st['trials']} | "
                    f"{st['falls']:.2f} | {st['nonfoot']} |")
    dest = runs[0] / "reeval_fresh_seeds.json"
    dest.write_text(json.dumps({"seeds": SEEDS, "seconds": SECONDS, "summary": summ, "trials": out}, indent=1))
    (runs[0] / "reeval_fresh_seeds.md").write_text("\n".join(rows) + "\n")
    print("\n".join(rows))


if __name__ == "__main__":
    main()
