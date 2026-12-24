"""Reviewer's analysis. Usage: python3 -I -B interaction_review_analyse.py DELIVERED_INTERACTION_DIR RECEIPTS [PRIMARY_RERUN.json ...]
RECEIPTS is interaction_review_receipts.json. The reruns of the primary result are compared with the delivered receipt if given.
Brackets: 95% percentile bootstrap, 20,000 draws over whole blocks within each condition, conditions weighted equally."""
import json
import random
import sys

SRC, RECEIPTS, RERUNS = sys.argv[1], sys.argv[2], sys.argv[3:]
DRAWS = 20000
CONDS = ["still waist", "swaying waist", "swaying waist, uneven delay"]
mean = lambda x: sum(x) / len(x)


def rows(*paths):
    out = {}
    for p in paths:
        out.update(json.load(open(p))["rows"])
    return out


MINE = {str(e["head"]["knobs"].get("scale", ["as delivered"])[0]): e["rows"] for e in json.load(open(RECEIPTS))}


def table(r):
    """{policy: {condition: [row per block]}}"""
    d = {}
    for key in sorted(r, key=lambda k: int(k.split("|")[1])):
        c, _, p = key.split("|")
        d.setdefault(p, {}).setdefault(c, []).append(r[key])
    return d


def contrast(d, weights, value=lambda x: x["score"], show=True, name=""):
    per = [[sum(w * value(d[p][c][b]) for p, w in weights.items()) for b in range(len(d[next(iter(weights))][c]))] for c in CONDS]
    r = random.Random(11)
    boot = sorted(mean([mean(r.choices(x, k=len(x))) for x in per]) for _ in range(DRAWS))
    m = mean([mean(x) for x in per])
    if show:
        print(f"  {name:44} {m:+.4f} [{boot[500]:+.4f}, {boot[-501]:+.4f}]  by condition " + " ".join(f"{mean(x):+.3f}" for x in per))
    return m, boot


def scores(d, only=None):
    for p in only or d:
        v = [d[p][c] for c in CONDS]
        n = sum(x["reaches"] for x in v[0])
        print(f"  {p:18} score {mean([mean([x['score'] for x in c]) for c in v]):.4f}   failed reaches " + " / ".join(str(n - sum(x["good"] for x in c)) for c in v) + f" of {n} each")


INTER = {"AB": 1, "A": -1, "B": -1, "control": 1}
good = lambda x: x["good"] / x["reaches"]

print("1. Rerun of the primary result")
old, new = rows(f"{SRC}/primary.json"), rows(*RERUNS)
print("  not given" if not new else f"  {len(new)} rows rerun, {sum(new[k] == old.get(k) for k in new)} identical to the delivered receipt, delivered rows not rerun: {len(set(old) - set(new))}")

print("\n2. The interaction mark, delivered worlds")
d = table(dict(old, **rows(f"{SRC}/references.json")))
m, boot = contrast(d, INTER, name="interaction")
for mark in (0.0, 0.01, 0.015, 0.02, 0.03, 0.04):
    print(f"  bootstrap share at or above {mark:+.3f}: {mean([x >= mark for x in boot]):.3f}")
contrast(d, INTER, good, name="interaction, successes without charges")

print("\n3. Is an early look with true capture times the best of the ten?")
scores(d)
for p in d:
    if p != "early perfect":
        contrast(d, {"early perfect": 1, p: -1}, name=f"early perfect - {p}, score")
for p in ("late perfect", "AB", "A"):
    contrast(d, {"early perfect": 1, p: -1}, good, name=f"early perfect - {p}, successes")

print("\n4. Fresh worlds, reviewer's nonce")
f = table(MINE["as delivered"])
scores(f)
contrast(f, INTER, name="interaction")
contrast(f, INTER, good, name="interaction, successes without charges")
for a in ("A", "B", "AB"):
    contrast(f, {a: 1, "control": -1}, name=f"{a} - control")
for look, plain, both in (("late", "A", "AB"), ("early", "control", "B")):
    contrast(f, {both: 1, plain: -1}, name=f"{both} - {plain}: fused time and fused doubt")
    for p in ("doubt only", "time only", "stamp"):
        contrast(f, {f"{look} {p}": 1, plain: -1}, name=f"{look} {p} - {plain}")
for p in ("late sd15", "late sd50"):
    contrast(f, {p: 1, "A": -1}, name=f"{p} - A")
contrast(f, {"AB": 1, "late stamp": -1}, name="AB - late stamp")
contrast(f, {"late stamp": 1, "A": -1, "early stamp": -1, "control": 1}, name="interaction with the simple stamp clock")

print("\n5. Error size (multiples of L02's), 12 blocks per condition")
for size in ("1.0", "1.25", "1.5"):
    e = dict(MINE[size])
    if size == "1.5":
        e.update(rows(f"{SRC}/sens-errors15.json"))
    e = table(e)
    print(f" size {size}")
    scores(e)
    contrast(e, {"A": 1, "control": -1}, name="A - control")
    contrast(e, {"early perfect": 1, "late perfect": -1}, name="early perfect - late perfect")
    contrast(e, {"early perfect": 1, "A": -1}, name="early perfect - A (late look, no clock)")
