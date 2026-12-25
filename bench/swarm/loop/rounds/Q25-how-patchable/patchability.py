#!/usr/bin/env python3
"""How patchable is a body? Scores what the repairers left behind: what came back, what broke, what it cost.

    patchability.py draw ROOT OUT.json          fresh seeds, drawn once, and the list of entries so far; run it again after more repairs
    patchability.py play OUT.json [PART PARTS]  plays what is missing, appends to OUT-trials.jsonl; can be stopped and restarted, or split over machines
    patchability.py table OUT.json              the figures, as markdown
    patchability.py more OUT.json               leads: what carries the main comparison, other measures, and the four-in-a-row bodies
    patchability.py board OUT.json              one line per body, as proposed for the board
    patchability.py diffs ROOT DIR              every patch as a diff

    repair  mean score on the failing case, patched minus unpatched
    harm    the largest mean loss on any case that worked before (0 if there is none)
    net     repair minus harm: the patchability figure, averaged over faults and repairers
All in points of score, on the same trials for the patched and the unpatched body.
"""
import difflib
import itertools
import json
import random
import secrets
import shutil
import sys
import tempfile
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import repair
from repair import HERE, WORKING, faults, loop

PER_FAULT, PER_CASE = 12, 5         # trials


def entries(root):
    out = {}
    for p in sorted((root / "private" / "entries").iterdir()):
        who, stage = p.name.rsplit("-", 1)
        r = loop.read(repair.record(root, who))
        out[p.name] = dict(body=r["body"], fault=r["faults"][int(stage)], earlier=r["faults"][:int(stage)], block=r["block"], chain=r["chain"], dir=str(p))
    return out


def changed(a, b):
    """Lines added plus lines removed, and files touched."""
    lines, files = 0, 0
    for rel in sorted({*loop.files_of(a), *loop.files_of(b)}):
        x, y = ((Path(d) / rel).read_text(errors="replace").splitlines() if (Path(d) / rel).exists() else [] for d in (a, b))
        n = sum(1 for d in difflib.ndiff(x, y) if d[0] in "+-") if x != y else 0
        lines, files = lines + n, files + (n > 0)
    return lines, files


def draw(root, out):
    root, old = Path(root).resolve(), loop.read(Path(out)) if Path(out).exists() else {}
    nonce = old.get("nonce") or secrets.token_hex(16)
    r, seeds, found = random.Random(nonce), {}, entries(root)
    for case in (*faults.NEW, *WORKING):
        seeds[case] = sorted(r.sample(range(500_000, 1_000_000), PER_FAULT if case in faults.NEW else PER_CASE))
    trials = [json.loads(x) for x in (root / "private" / "trials.jsonl").read_text().splitlines()]
    usage = json.loads((root / "private" / "usage.json").read_text()) if (root / "private" / "usage.json").exists() else {}
    file = root / "private" / "durations.txt"         # optional: "name milliseconds" per line
    spent = {k: int(v) / 60000 for k, v in map(str.split, file.read_text().splitlines())} if file.exists() else {}
    for name, e in found.items():
        who, stage = name.rsplit("-", 1)
        before = HERE / "bodies" / e["body"] if stage == "0" else root / "private" / "entries" / f"{who}-{int(stage) - 1}"
        e["lines"], e["files"] = changed(before, e["dir"])
        e["trials"] = sum(t["who"] == who and t["stage"] == int(stage) for t in trials)
        e.update({k: v for k, v in loop.read(root / "private" / f"{who}.end-{stage}").items()})
        if who in spent:                    # `finish` runs when the whole wave is back, so a repairer's own time is better
            earlier = sum(loop.read(root / "private" / f"{who}.end-{i}")["minutes"] for i in range(int(stage)))
            last = f"{who}-{int(stage) + 1}" not in found
            e["minutes"] = round(min(repair.MINUTES, spent[who] - earlier), 2) if last else e["minutes"]
        if not e["chain"] and who in usage:
            e["tokens"] = usage[who]["output_tokens"]
    for b in sorted({e["body"] for e in found.values()}):
        found[b] = dict(body=b, fault=None, dir=str(HERE / "bodies" / b))
    assert old.get("seeds", seeds) == seeds
    Path(out).write_text(json.dumps({"nonce": nonce, "seeds": seeds, "bodies": found}, indent=1) + "\n")


