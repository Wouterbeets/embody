"""Recompute every campaign table in RETURN.md from the trial receipts alone.

Usage, from the bundle root: python3 -I -B summarise.py [LAB ...]   or   summarise.py --table
Reads out/Lxx/{discovery,freeze,confirmation}.json. Never imports a study. Intervals: percentile bootstrap, 20,000 draws over
whole seed blocks within each regime, regimes weighted equally. They are not corrected for comparing eight arms.
"""

import json
import random
import statistics as st
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DRAWS = 20000
# failures per block in each lab's own unit: (what is counted, count from one side of a pair, denominator, which arm to show)
total = lambda k: lambda s: s["metrics"][k]
FAIL = {
    "L01": ("targets not framed", lambda s: s["metrics"]["targets"] - s["metrics"]["framed"], total("targets"), "C"),
    "L02": ("reaches failed", lambda s: s["metrics"]["episodes"] - s["metrics"]["successes"], total("episodes"), "C"),
    "L03": ("targets not grasped within 15 mm", lambda s: s["metrics"]["targets"] - s["metrics"]["good"], total("targets"), "G"),
    "L04": ("episodes ending over 5 cm away", total("lost"), total("episodes"), "F"),
    "L05": ("blind aims missed", lambda s: s["metrics"]["held_out"] - s["metrics"]["clean_ok"] - s["metrics"]["biased_ok"], total("held_out"), "G"),
    "L06": ("reaches missed or refused", lambda s: s["metrics"]["reaches"] - s["metrics"]["hits"], total("reaches"), "G"),
    "L07": ("walks ended by a contact, for so many trips", total("failures"), total("trips"), "C"),
    "L08": ("episodes with a goal missed", lambda s: s["metrics"]["episodes"] - s["metrics"]["completed"], total("episodes"), "H"),
    "L09": ("attempts credited wrongly", lambda s: s["metrics"]["slots"] - sum(s["metrics"][k] for k in ("ok_caught", "ok_failed", "ok_none")), total("slots"), "F"),
    "L10": ("opportunities missed or withheld", lambda s: s["metrics"]["opportunities"] - s["metrics"]["attempts"] + s["metrics"]["misses"], total("opportunities"), "G"),
    "L11": ("jobs not done", lambda s: round(100 * (600 - s["metrics"]["good"])), lambda s: 60000, "H"),
    "L12": ("episodes ending in a fall", total("falls"), total("episodes"), "E"),
    "L13": ("practice trials ending in a fall", lambda s: round(s["metrics"]["falls"] * s["metrics"]["episodes"]), lambda s: round(s["metrics"]["trials"] * s["metrics"]["episodes"]), "G"),
    "L14": ("transfer cases failed", lambda s: round(480 * (1 - s["score"])), lambda s: 480, "A"),
    "L15": ("new-skill cases failed", lambda s: round(s["metrics"]["cases"] * (1 - s["score"])), total("cases"), "E"),
    "L16": ("test episodes with the load dropped", total("drops"), total("episodes"), "D"),
}



def load(path):
    doc = json.loads(path.read_text())
    arms = {}
    for r in doc["rows"]:
        arm, regime, _ = r["id"].split("/")
        arms.setdefault(arm, {}).setdefault(regime, []).append(r)
    for arm, regimes in arms.items():
        if len(regimes) != 3 or any(len(v) != 12 for v in regimes.values()):
            sys.exit(f"{path}: {arm} does not have 12 blocks in each of 3 regimes")
    return doc["header"], arms


def effect(regimes, seed=20261223):
    rng = random.Random(seed)
    diff = {g: [r["candidate"]["score"] - r["base"]["score"] for r in v] for g, v in sorted(regimes.items())}
    boot = {g: [sum(rng.choices(d, k=12)) / 12 for _ in range(DRAWS)] for g, d in diff.items()}
    cut = lambda x: (sorted(x)[int(.025 * DRAWS)], sorted(x)[int(.975 * DRAWS) - 1])
    out = {g: (st.fmean(d), *cut(boot[g])) for g, d in diff.items()}
    out["mean"] = (st.fmean(m[0] for m in out.values()), *cut([sum(t) / 3 for t in zip(*boot.values())]))
    every = [x for d in diff.values() for x in d]
    return out, (sum(x > 0 for x in every), sum(x < 0 for x in every), sum(x == 0 for x in every))


