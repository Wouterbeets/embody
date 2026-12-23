"""Local CPU job ledger, not a cloud API client. Requires trusted reviewed study code. Python 3.10+, stdlib."""

import argparse
import fcntl
import hashlib
import importlib.util
import json
import math
import os
import statistics
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path[:0] = [str(ROOT), str(ROOT / "public")]
from catalog import LABS


def require(ok, why):
    if not ok:
        raise ValueError(why)


def encode(x):
    return json.dumps(x, sort_keys=True, allow_nan=False, separators=(",", ":")).encode()


def digest(x):
    return hashlib.sha256(encode(x)).hexdigest()


def read(path):
    return json.loads(Path(path).read_text())


def save(path, obj):
    path = Path(path)
    path.parent.mkdir(exist_ok=True, parents=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        f.write(encode(obj) + b"\n")
        f.flush()
        os.fsync(f.fileno())
    os.replace(f.name, path)


def module_path(lab):
    return ROOT / "studies" / (lab + ".py")


def fingerprint(lab):
    paths = [
        Path(__file__),
        ROOT / "catalog.py",
        module_path(lab),
        *sorted((ROOT / "public").glob("*.py")),
        ROOT / "public/skills.json",
    ]
    require(module_path(lab).is_file(), f"{lab}: implement and review studies/{lab}.py first")
    return digest([(p.name, hashlib.sha256(p.read_bytes()).hexdigest()) for p in paths])


def make_header(lab, discovery=None, nonce=None):
    h = {
        "lab": lab,
        "source": fingerprint(lab),
        "phase": "discovery",
        "arms": list(LABS[lab]["arms"]),
        "nonce": "dev-v1",
    }
    if discovery is None:
        require(nonce is None, "nonce only applies to confirmation")
        return h
    require(
        isinstance(nonce, str) and len(nonce) >= 8 and nonce != "dev-v1", "use a fresh coordinator nonce"
    )
    rows = validate(discovery, h, complete=True)
    candidate = ranking(rows)[0]["arm"]
    return dict(h, phase="confirmation", arms=[candidate], nonce=nonce, locked=digest(discovery))


def keys(h):
    for arm in h["arms"]:
        for regime in LABS[h["lab"]]["regimes"]:
            for repeat in range(12):
                # Per-world randomness shared across competitors, independent of arm and scheduling.
                seed = int(digest([h["lab"], h["phase"], h["nonce"], regime, repeat])[:13], 16)
                yield f"{arm}/{regime}/{repeat:02}", arm, regime, seed


def observation(x):
    require(isinstance(x, dict) and set(x) == {"score", "metrics"}, "expected score and metrics")
    val = x["score"]
    require(type(val) in (int, float) and 0 <= val <= 1 and math.isfinite(val), "score outside [0,1]")
    require(
        isinstance(x["metrics"], dict) and x["metrics"] and len(encode(x)) <= 768,
        "missing or oversized metrics",
    )
    require(
        all(
            isinstance(k, str) and type(v) in (int, float, bool) and math.isfinite(v)
            for k, v in x["metrics"].items()
        ),
        "finite numeric metrics only",
    )


def validate(doc, h, complete=False):
    require(
        set(doc) == {"header", "rows", "checksum"} and doc["header"] == h,
        "wrong family, source, phase or frozen discovery",
    )
    rows = doc["rows"]
    require(isinstance(rows, list) and doc["checksum"] == digest([h, rows]), "receipt corruption")
    known = {key: (arm, regime, seed) for key, arm, regime, seed in keys(h)}
    seen = {}
    controls = {}
    schema = None
    for r in rows:
        require(set(r) == {"id", "seed", "base", "candidate"}, "malformed pair")
        key = r["id"]
        require(key in known and key not in seen, "duplicate or foreign key")
        arm, regime, seed = known[key]
        require(r["seed"] == seed, "wrong seed")
        for x in (r["base"], r["candidate"]):
            observation(x)
            schema = schema or set(x["metrics"])
            require(set(x["metrics"]) == schema, "metrics schema drift")
        require(
            controls.setdefault((regime, seed), r["base"]) == r["base"], "control depends on arm or ordering"
        )
        seen[key] = r
    if complete:
        require(set(known) == set(seen), f"incomplete: {len(seen)}/{len(known)} pairs")
    return rows


def packet(h, rows):
    rows = sorted(rows, key=lambda r: r["id"])
    return {"header": h, "rows": rows, "checksum": digest([h, rows])}


def join(h, docs):
    merged = packet(h, [r for d in docs for r in validate(d, h)])
    validate(merged, h, complete=True)
    return merged


def ranking(rows):
    scores = {}
    for r in rows:
        arm, regime, _ = r["id"].split("/")
        scores.setdefault(arm, {}).setdefault(regime, []).append(
            r["candidate"]["score"] - r["base"]["score"]
        )
    result = []
    for arm, groups in scores.items():
        ds = [d for group in groups.values() for d in group]
        result.append(
            {
                "arm": arm,
                "n": len(ds),
                "delta": statistics.mean(ds),
                "by_regime": {k: statistics.mean(v) for k, v in groups.items()},
                "wins": sum(d > 0 for d in ds),
                "losses": sum(d < 0 for d in ds),
                "ties": sum(d == 0 for d in ds),
            }
        )
    return sorted(result, key=lambda r: (-r["delta"], r["arm"]))


def load_study(lab):
    spec = importlib.util.spec_from_file_location(lab, module_path(lab))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.evaluate


def run(h, path, shard, limit):
    i, n = shard
    require(0 <= i < n <= 36 and limit > 0, "invalid shard (0-based, max 36) or limit")
    path = Path(path)
    require(path.suffix == ".json", "output must be a new .json receipt or its own checkpoint")
    path.parent.mkdir(exist_ok=True, parents=True)
    with path.with_suffix(".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        rows = validate(read(path), h) if path.exists() else []
        jobs = [j for index, j in enumerate(keys(h)) if index % n == i]
        done = {r["id"] for r in rows}
        require(done <= {j[0] for j in jobs}, "checkpoint belongs to another shard")
        evaluate = load_study(h["lab"])
        made = 0
        for key, arm, regime, seed in jobs:
            if key in done:
                continue
            if made >= limit:
                break
            pair = {"id": key, "seed": seed}
            order = [("base", "base"), ("candidate", arm)]
            if seed % 2:
                order.reverse()
            for name, method in order:
                x = evaluate(method, regime, seed)
                observation(x)
                pair[name] = json.loads(encode(x))
            rows.append(pair)
            made += 1
            save(path, packet(h, rows))
        require(h["source"] == fingerprint(h["lab"]), "study changed, quarantine receipt")
        validate(packet(h, rows), h)
        print(f"{h['lab']} {h['phase']}: {len(rows)}/{len(jobs)} pairs in shard {i}/{n}; {made} new")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="action", required=True)
    sub.add_parser("plan")
    for action in ["run", "merge", "score"]:
        cmd = sub.add_parser(action)
        cmd.add_argument("lab", choices=LABS)
        cmd.add_argument("file", type=Path)
        cmd.add_argument("--discovery", type=Path)
        cmd.add_argument("--nonce")
        if action == "run":
            cmd.add_argument("--shard", type=int, nargs=2, default=(0, 1), metavar=("INDEX", "COUNT"))
            cmd.add_argument("--limit", type=int, default=288)
        elif action == "merge":
            cmd.add_argument("parts", type=Path, nargs="+")
    args = p.parse_args()
    if args.action == "plan":
        for code, lab in LABS.items():
            print(code, "implemented" if module_path(code).is_file() else "design", lab["question"])
        print(
            "16 families x 8 contrasts x 3 regimes x 12 seeds = 4608 discovery pairs; 576 confirmation pairs."
        )
        return
    h = make_header(args.lab, read(args.discovery) if args.discovery else None, args.nonce)
    if args.action == "run":
        run(h, args.file, args.shard, args.limit)
    elif args.action == "merge":
        require(not args.file.exists(), "merge destination already exists")
        save(args.file, join(h, [read(f) for f in args.parts]))
    else:
        rows = validate(read(args.file), h, complete=True)
        print(json.dumps(ranking(rows), indent=2))


if __name__ == "__main__":
    main()
