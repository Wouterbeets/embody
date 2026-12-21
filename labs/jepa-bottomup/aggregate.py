import json
import math
import sys
from pathlib import Path

import numpy as np

DEPLOY = {"A": "babble", "B": "actor", "C": "actor", "D": "actor"}


def sign_p(w, l):
    n = w + l
    if n == 0:
        return 1.0
    k = min(w, l)
    return min(1.0, 2.0 * sum(math.comb(n, i) for i in range(k + 1)) / 2 ** n)


def trial_stats(trials):
    f = lambda k: float(np.mean([t[k] for t in trials]))
    return {"feet_only_s": f("feet_only_stand_s"), "longest_s": f("longest_feet_only_s"),
            "first_break_s": f("first_break_s"), "falls": f("falls"),
            "nonfoot_ticks": f("upright_nonfoot_contact_ticks"),
            "sustained_10s": int(sum(t["longest_feet_only_s"] >= 10.0 for t in trials)),
            "full": int(sum(t["longest_feet_only_s"] >= t["sim_s"] - 0.05 for t in trials)), "n": len(trials),
            "nan": int(sum(t["nan_events"] for t in trials))}


def main():
    run = Path(sys.argv[1])
    lives = {}
    for p in sorted(run.glob("*/life.json")):
        r = json.loads(p.read_text())
        lives.setdefault(r["arm"], {})[r["seed"]] = r
    arms = {}
    for arm, by in sorted(lives.items()):
        rows = []
        for sd, r in sorted(by.items()):
            row = {"seed": sd, "wall_s": r["wall_s"], "episodes": r["episodes_n"],
                   "ep_first20_s": r["ep_len_first20_s"], "ep_last20_s": r["ep_len_last20_s"],
                   "train_feet_only_frac": r["train"]["feet_only_stand_s"] / max(1e-9, r["train"]["sim_s"]),
                   "train_longest_s": r["train"]["longest_feet_only_s"],
                   "competence": r["prequential"]["competence_life"], "action_gain": r["prequential"]["action_gain_life"],
                   "pred_mse": r["prequential"]["pred_mse"], "persist_mse": r["prequential"]["persist_mse"],
                   "shuffled_mse": r["prequential"]["shuffled_mse"],
                   "nonfinite": r["nonfinite"] + r["train"]["nan_events"],
                   "promotions": sum(e["action"] == "promote" for e in r["ratchet"]),
                   "rollbacks": sum(e["action"] == "rollback" for e in r["ratchet"]),
                   "peer_promotions": sum(e["action"] == "promote" and e["bet"].startswith("peer:") for e in r["ratchet"]),
                   "peer_rejects": sum(e["action"] == "reject_peer" for e in r["ratchet"]),
                   "incumbent": r["incumbent"], "frontier_depth_s": r["frontier_depth_s"]}
            for mode, trials in r["eval"].items():
                st = trial_stats(trials)
                for k, v in st.items():
                    row[f"eval_{mode}_{k}"] = v
            row["eval_deployed_feet_only_s"] = row[f"eval_{DEPLOY[arm]}_feet_only_s"]
            row["eval_deployed_longest_s"] = row[f"eval_{DEPLOY[arm]}_longest_s"]
            rows.append(row)
        keys = [k for k in rows[0] if isinstance(rows[0][k], (int, float)) and k != "seed" and rows[0][k] is not None]
        mean = {k: float(np.mean([x[k] for x in rows if x.get(k) is not None])) for k in keys}
        sd = {k: float(np.std([x[k] for x in rows if x.get(k) is not None])) for k in keys}
        arms[arm] = {"n": len(rows), "mean": mean, "sd": sd, "rows": rows}
    pairs = {}
    for a, b in (("B", "A"), ("C", "A"), ("D", "A"), ("C", "B"), ("D", "C"), ("D", "B")):
        if a not in lives or b not in lives:
            continue
        common = sorted(set(lives[a]) & set(lives[b]))
        out = {}
        for metric in ("eval_deployed_feet_only_s", "eval_deployed_longest_s", "ep_last20_s", "train_feet_only_frac"):
            da = {x["seed"]: x[metric] for x in arms[a]["rows"]}
            db = {x["seed"]: x[metric] for x in arms[b]["rows"]}
            d = [da[s] - db[s] for s in common]
            w, l = sum(x > 1e-9 for x in d), sum(x < -1e-9 for x in d)
            out[metric] = {"mean_diff": float(np.mean(d)), "sd_diff": float(np.std(d)), "wins": w, "losses": l,
                           "ties": len(d) - w - l, "sign_p": sign_p(w, l), "n": len(d)}
        pairs[f"{a}-{b}"] = out
    refs = {}
    rp = run / "references.json"
    if rp.exists():
        refs = {k: trial_stats(v) for k, v in json.loads(rp.read_text()).items()}
    summ = {"run": run.name, "arms": arms, "paired": pairs, "references": refs}
    (run / "summary.json").write_text(json.dumps(summ, indent=1))
    lines = ["| arm | n | eval feet-only s /20 (deployed) | longest s | first break s | trials ≥10 s / full 20 s | eval falls | nonfoot ticks | mpc feet-only s | ep len first20 → last20 s | competence | action_gain | promotions/rollbacks | nonfinite |",
             "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for arm, d in arms.items():
        m, s = d["mean"], d["sd"]
        mode = DEPLOY[arm]
        mpc = f"{m['eval_mpc_feet_only_s']:.3f} ± {s['eval_mpc_feet_only_s']:.3f}" if "eval_mpc_feet_only_s" in m else "-"
        lines.append(
            f"| {arm} | {d['n']} | {m['eval_deployed_feet_only_s']:.3f} ± {s['eval_deployed_feet_only_s']:.3f} | "
            f"{m['eval_deployed_longest_s']:.3f} | {m[f'eval_{mode}_first_break_s']:.3f} | "
            f"{round(m[f'eval_{mode}_sustained_10s'] * d['n'])}/{round(m[f'eval_{mode}_full'] * d['n'])} of {round(m[f'eval_{mode}_n'] * d['n'])} | {m[f'eval_{mode}_falls']:.1f} | "
            f"{m[f'eval_{mode}_nonfoot_ticks']:.1f} | {mpc} | {m['ep_first20_s']:.3f} → {m['ep_last20_s']:.3f} | "
            f"{m['competence']:.3f} | {m['action_gain']:.3f} | {m['promotions']:.1f}/{m['rollbacks']:.1f} | {int(m['nonfinite'] * d['n'])} |")
    lines += ["", "| reference (not an arm) | feet-only s /20 | longest s | first break s | trials ≥10 s / full 20 s | falls | nonfoot ticks |", "|---|---|---|---|---|---|---|"]
    for k, v in refs.items():
        lines.append(f"| {k} | {v['feet_only_s']:.3f} | {v['longest_s']:.3f} | {v['first_break_s']:.3f} | {v['sustained_10s']}/{v['full']} of {v['n']} | {v['falls']:.1f} | {v['nonfoot_ticks']:.1f} |")
    lines += ["", "| pair | metric | mean diff ± sd | wins/losses/ties | sign p |", "|---|---|---|---|---|"]
    for pk, pv in pairs.items():
        for mk, mv in pv.items():
            lines.append(f"| {pk} | {mk} | {mv['mean_diff']:+.3f} ± {mv['sd_diff']:.3f} | {mv['wins']}/{mv['losses']}/{mv['ties']} | {mv['sign_p']:.3f} |")
    (run / "summary.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