def show(lab, phase, arms, only=None):
    what, bad, size, lead = FAIL[lab]
    arm = only or lead
    print(f"  {phase} raw counts, {what}, base then {arm}:")
    for g, rows in sorted(arms[arm].items()):
        n = [sum(size(r[w]) for r in rows) for w in ("base", "candidate")]
        k = [sum(bad(r[w]) for r in rows) for w in ("base", "candidate")]
        print(f"    {g:28} {k[0]} of {n[0]}  ->  {k[1]} of {n[1]}")
    for a in [only] if only else sorted(arms, key=lambda a: -effect_mean(arms[a])):
        e, wlt = effect(arms[a])
        print(f"  {phase} {a}: " + "; ".join(f"{g} {m:+.4f} [{lo:+.4f}, {hi:+.4f}]" for g, (m, lo, hi) in e.items()) + "  W/L/T {}/{}/{}".format(*wlt))


def effect_mean(regimes):
    return st.fmean(r["candidate"]["score"] - r["base"]["score"] for v in regimes.values() for r in v)



def receipts(lab):
    """(discovery arms, confirmation arms or None, frozen arm or None)"""
    folder = ROOT / "out" / lab
    _, dev = load(folder / "discovery.json")
    if not (folder / "confirmation.json").exists():
        return dev, None, None
    lock = json.loads((folder / "freeze.json").read_text())
    header, final = load(folder / "confirmation.json")
    if header != lock:
        sys.exit(f"{lab}: confirmation was not run under the saved freeze")
    return dev, final, lock["arms"][0]


def table():
    """The regime table of RETURN.md."""
    print("| Lab, arm | Regime | Discovery failures, base to arm | Discovery effect | Confirmation failures, base to arm | Confirmation effect |")
    print("|---|---|---|---|---|---|")
    for lab, (what, bad, size, lead) in FAIL.items():
        digits = 4 if lab in ("L10", "L11") else 3  # the two labs whose effects are below 0.01
        form = lambda v, bold="": f"{bold}{v[0]:+.{digits}f}{bold} [{v[1]:+.{digits}f}, {v[2]:+.{digits}f}]"
        dev, final, _ = receipts(lab)
        sides = []
        for arms in (dev, final):
            if arms is None:
                sides.append(None)
                continue
            cells, (e, wlt) = {}, effect(arms[lead])
            for g, rows in arms[lead].items():
                k = [sum(bad(r[w]) for r in rows) for w in ("base", "candidate")]
                n = [sum(size(r[w]) for r in rows) for w in ("base", "candidate")]
                of = f"{k[0]} to {k[1]} of {n[0]}" if n[0] == n[1] else f"{k[0]} of {n[0]} to {k[1]} of {n[1]}"
                cells[g] = (of, form(e[g]))
            cells["mean"] = ("W/L/T {}/{}/{}".format(*wlt), form(e["mean"], "**"))
            sides.append(cells)
        for i, g in enumerate([*sorted(dev[lead]), "mean"]):
            head = f"**{lab} {lead}** {what}" if i == 0 else ""
            right = sides[1][g] if sides[1] else ("not run", "") if i == 0 else ("", "")
            print(f"| {head} | {g} | {sides[0][g][0]} | {sides[0][g][1]} | {right[0]} | {right[1]} |")


def main():
    if sys.argv[1:] == ["--table"]:
        return table()
    for lab in sys.argv[1:] or FAIL:
        dev, final, arm = receipts(lab)
        print(f"\n{lab}: discovery {sum(len(v) for a in dev.values() for v in a.values())} pairs")
        show(lab, "discovery", dev)
        if final:
            print(f"  confirmation: {sum(len(v) for a in final.values() for v in a.values())} pairs, header equals the saved freeze")
            show(lab, "confirmation", final, arm)


main()