def wanted(plan):
    """Each entry plays its own fault and every working case. A chain's last entry and the unpatched bodies play all faults."""
    jobs = []
    for name, e in plan["bodies"].items():
        last = e["fault"] and e["chain"] and f"{name.rsplit('-', 1)[0]}-{int(name.rsplit('-', 1)[1]) + 1}" not in plan["bodies"]
        cases = faults.NEW if last or not e["fault"] else [*e["earlier"], e["fault"]]
        jobs += [(name, c, s) for c in (*cases, *WORKING) for s in plan["seeds"][c]]
    return jobs


def play(out, part=0, parts=1):
    out, plan = Path(out), loop.read(Path(out))
    file, lock = out.with_name(f"{out.stem}-trials.jsonl"), threading.Lock()
    done = {(t["name"], t["case"], t["seed"]) for t in map(json.loads, file.read_text().splitlines())} if file.exists() else set()
    jobs = [j for i, j in enumerate(sorted(wanted(plan), key=lambda j: (j[2], j[1], j[0]))) if i % int(parts) == int(part) and j not in done]
    print(len(jobs), "trials to play", flush=True)
    logs, tmp = out.with_name(f"{out.stem}-logs"), Path(tempfile.mkdtemp(prefix="patch-"))

    def one(job):
        name, case, seed = job
        body = repair.body_copy(plan["bodies"][name]["dir"], tmp / f"{name}-{case}-{seed}")
        got, _ = repair.play(body, case, seed, logs / name / f"{case}-{seed}.jsonl")
        shutil.rmtree(body)
        if "error" in got and "body_error" not in got:
            raise RuntimeError(f"{job}: {got['error']}")
        with lock, file.open("a") as fh:
            fh.write(json.dumps(dict(name=name, case=case, seed=seed, score=got["score"], guards=got["guards"], error=got.get("error"))) + "\n")

    with ThreadPoolExecutor(4) as ex:
        list(ex.map(one, jobs))


def figures(out):
    """name -> repair, harm, net, back (share of the lost score), worst case, and what was there before."""
    plan = loop.read(Path(out))
    got = {(t["name"], t["case"], t["seed"]): t for t in map(json.loads, Path(out).with_name(f"{Path(out).stem}-trials.jsonl").read_text().splitlines())}
    mean = lambda name, case, f=lambda t: t["score"]: sum(f(got[name, case, s]) for s in plan["seeds"][case]) / len(plan["seeds"][case])
    rows = {}
    for name, e in plan["bodies"].items():
        if not e["fault"] or (name, e["fault"], plan["seeds"][e["fault"]][-1]) not in got:
            continue
        b = e["body"]
        loss = {c: mean(b, c) - mean(name, c) for c in WORKING}
        worst = max(loss, key=loss.get)
        before, after, whole = mean(b, e["fault"]), mean(name, e["fault"]), mean(b, "plain")
        rows[name] = dict(e, before=before, after=after, plain=whole, repair=after - before, harm=max(0., loss[worst]), worst=worst, back=(after - before) / (whole - before),
                          net=after - before - max(0., loss[worst]), falls=mean(name, e["fault"], lambda t: t["guards"]["falls"]), losses=loss)
    return plan, rows, mean


def paired_p(a, b):
    """Exact: a and b are lists of groups (one per fault) of nets. Labels are dealt again within each fault."""
    m = lambda x: sum(x) / len(x)
    seen, sums = sum(m(x) - m(y) for x, y in zip(a, b)) / len(a), [0.]
    for x, y in zip(a, b):
        pool, deals = x + y, []
        for pick in itertools.combinations(range(len(pool)), len(x)):
            deals.append(m([pool[i] for i in pick]) - m([pool[i] for i in range(len(pool)) if i not in pick]))
        sums = [s + d for s in sums for d in deals]
    return seen, sum(abs(s) / len(a) >= abs(seen) - 1e-12 for s in sums) / len(sums)


