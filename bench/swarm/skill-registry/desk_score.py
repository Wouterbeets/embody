"""Score round 3:  python desk_score.py picks|outings|label [--show]     (after the minds are done; `picks` first)"""
import json
import statistics
import sys
import tempfile

import numpy as np

from pin import HERE

READ = lambda f: json.loads((HERE / f).read_text())
LINES = lambda f: [json.loads(x) for x in (HERE / f).read_text().splitlines()]
PLAYED = {"penalty-kick": "ball", "sprint": "track"}


def answers():
    """One row per mind and request: the first answer, the last one, and the time of each choice."""
    ask, key, out = {r["id"]: r for r in READ("requests3.json")}, READ("answers3.json"), {}
    for r in LINES("results/desk.jsonl"):
        x = out.setdefault((r["id"], r["mind"]), dict(mind=r["mind"], nth=r["nth"], **ask[r["id"]], **key[r["id"]], asked=False, s=[]))
        a = r["answer"] or {"do": "nothing"}
        x["asked"] |= a["do"] == "ask" and r["turn"] == 1
        x["last"], x["skill"], x["check"] = a, a.get("skill"), a.get("check")
        x["s"].append(r["s"])
    for x in out.values():
        done = x["last"]["do"] in ("fetch", "decline")
        x["ok"] = done and (x["skill"] or "none") == x["right"] and (x["asked"] or x["kind"] != "unclear")
        x["unfit"] = bool(x["skill"]) and x["skill"] != x["right"]
    return list(out.values())


def encoder(rows):
    from look import Look
    from picker import cards, shortlist
    index, rule = cards(), READ("rule2.json")
    k = Look(index)
    return {r["id"]: (shortlist(k.rank(r["text"], r["place"] if r["place"] in PLAYED.values() else None, rule[0]), index, rule[1:])[0] or [None])[0] for r in rows}


def picks():
    x, share = answers(), lambda g: f"{sum(g)} of {len(g)}"
    enc = encoder(READ("requests3.json"))
    (HERE / "results/desk-encoder.json").write_text(json.dumps(enc, indent=0) + "\n")
    e = {i: (s or "none") == READ("answers3.json")[i]["right"] or (s is None and READ("answers3.json")[i]["kind"] == "unclear") for i, s in enc.items()}
    print("mind: right in the end", share([r["ok"] for r in x]), "| unfit fetched", share([r["unfit"] for r in x]))
    print("encoder with sight: right", share(list(e.values())), "| unfit", share([bool(s) and s != READ("answers3.json")[i]["right"] for i, s in enc.items()]))
    for kind in dict.fromkeys(r["kind"] for r in x):
        g = [r for r in x if r["kind"] == kind]
        ids = {r["id"] for r in g}
        print(f"  {kind:12s} mind {share([r['ok'] for r in g])}, asked {share([r['asked'] for r in g])} | encoder {share([e[i] for i in ids])}")
    twice = {}
    for r in x:
        twice.setdefault(r["id"], []).append((r["asked"], r["skill"]))
    print("both minds gave the same first and last answer:", share([len(set(v)) == 1 for v in twice.values()]))
    t = [s for r in x for i, s in enumerate(r["s"]) if not (r["nth"] == 1 and i == 0)]
    first = [r["s"][0] for r in x if r["nth"] == 1]
    print(f"time per choice, {len(t)}: median {statistics.median(t):.1f} s, 90% within {np.percentile(t, 90):.1f} s, longest {max(t):.1f} s; first of each mind {statistics.median(first):.1f} s, longest {max(first):.1f}")
    for r in x:
        if not r["ok"] or r["asked"] or "--show" in sys.argv:
            print("   ", "ok " if r["ok"] else "NOT", r["kind"], "|", r["text"], "|", "asked, then" if r["asked"] else "", r["last"])
    print("checks:", {s: {c: n for c, n in count([json.dumps(r["check"]) for r in x if r["skill"] == s]).items()} for s in ("penalty-kick", "sprint", "get-up")})


def count(v):
    return {a: v.count(a) for a in dict.fromkeys(v)}


def outings():
    from outing import many
    enc, jobs, seed = READ("results/desk-encoder.json"), [], 20000
    spent = statistics.median(s for r in answers() for i, s in enumerate(r["s"]) if not (r["nth"] == 1 and i == 0))
    for r in sorted(answers(), key=lambda r: (r["id"], r["mind"])):
        if r["right"] in PLAYED and r["place"] != "none":
            for _ in range(2):
                s = r["s"] if r["nth"] > 1 else [spent, *r["s"][1:]]         # a mind's first choice includes reading its instructions
                base = dict(request=r["text"], place=r["place"], truth=r["truth"])
                jobs += [(seed, dict(base, tag="mind", mind=dict(skill=r["skill"], check=r["check"], s=round(sum(s), 2)))),
                         (seed, dict(base, tag="encoder", mind=dict(skill=enc[r["id"]], check=None, s=0.01)))]
                seed += 1
    rows = many(jobs, HERE / "results/desk-outings.jsonl")
    for tag in ("mind", "encoder"):
        x = [r for r in rows if r["tag"] == tag]
        went = [r for r in x if r["tries"]]
        tries = [t for r in x for t in r["log"] if t["what"] == "try"]
        got = [t for t in tries if t["got"]]
        print(f"{tag}: got what they asked for {sum(r['asked'] for r in x)} of {len(x)} | tried something {len(went)} | skill there on arrival {sum(r['waited_s'] == 0 for r in went)} of {len(went)}, "
              f"longest wait {max(r['waited_s'] for r in went):.1f} s | did what was asked but not accepted {sum(not t['kept'] for t in got)} of {len(got)} tries"
              f" | accepted without what was asked {sum(r['ok'] and not r['asked'] for r in x)} | set aside {sum(len(r['aside']) for r in x)} | falls {sum(r['falls'] for r in x)}")
        for r in x:
            if not r["asked"]:
                print("     no:", r["request"], r["played"], "accepted" if r["ok"] else "", r["key"][-90:] if tag == "mind" else "")


def label():
    """The sprint filed as a kick goes first. The checks are those the minds wrote for requests to kick."""
    import broken
    from outing import many
    checks = [r["check"] for r in sorted(answers(), key=lambda r: (r["id"], r["mind"])) if r["ok"] and r["right"] == "penalty-kick"]
    np.random.default_rng(30).shuffle(checks)
    job = broken.make(tempfile.mkdtemp())["wrong label: runs, does not kick"]
    rows = many([(21000 + i, dict(job, mind=dict(skill="penalty-kick", check=checks[i], s=2.5))) for i in range(30)], HERE / "results/desk-label.jsonl")
    bad = [r for r in rows if not any(p != "penalty-kick" and t["got"] for p, t in zip(r["played"], [t for t in r["log"] if t["what"] == "try"]))]
    caught = [r for r in bad if any(n != "penalty-kick" for n in r["aside"] + r["removed"])]
    print(f"noticed {len(caught)} of {len(bad)} | goals afterwards {sum(r['asked'] for r in rows)} of {len(rows)} | falls {sum(r['falls'] for r in rows)}")
    for r in rows:
        if r not in caught:
            print("    ", r["seed"], r["played"], r["asked"], r["ok"], r["key"][-80:])


if __name__ == "__main__":
    {"picks": picks, "outings": outings, "label": label}[sys.argv[1]]()