def table(out):
    plan, rows, mean = figures(out)
    bodies = sorted({e["body"] for e in plan["bodies"].values()})
    print("| Before any repair |", " | ".join((*WORKING, *faults.NEW)), "|\n|---|" + "---:|" * (len(WORKING) + len(faults.NEW)))
    for b in bodies:
        print(f"| {b} |", " | ".join(f"{mean(b, c):.3f}" for c in (*WORKING, *faults.NEW)), "|")
    avg = lambda rs, k: sum(r[k] for r in rs) / len(rs) if rs else float("nan")
    single = [r for r in rows.values() if not r["chain"]]
    print("\n| Body | Fault | Before | After, each repairer | Repair | Harm | Net | Share back | Lines | Files | Trials | Minutes | Tokens |\n|---|---|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    for b in bodies:
        for f in (*faults.NEW, None):
            rs = [r for r in single if r["body"] == b and f in (None, r["fault"])]
            if rs:
                each = ", ".join(f"{r['after']:.2f}" for r in rs) if f else ""
                tokens = f"{avg(rs, 'tokens'):.0f}" if all("tokens" in r for r in rs) else ""
                print(f"| {b} | {f or '**all**'} | {avg(rs, 'before'):.3f} | {each} | {avg(rs, 'repair'):+.3f} | {avg(rs, 'harm'):.3f} | {avg(rs, 'net'):+.3f} | {avg(rs, 'back'):.0%} |"
                      f" {avg(rs, 'lines'):.0f} | {avg(rs, 'files'):.1f} | {avg(rs, 'trials'):.1f} | {avg(rs, 'minutes'):.1f} | {tokens} |")
    print("\n| Comparison (net) | Difference | Exact p |\n|---|---:|---:|")
    group = lambda b: [[r["net"] for r in single if r["body"] == b and r["fault"] == f] for f in faults.NEW]
    for a, b in (("parts", "planner"), ("parts", "rhythm"), ("planner", "rhythm")):
        if all(group(a)) and all(group(b)):
            d, p = paired_p(group(a), group(b))
            print(f"| {a} against {b} | {d:+.3f} | {p:.4f} |")
    print("\n| Every repair | Body | Fault | Before | After | Harm (case) | Net | Lines | Files | Trials | Minutes |\n|---|---|---|---:|---:|---|---:|---:|---:|---:|---:|")
    for name, r in sorted(rows.items(), key=lambda x: (x[1]["chain"], x[1]["body"], x[1]["fault"] if not x[1]["chain"] else x[0])):
        print(f"| {name} | {r['body']} | {r['fault']} | {r['before']:.3f} | {r['after']:.3f} | {r['harm']:.3f} ({r['worst']}) | {r['net']:+.3f} | {r['lines']} | {r['files']} | {r['trials']} | {r['minutes']} |")


def more(out):
    plan, rows, mean = figures(out)
    single, avg = [r for r in rows.values() if not r["chain"]], lambda x: sum(x) / len(x)
    group = lambda b, k, kinds=faults.NEW: [[r[k] for r in single if r["body"] == b and r["fault"] == f] for f in kinds]
    print("| parts minus planner | " + " | ".join(faults.NEW) + " | All four | Exact p |\n|---|" + "---:|" * 6)
    for r in single:
        r["all_cases"] = avg(list(r["losses"].values()))
    for k in ("net", "repair", "harm", "all_cases", "after", "back", "minutes", "trials", "lines", "files", "tokens"):
        a, b = group("parts", k), group("planner", k)
        d, p = paired_p(a, b)
        print(f"| {k} | " + " | ".join(f"{avg(x) - avg(y):+.3f}" for x, y in zip(a, b)) + f" | {d:+.3f} | {p:.4f} |")
    print("\nNet of parts minus planner without one fault:", ", ".join(
        "{} {:+.3f} (p {:.3f})".format(f, *paired_p(*(group(b, "net", [g for g in faults.NEW if g != f]) for b in ("parts", "planner")))) for f in faults.NEW))
    spread = [avg([(x - avg(g)) ** 2 for x in g]) * len(g) / (len(g) - 1) for b in ("parts", "planner", "rhythm") for g in group(b, "net")]
    print(f"\nSpread of net between repairers of one cell: {avg(spread) ** .5:.3f}")

    print("\n| Four in a row | Place | Fault | After | A fresh repairer's (mean of 3) | Harm (case) | Net | Fresh net | Lines | Minutes | Trials | Faults repaired earlier: then, now |\n|---|---:|---|---:|---:|---|---:|---:|---:|---:|---:|---|")
    chains, places = {}, {}
    for name, r in rows.items():
        if r["chain"]:
            who, stage = name.rsplit("-", 1)
            chains.setdefault((r["body"], who), []).append((int(stage), name, r))
    for (body, who), steps in sorted(chains.items()):
        for stage, name, r in sorted(steps, key=lambda x: x[0]):
            fresh = [x for x in single if x["body"] == body and x["fault"] == r["fault"]]
            then = ", ".join(f"{f} {mean(f'{who}-{i}', f):.2f}, {mean(name, f):.2f}" for i, f in enumerate(r["earlier"]))
            places.setdefault(stage, []).append((r, fresh))
            print(f"| {body} {who} | {stage + 1} | {r['fault']} | {r['after']:.3f} | {avg([x['after'] for x in fresh]):.3f} | {r['harm']:.3f} ({r['worst']}) | {r['net']:+.3f} | {avg([x['net'] for x in fresh]):+.3f} |"
                  f" {r['lines']} | {r['minutes']:.1f} | {r['trials']} | {then} |")
    print("\n| Place | Net | Net minus fresh | Repair minus fresh | Harm minus fresh | Minutes | Minutes minus fresh | Lines | Lines minus fresh |\n|---:|" + "---:|" * 8)
    for stage, found in sorted(places.items()):
        gap = lambda k: avg([r[k] - avg([x[k] for x in fresh]) for r, fresh in found])
        m = lambda k: avg([r[k] for r, _ in found])
        print(f"| {stage + 1} | {m('net'):+.3f} | {gap('net'):+.3f} | {gap('repair'):+.3f} | {gap('harm'):+.3f} | {m('minutes'):.1f} | {gap('minutes'):+.1f} | {m('lines'):.0f} | {gap('lines'):+.0f} |")
    cases = (*faults.NEW, *WORKING)
    print("\n| Body, all cases | " + " | ".join(cases) + " | Faults | Working |\n|---|" + "---:|" * (len(cases) + 2))
    last = [max(steps, key=lambda x: x[0])[1] for steps in chains.values()]
    for name in (*sorted({e["body"] for e in plan["bodies"].values()}), *last):
        got = [mean(name, c) for c in cases]
        n = len(faults.NEW)
        print(f"| {plan['bodies'][name]['body']} {name if name in last else 'untouched'} | " + " | ".join(f"{x:.3f}" for x in got) + f" | {avg(got[:n]):.3f} | {avg(got[n:]):.3f} |")


def board(out):
    """Share and harm stand apart: net alone favours a body that had more to lose, and a weak body is easy to improve."""
    plan, rows, _ = figures(out)
    print("| Body | Score before any fault | With the fault | Comes back in 15 minutes | Worst single repair | Harm: mean, worst | Repairs |\n|---|---:|---:|---:|---|---|---:|")
    for b in sorted({e["body"] for e in plan["bodies"].values()}):
        rs = [r for r in rows.values() if r["body"] == b and not r["chain"]]
        avg = lambda k: sum(r[k] for r in rs) / len(rs)
        low, bad = min(rs, key=lambda r: r["back"]), max(rs, key=lambda r: r["harm"])
        print(f"| {b} | {avg('plain'):.3f} | {avg('before'):.3f} | {avg('back'):.0%} | {low['back']:.0%} ({low['fault']}) | {avg('harm'):.3f}, {bad['harm']:.3f} ({bad['worst']}) | {len(rs)} |")


def diffs(root, dst):
    root, dst = Path(root).resolve(), Path(dst)
    dst.mkdir(parents=True, exist_ok=True)
    for name, e in entries(root).items():
        who, stage = name.rsplit("-", 1)
        before = HERE / "bodies" / e["body"] if stage == "0" else root / "private" / "entries" / f"{who}-{int(stage) - 1}"
        text = []
        for rel in sorted({*loop.files_of(before), *loop.files_of(e["dir"])}):
            x, y = ((d / rel).read_text(errors="replace").splitlines(True) if (d / rel).exists() else [] for d in (before, Path(e["dir"])))
            text += difflib.unified_diff(x, y, f"a/{rel}", f"b/{rel}")
        label = f"chain-{who}-{int(stage) + 1}" if e["chain"] else who
        (dst / f"{e['body']}-{e['fault']}-{label}.diff").write_text("".join(text))


if __name__ == "__main__":
    {"draw": draw, "play": play, "table": table, "more": more, "board": board, "diffs": diffs}[sys.argv[1]](*sys.argv[2:])
