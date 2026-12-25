#!/usr/bin/env python3
"""The self-improvement loop: what was tried, what it taught, and what may replace the champion.

    loop.py init TRACK SPEC.json CHAMPION_DIR      start a track
    loop.py seeds TRACK [N]                        practice trials (never used for judging)
    loop.py run TRACK BODY [--dev N]            score one body on practice trials, keeping every event log
    loop.py regress TRACK BODY [--parent DIR]   what did this patch break? every family and every earlier fault, a few trials each
    loop.py compare A.json B.json                  paired practice comparison; decides nothing
    loop.py freeze TRACK BODY --note "..."         spend one exam: seal the body, then draw fresh trials
    loop.py judge EXAM                             run what is missing, apply the rule, replay a winner, promote or reject
    loop.py lesson FILE.md | digest TRACK          file a lesson card | print a track's cards for a new mind
    loop.py distill LOG...                         squeeze raw event logs into facts to write cards from
    loop.py board                                  rebuild BOARD.md from the records

Records are one file each and are never rewritten, so many machines can add to one shared folder.
State lives in $LOOP_HOME (default: ./state). Standard library only.
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import inspect
import json
import math
import os
import platform
import random
import re
import secrets
import shutil
import signal
import statistics
import subprocess
import sys
import tempfile
import time
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from importlib import metadata
from pathlib import Path

HERE = Path(__file__).resolve().parent
HOME = Path(os.environ.get("LOOP_HOME", HERE / "state")).resolve()
REIGN_ALPHA = 0.10          # chance that luck alone dethrones a champion, over its whole reign
REPLAY = 150                # fresh trials a winner must hold its gain on, unless its track asks for more: 60 can't show a disaster in 2% of them
TRIES = 3                   # a trial that fails on the machine is played again, alone; after this many failures it is the body's own fault, if the other body gets through
DEV_LIMIT = 1_000_000       # practice seeds sit below this, exam seeds at or above it
FLIPS = 20_000
NAME = re.compile(r"[a-z0-9][a-z0-9._-]{0,63}\Z")


# ---------------------------------------------------------------- the rule ---

def exam_alpha(k):
    """Error budget of a reign's k-th exam. Summed over k = 1, 2, 3, ... it is exactly REIGN_ALPHA."""
    return REIGN_ALPHA / (k * (k + 1))


def sign_flip_p(diffs, seed=0, flips=FLIPS):
    """One-sided p-value that the mean paired gain is above zero, by flipping signs of whole pairs."""
    if not any(diffs):
        return 1.0
    target, rng, hits = sum(diffs) - 1e-12, random.Random(seed), 0
    for _ in range(flips):
        bits = rng.getrandbits(len(diffs))
        hits += sum(d if bits >> i & 1 else -d for i, d in enumerate(diffs)) >= target
    return (hits + 1) / (flips + 1)


def decide(spec, champion, candidate, k, seed=0):
    """Apply a track's rule to two complete score lists. Returns the verdict and every reason against.

    k is the exam's number within the reign. For a winner's replay it is None: luck was ruled out by the exam, and the
    replay asks if the gain, the families and the guards still hold on many more trials.
    """
    a, b = ({(t["family"], t["seed"]): t for t in x} for x in (champion, candidate))
    if set(a) != set(b) or len(a) != len(champion) or len(b) != len(candidate):
        raise ValueError("both bodies must have been scored exactly once on the same trials")
    keys = sorted(a)
    fams = {f: [b[x]["score"] - a[x]["score"] for x in keys if x[0] == f] for f in spec["families"]}
    if any(not v for v in fams.values()) or sum(map(len, fams.values())) != len(keys):
        raise ValueError("every family of the track must be tried, and no other")
    if len({len(v) for v in fams.values()}) != 1:
        raise ValueError("families must have equal numbers of trials")
    diffs = [d for v in fams.values() for d in v]
    gain, alpha, p = statistics.fmean(diffs), None, None
    if k is not None:
        alpha = exam_alpha(k)
        p = sign_flip_p(diffs, seed, max(FLIPS, math.ceil(20 / alpha)))
    by_family = {f: statistics.fmean(v) for f, v in fams.items()}
    guards = {}
    for name, limit in spec.get("guards", {}).items():
        guards[name] = {"harm": statistics.fmean(b[x]["guards"][name] - a[x]["guards"][name] for x in keys), "limit": limit}
    ceilings = {n: {"mean": statistics.fmean(b[x]["guards"][n] for x in keys), "limit": c} for n, c in spec.get("ceilings", {}).items()}
    against = []
    if gain < spec["min_gain"]:
        against.append(f"gain {gain:+.4f} is below the track's minimum {spec['min_gain']}")
    if k is not None and p > alpha:
        against.append(f"p = {p:.4f} does not beat {alpha:.4f}, the bar for exam {k} of this reign")
    against += [f"{f} got worse by {-g:.4f} (limit {spec['family_loss']})" for f, g in by_family.items() if -g > spec["family_loss"]]
    against += [f"guard {n} rose by {g['harm']:.4f} (limit {g['limit']})" for n, g in guards.items() if g["harm"] > g["limit"]]
    against += [f"{n} is {c['mean']:.4f} (never above {c['limit']})" for n, c in ceilings.items() if c["mean"] > c["limit"]]
    return {"promote": not against, "against": against, "gain": gain, "p": p, "alpha": alpha, "exam_of_reign": k,
            "trials": len(diffs), "champion": statistics.fmean(t["score"] for t in champion),
            "candidate": statistics.fmean(t["score"] for t in candidate), "by_family": by_family, "guards": guards, "ceilings": ceilings}


def draw(nonce, families, n):
    """Fresh trials nobody could have practised on."""
    return [(f, DEV_LIMIT + int.from_bytes(hashlib.sha256(f"{nonce}:{f}:{i}".encode()).digest()[:4], "big"))
            for f in families for i in range(n)]


def since_first(spec, first, latest):
    """What promotion after promotion gave away. Each may cost a family a little, so against the first champion the same limits hold again.

    Both play the same trials. Adding up what the replays measured would not do: a promotion keeps the luck that let it through.
    """
    a, b = ({(t["family"], t["seed"]): t for t in x} for x in (first, latest))
    if set(a) != set(b):
        raise ValueError("the first champion must play the candidate's own trials")
    against = []
    for f in spec["families"]:
        loss = statistics.fmean(a[x]["score"] - b[x]["score"] for x in sorted(a) if x[0] == f)
        if loss > spec["family_loss"]:
            against.append(f"{f} is {loss:.4f} worse than the track's first champion (limit {spec['family_loss']})")
    for n, limit in spec.get("guards", {}).items():
        harm = statistics.fmean(b[x]["guards"][n] - a[x]["guards"][n] for x in sorted(a))
        if harm > limit:
            against.append(f"guard {n} is {harm:.4f} higher than the track's first champion's (limit {limit})")
    return against


RULE = "".join(map(inspect.getsource, (exam_alpha, sign_flip_p, decide, draw, since_first)))      # as it runs here, for the fingerprint


# ------------------------------------------------------------- the records ---

def slug(x):
    if not NAME.match(x):
        raise SystemExit(f"bad name {x!r}: use lower-case letters, digits, dots, dashes")
    return x


def read(p):
    return json.loads(Path(p).read_text())


def create(path, obj):
    """Write a record that must not exist yet. It appears whole or not at all, even if this process is killed."""
    path, text = Path(path), obj if isinstance(obj, str) else json.dumps(obj, indent=1) + "\n"
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{secrets.token_hex(4)}")
    try:
        tmp.write_text(text)
        try:
            os.link(tmp, path)              # atomic, and refuses to replace
        except FileExistsError:
            raise
        except OSError:                     # network folders have no hard links: a small gap remains here
            if path.exists():
                raise FileExistsError(path) from None
            tmp.replace(path)
    finally:
        tmp.unlink(missing_ok=True)
    return path


def create_or_agree(path, obj, *keys):
    """Write a record, or accept one that another judge, or this one before it was killed, already wrote."""
    try:
        create(path, obj)
    except FileExistsError:
        there = read(path)
        if any(there[k] != obj[k] for k in keys):
            raise SystemExit(f"{path} already says something else") from None


def settle(path):
    """Give a network folder time to show what other machines wrote."""
    try:
        mounts = [line.split()[1:3] for line in Path("/proc/mounts").read_text().splitlines()]
    except OSError:
        return
    under = [(len(at), kind) for at, kind in mounts if Path(path).resolve().is_relative_to(at)]
    if under and max(under)[1].startswith(("fuse", "nfs", "cifs", "9p")):
        time.sleep(15)


def files_of(root):
    root = Path(root)
    skip = {"__pycache__", ".git"}
    out = []
    for p in sorted(root.rglob("*")):
        rel = p.relative_to(root)
        if skip & set(rel.parts) or p.suffix in (".pyc", ".so"):     # built on the machine that runs it
            continue
        if p.is_symlink():
            raise SystemExit(f"{rel}: symlinks are not allowed in a body")
        if p.is_file():
            out.append(rel)
    return out


def digest_of(root):
    h = hashlib.sha256()
    for rel in files_of(root):
        h.update(f"{rel.as_posix()}\0".encode() + hashlib.sha256((Path(root) / rel).read_bytes()).digest())
    return h.hexdigest()


def copy_body(src, dst):
    """Copy exactly the files the hash covers."""
    for rel in files_of(src):
        (dst / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(Path(src) / rel, dst / rel)


def seal(track, body):
    """Copy a body into the store under its own hash and return the hash."""
    sha = digest_of(body)
    if not files_of(body):
        raise SystemExit(f"{body} is empty")
    dst = HOME / track / "bodies" / sha[:16]
    if not dst.exists():
        tmp = dst.with_name(f".{sha[:16]}-{secrets.token_hex(4)}")
        copy_body(body, tmp)
        try:
            tmp.rename(dst)
        except OSError:                 # another machine sealed the same body first
            shutil.rmtree(tmp)
    if digest_of(dst) != sha:
        raise SystemExit(f"sealed copy {dst} does not match its hash")
    return sha


def spec_of(track):
    return read(HOME / slug(track) / "track.json")


def world_of(spec):
    """Fingerprint of everything that turns a body into a score: the rule, the kit, the simulator's version."""
    kit, files = HERE / "kit", set((HERE / "kit").glob("*.py"))
    for part in spec["run"]:
        if part.startswith("{kit}/"):
            files |= set((kit / part[6:]).parent.glob("*.py"))
    for pattern in spec.get("world", []):       # files outside the kit, relative to it
        files |= set((kit / pattern).parent.glob(Path(pattern).name))
    h = hashlib.sha256(json.dumps([spec, REIGN_ALPHA, REPLAY, FLIPS, DEV_LIMIT, RULE], sort_keys=True).encode())
    for p in sorted(files, key=lambda p: (p.parent.name, p.name)):
        h.update(f"{p.parent.name}/{p.name}\0".encode() + hashlib.sha256(p.read_bytes()).digest())
    for name in ("mujoco", "mujoco-menagerie", "numpy"):
        try:
            h.update(f"{name} {metadata.version(name)}\0".encode())
        except metadata.PackageNotFoundError:
            pass
    return h.hexdigest()


def reigns(track):
    return [read(p) for p in sorted((HOME / track / "champions").glob("*.json"))]


def exams(track):
    return [read(p) for p in sorted((HOME / track / "exams").glob("*/exam.json"))]


# ------------------------------------------------------------- the running ---

LIVE = set()                # what this judge is playing right now


def play(cmd, seconds, waiting):
    """subprocess.run with a limit that takes everything the trial started along, and that doesn't count time spent waiting for a
    place on the machine: a kit says so by keeping the file $LOOP_WAITING there."""
    env = dict(os.environ, OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1", PYTHONDONTWRITEBYTECODE="1", LOOP_WAITING=str(waiting))
    with subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=env, start_new_session=True) as p:
        LIVE.add(p)
        try:
            left, step = seconds, min(1, seconds)
            while True:
                try:
                    out, err = p.communicate(timeout=step)
                    return subprocess.CompletedProcess(cmd, p.returncode, out, err)
                except subprocess.TimeoutExpired:
                    left -= 0 if waiting.exists() else step
                    if left <= 0:
                        raise
        finally:
            end(p)
            LIVE.discard(p)


def end(p):
    try:
        os.killpg(p.pid, signal.SIGKILL)
    except (ProcessLookupError, PermissionError):
        pass


def trial(spec, body, family, seed, log):
    """One episode through the track's own command. A body that crashes or hangs scores zero, not 'missing'."""
    log.parent.mkdir(parents=True, exist_ok=True)
    raw = Path(tempfile.mkdtemp(prefix="log-")) / log.name      # written locally; two judges can't trip over each other
    fill = {"kit": str(HERE / "kit"), "python": sys.executable, "body": str(body), "family": family, "seed": seed, "log": str(raw)}
    cmd = [part.format(**fill) for part in spec["run"]]
    start = time.monotonic()
    try:
        r = play(cmd, spec.get("timeout_s", 300), raw.parent / "waiting")
        got = json.loads(r.stdout.strip().splitlines()[-1])
        if "body_error" in got:             # the world is fine and says the body is not
            out = {"score": 0.0, "guards": dict(spec.get("worst", {})), "error": got["body_error"], "body_error": True}
        else:
            out = {"score": float(got["score"]), "guards": {g: float(got["guards"][g]) for g in spec.get("guards", {})}}
            if not (r.returncode == 0 and 0 <= out["score"] <= 1 and all(map(math.isfinite, out["guards"].values()))):
                raise ValueError(f"exit {r.returncode}, {out}")
            if "cage" in got:
                out["cage"] = got["cage"]
            if "scene" in got:                  # which world a seed ended up in, where a kit may have to take a spare one
                out["scene"] = [got.get("kitchen"), got["scene"]]
            if "judge" in got:                  # a remark for the judge's record; the trial's log doesn't have it
                out["judge"] = got["judge"]
    except subprocess.TimeoutExpired:
        out = {"score": 0.0, "guards": dict(spec.get("worst", {})), "error": "timeout"}
    except (ValueError, KeyError, IndexError, TypeError) as err:
        out = {"score": 0.0, "guards": dict(spec.get("worst", {})), "error": f"{err}: {r.stderr[-300:]}"}
    if raw.exists() and raw.stat().st_size:     # raw logs are kept for distilling, but not at full size
        log = Path(f"{log}.gz")
        tmp = log.with_name(f".{log.name}.{secrets.token_hex(4)}")
        tmp.write_bytes(gzip.compress(raw.read_bytes()))
        tmp.replace(log)
    shutil.rmtree(raw.parent, ignore_errors=True)
    return dict(out, family=family, seed=seed, wall_s=round(time.monotonic() - start, 2), log=log.name)


def run_all(spec, body, trials, logs, workers, keep=None, check=lambda local: None, witness=None):
    """Score a body on every trial, in an order that tells the body nothing.

    With `keep`, finished trials are final: a second run picks up where the first stopped. `check` gets the copy that is
    run, before and after every trial, and raises when something was edited meanwhile. `witness` tells whether another body
    gets through a trial here. If it does, a trial that fails time after time is this body's own fault.
    """
    local = Path(tempfile.mkdtemp(prefix="body-")) / "body"     # build and import on local disk
    copy_body(body, local)

    def one(t, last=False):
        rec = keep and keep / f"{t[0]}-{t[1]}.json"
        if rec and rec.exists():
            return read(rec)
        check(local)
        got = trial(spec, local, *t, logs / f"{t[0]}-{t[1]}.jsonl")
        check(local)
        if slow(got) and not last:              # maybe the machine was: it gets a second chance, alone
            return got
        if rec and not failed(got):             # a machine's failure is not a result
            try:
                create(rec, got)
            except FileExistsError:
                return read(rec)
        return got

    try:
        order = random.SystemRandom().sample(trials, len(trials))
        with ThreadPoolExecutor(workers) as ex:
            try:
                got = dict(zip(order, ex.map(one, order)))
            except BaseException:
                ex.shutdown(wait=False, cancel_futures=True)        # stopped or edited: don't play the rest first
                for p in list(LIVE):
                    end(p)
                raise
        bad, lost = [t for t in trials if failed(got[t])], 0
        if bad and witness and witness(bad[0]):
            for t in bad:
                for _ in range(TRIES - 1):
                    if failed(got[t]) and lost < 5:         # after five hopeless ones in a row the rest is not worth the hours
                        got[t] = one(t)
                lost = lost + 1 if failed(got[t]) else 0
                if failed(got[t]):
                    got[t] = dict(got[t], error=f"again and again: {got[t]['error']}", body_error=True)
                    create_or_agree(keep / f"{t[0]}-{t[1]}.json", got[t])
        return [one(t, last=True) if slow(got[t]) else got[t] for t in trials]
    finally:
        shutil.rmtree(local.parent, ignore_errors=True)


def failed(result):
    """The machine's failure, not the body's."""
    return "error" in result and "body_error" not in result


def slow(result):
    return "body_error" in result and result["error"].startswith("too slow")


def dev_trials(spec, n):
    return [(f, 1000 * i + s) for i, f in enumerate(spec["families"], 1) for s in range(n)]


def summary(trials):
    fams = sorted({t["family"] for t in trials})
    out = {"mean": statistics.fmean(t["score"] for t in trials),
           "by_family": {f: statistics.fmean(t["score"] for t in trials if t["family"] == f) for f in fams}}
    out["guards"] = {g: statistics.fmean(t["guards"].get(g, 0) for t in trials) for g in trials[0]["guards"]}
    out["errors"] = sum("error" in t for t in trials)
    return out


# ---------------------------------------------------- what did I break? ---

CASES = "cases.json"        # travels inside a body: the faults it was repaired for, {"name": {"family": ..., "run": [...]}}
STAGES = (3, 6, 12, 24)     # trials after which a case is looked at. Error rates, simulated on 336 real cells: rounds/Q35-check-every-patch
LOSS = 0.1                  # a mean loss of this much must not pass
ONE_MORE = 0.5              # held only if one more trial that loses this much would still leave the mean below LOSS


def check(losses):
    """What the paired losses of one case (parent minus patched) say so far: held, broken, or not sure."""
    n, mean = len(losses), statistics.fmean(losses)
    err = statistics.stdev(losses) / math.sqrt(n) if n > 1 else math.inf
    if mean >= LOSS / 2 and mean >= 1.5 * err:
        return "broken"
    return "held" if (sum(losses) + ONE_MORE) / (n + 1) + err < LOSS else "not sure"


def cases_of(spec, *bodies):
    """Every family of the track, then every fault that one of the bodies was repaired for. A patch can't drop its parent's."""
    out = {f: {"family": f, "run": spec["run"]} for f in spec["families"]}
    for body in bodies:
        file = Path(body) / CASES
        for name, case in (read(file) if file.exists() else {}).items():
            case = {"family": case.get("family", name), "run": case.get("run", spec["run"])}
            if out.setdefault(slug(name), case) != case:
                raise SystemExit(f"case {name!r} in {file} is not the one the track or the parent has under that name")
    return out


def regress_seeds(parent_sha, name):
    """The same practice trials for every patch of one parent, so that the parent plays them once."""
    r = random.Random(f"regress:{parent_sha}:{name}")
    return r.sample(range(DEV_LIMIT // 2, DEV_LIMIT), STAGES[-1])


def regress(spec, parent, body, cases, store, workers, say=print):
    """Play parent and patch on the same trials, more of them only where the answer isn't clear. Returns name -> verdict and numbers.

    `store` keeps the trials of both bodies. A case that an earlier patch of this parent broke starts with all the trials that were
    played on it so far plus one stage, because its author has seen those.
    """
    tmp = Path(tempfile.mkdtemp(prefix="regress-"))
    shas, dirs = {"parent": digest_of(parent), "patch": digest_of(body)}, {}
    for who, src in (("parent", parent), ("patch", body)):
        copy_body(src, dirs.setdefault(who, tmp / who))
    keep, seeds, need, out, running, done = {}, {}, {}, {}, {}, {}
    for name, case in cases.items():
        spec_here = dict(spec, run=case["run"])
        for who in shas:
            keep[who, name] = store / f"{shas[who][:16]}-{world_of(spec_here)[:8]}-{machine()[:8]}" / name
        seeds[name] = regress_seeds(shas["parent"], name)
        seen = keep["parent", name] / "broke.json"
        before = read(seen)["trials"] if seen.exists() and read(seen)["patch"] != shas["patch"] else 0
        need[name] = next((n for n in STAGES if n > before), STAGES[-1])

    def one(who, name, seed):
        rec, case = keep[who, name] / f"{seed}.json", cases[name]
        if rec.exists():
            done[who, name, seed] = read(rec)
            return
        for _ in range(2):                      # once more if it was the machine's fault
            got = trial(dict(spec, run=case["run"]), dirs[who], case["family"], seed, rec.with_suffix(".jsonl"))
            if not failed(got):
                create_or_agree(rec, got)
                break
        done[who, name, seed] = got             # if the parent gets through, a second failure counts against the patch

    try:
        with ThreadPoolExecutor(workers) as ex:
            def order(name, first, last):
                for seed in seeds[name][first:last]:
                    for who in ("patch", "parent"):
                        running[ex.submit(one, who, name, seed)] = name
            for i in range(max(need.values())):         # one trial of every case before the second of any
                for name in cases:
                    if i < need[name]:
                        order(name, i, i + 1)
            try:
                while running:
                    for f in wait(running, return_when=FIRST_COMPLETED)[0]:
                        name = running.pop(f)
                        f.result()
                        if name in running.values():
                            continue
                        n = need[name]
                        a, b = ([done[who, name, s] for s in seeds[name][:n]] for who in ("parent", "patch"))
                        if any(failed(t) for t in a):
                            raise SystemExit(f"the parent itself fails {name} on this machine: {next(t['error'] for t in a if failed(t))}")
                        losses = [x["score"] - y["score"] for x, y in zip(a, b)]
                        verdict = check(losses)
                        if verdict == "not sure" and n < STAGES[-1]:
                            need[name] = next(m for m in STAGES if m > n)
                            order(name, n, need[name])
                            continue
                        worst = max(range(n), key=losses.__getitem__)
                        out[name] = {"verdict": verdict, "trials": n, "parent": statistics.fmean(t["score"] for t in a), "patch": statistics.fmean(t["score"] for t in b),
                                     "loss": statistics.fmean(losses), "same": sum(x["score"] == y["score"] and x["guards"] == y["guards"] for x, y in zip(a, b)),
                                     "worst": [seeds[name][worst], losses[worst]], "errors": sorted({t["error"][-200:] for t in b if "error" in t}),
                                     "guards": {g: statistics.fmean(y["guards"][g] - x["guards"][g] for x, y in zip(a, b)) for g in spec.get("guards", {})},
                                     "high": {g: statistics.fmean(y["guards"][g] for y in b) for g in spec.get("ceilings", {})}}
                        if verdict == "broken":
                            file = keep["parent", name] / "broke.json"
                            file.unlink(missing_ok=True)
                            create(file, {"patch": shas["patch"], "trials": n})
                        say(line_of(name, out[name]))
            except BaseException:
                ex.shutdown(wait=False, cancel_futures=True)
                for p in list(LIVE):
                    end(p)
                raise
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return {name: out[name] for name in cases}


def line_of(name, r):
    text = f"{r['verdict']:8} {name}: {r['parent']:.3f} -> {r['patch']:.3f}, {r['trials']} trials"
    if r["same"] == r["trials"]:
        return text + ", all identical"
    text += f", {r['same']} identical"
    if r["worst"][1] > 0.02:
        text += f"; worst on seed {r['worst'][0]}, {r['worst'][1]:.2f} lost"
    return text + "".join(f"; ERROR {e}" for e in r["errors"][:1])


def beyond(spec, got):
    """Guards and ceilings, over all trials of all cases."""
    n, out = sum(r["trials"] for r in got.values()), []
    mean = lambda part, g: sum(r[part][g] * r["trials"] for r in got.values()) / n
    out += [f"{g} rose by {mean('guards', g):.3f} (limit {limit})" for g, limit in spec.get("guards", {}).items() if mean("guards", g) > limit]
    return out + [f"{g} is {mean('high', g):.3f} (never above {limit})" for g, limit in spec.get("ceilings", {}).items() if mean("high", g) > limit]


def cmd_regress(a):
    spec, start = spec_of(a.track), time.monotonic()
    parent = Path(a.parent) if a.parent else HOME / a.track / "bodies" / reigns(a.track)[-1]["sha"][:16]
    if not files_of(parent):
        raise SystemExit(f"no body in {parent}")
    if digest_of(parent) == digest_of(a.body):
        raise SystemExit("the body is the same as its parent")
    cases = cases_of(spec, parent, a.body)
    if a.only:
        if set(a.only) - set(cases):
            raise SystemExit(f"no such case: {', '.join(sorted(set(a.only) - set(cases)))}. There are {', '.join(cases)}")
        cases = {c: cases[c] for c in a.only}
    got = regress(spec, parent, a.body, cases, HOME / a.track / "regress", a.workers, say=lambda x: print(x, flush=True))
    count = {v: [n for n, r in got.items() if r["verdict"] == v] for v in ("broken", "not sure", "held")}
    print("; ".join(f"{v}: {', '.join(names) if v != 'held' else len(names)}" for v, names in count.items() if names) + f". {(time.monotonic() - start) / 60:.1f} min")
    over = beyond(spec, got)
    for x in over:
        print("over a limit:", x)
    if count["broken"] or over:
        raise SystemExit(1)


# ------------------------------------------------------------ the commands ---

def cmd_init(a):
    spec = read(a.spec)
    for key in ("about", "families", "run", "min_gain", "family_loss", "trials_per_family"):
        if key not in spec:
            raise SystemExit(f"track spec needs {key!r}")
    track = slug(a.track)
    create(HOME / track / "track.json", spec)
    sha = seal(track, a.body)
    create(HOME / track / "champions" / "000.json", {"reign": 0, "sha": sha, "note": a.note, "exam": None, "at": stamp()})
    print(f"{track}: champion 0 is {sha[:16]}")


def stamp():
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def cmd_seeds(a):
    for f, s in dev_trials(spec_of(a.track), a.n):
        print(f, s)


def cmd_run(a):
    spec = spec_of(a.track)
    trials = dev_trials(spec, a.dev)
    sha = digest_of(a.body)
    out = Path(a.out or HOME / a.track / "practice" / f"{time.strftime('%m%d-%H%M%S', time.gmtime())}-{sha[:8]}")
    got = run_all(spec, a.body, trials, out / "logs", a.workers)
    rec = {"track": a.track, "sha": sha, "note": a.note, "at": stamp(), "world": world_of(spec), "summary": summary(got), "trials": got}
    create(out / "practice.json", rec)
    print(json.dumps(rec["summary"], indent=1))
    print(out / "practice.json")


def cmd_compare(a):
    x, y = read(a.a), read(a.b)
    spec = spec_of(x["track"])
    if x.get("world") != y.get("world"):
        print("careful: these two were scored by different versions of the world, or one was scored before versions were noted")
    v = decide(spec, x["trials"], y["trials"], 1)
    print(f"practice only: gain {v['gain']:+.4f}, p {v['p']:.4f}; " + ("would pass a first exam" if v["promote"] else "; ".join(v["against"])))
    print(json.dumps({"by_family": v["by_family"], "guards": v["guards"]}, indent=1))


def cmd_freeze(a):
    spec, track = spec_of(a.track), a.track
    king = reigns(track)[-1]
    done = exams(track)
    waiting = [e["id"] for e in done if not (HOME / track / "exams" / e["id"] / "verdict.json").exists()]
    if waiting:
        raise SystemExit(f"judge {waiting[0]} first: a track holds one open exam at a time")
    sha = seal(track, a.body)
    if sha == king["sha"]:
        raise SystemExit("that is the champion itself")
    if any(e["candidate"] == sha for e in done):
        raise SystemExit("this exact body already had its exam")
    k = 1 + sum(e["reign"] == king["reign"] for e in done)
    nonce = secrets.token_hex(16)
    trials = draw(nonce, spec["families"], spec["trials_per_family"])
    eid = f"{len(done) + 1:03d}"
    path = HOME / track / "exams" / eid / "exam.json"
    create(path,
           {"id": eid, "track": track, "reign": king["reign"], "exam_of_reign": k, "champion": king["sha"], "candidate": sha,
            "note": a.note, "nonce": nonce, "world": world_of(spec), "trials": trials, "at": stamp()})
    settle(path)
    if read(path)["nonce"] != nonce:
        raise SystemExit(f"another machine froze {eid} at the same moment and its exam stands: judge that one, then freeze again")
    print(f"{track}/{eid}: exam {k} of reign {king['reign']}, {len(trials)} fresh trials, needs p <= {exam_alpha(k):.4f}")


def unedited(track, exam):
    if exam.get("world", now := world_of(spec_of(track))) != now:
        raise SystemExit("the track's rule, its world or the simulator's version changed after the freeze: judge with the ones it was frozen with")


def machine():
    """The kind of processor. Bodies that compile for the machine they run on score a little differently on another kind."""
    try:
        lines = Path("/proc/cpuinfo").read_text().split("\n\n")[0].splitlines()
        about = sorted(x for x in lines if x.startswith(("model name", "flags", "CPU implementer", "CPU part", "Features")))
    except OSError:
        about = [platform.machine(), platform.processor()]
    return hashlib.sha256("\n".join(about).encode()).hexdigest()[:16]


def score_both(spec, track, exam, drawn, d, workers, pairs=(("champion", "candidate"), ("candidate", "champion"))):
    """Sealed bodies on the same trials, resuming whatever was finished. Returns their score lists.

    pairs: who plays, and who shows that a trial can be played here when that body fails in it. All are keys of `exam`.
    """
    got, trials = [], drawn["trials"]
    if [tuple(t) for t in trials] != draw(drawn["nonce"], spec["families"], len(trials) // len(spec["families"])):
        raise SystemExit(f"the trials in {d} are not the ones that were drawn")
    for who, other in pairs:
        path, body = d / f"{who}.json", HOME / track / "bodies" / exam[who][:16]
        if digest_of(body) != exam[who]:
            raise SystemExit(f"the sealed {who} was changed after the freeze")
        if not path.exists():
            def check(local):
                unedited(track, exam)
                if digest_of(local) != exam[who]:
                    raise SystemExit(f"the sealed {who} was changed after the freeze")

            def witness(t):
                got = run_all(spec, HOME / track / "bodies" / exam[other][:16], [tuple(t)], d / "logs" / "witness", 1)[0]
                return "error" not in got

            scored = run_all(spec, body, [tuple(t) for t in trials], d / "logs" / who, workers, d / "trials" / who, check, witness)
            broken = [t for t in scored if failed(t)]
            if broken:                          # zeros here would give the crown away, or refuse it. What is finished stays
                raise SystemExit(f"{len(broken)} trials of the {who} failed on this machine, so nothing is judged yet: {broken[0]['error']}")
            if all("error" in t for t in scored) and (who == pairs[0][0] or not witness(trials[0])):
                shutil.rmtree(d / "trials" / who, ignore_errors=True)
                raise SystemExit(f"no body can play on this machine, so nothing is judged: {scored[0]['error']}")
            if any(t.get("cage", "full") != "full" for t in scored):
                raise SystemExit("this machine can't close the cage around a body (it needs root on Linux): judge on another one")
            create_or_agree(path, scored)
            settle(path)                        # a list that another machine wrote at the same moment may have replaced this one
        got.append(read(path))
        if sorted((t["family"], t["seed"]) for t in got[-1]) != sorted(tuple(t) for t in trials):
            raise SystemExit(f"{path} does not hold exactly the frozen trials")
    there = {(t["family"], t["seed"]): t["scene"] for t in got[0] if "scene" in t}
    apart = [k for t in got[-1] if "scene" in t and there.get(k := (t["family"], t["seed"]), t["scene"]) != t["scene"]]
    if apart:                                   # one machine couldn't build a scene and took the spare one
        for who, _ in pairs:
            for f, s in apart:
                (d / "trials" / who / f"{f}-{s}.json").unlink(missing_ok=True)
            (d / f"{who}.json").unlink(missing_ok=True)
        raise SystemExit(f"the bodies met different scenes in {apart}: these trials are void, judge again")
    return got


def cmd_judge(a):
    track, eid = a.exam.split("/")
    spec, d = spec_of(track), HOME / track / "exams" / eid
    if (d / "verdict.json").exists():
        raise SystemExit(f"already judged: {d / 'verdict.json'}")
    exam = read(d / "exam.json")
    unedited(track, exam)
    try:
        create(d / "machine.json", {"machine": machine()})
    except FileExistsError:
        if read(d / "machine.json")["machine"] != machine():
            raise SystemExit("this exam was begun on another kind of processor, where bodies may score differently: finish it there, "
                             "or start it over by deleting everything in it but exam.json and replay/trials.json") from None
    seed = int(exam["nonce"][:8], 16)
    v = decide(spec, *score_both(spec, track, exam, exam, d, a.workers), exam["exam_of_reign"], seed=seed)
    if v["promote"]:
        path = d / "replay" / "trials.json"
        nonce = secrets.token_hex(16)       # drawn only now, so the replay is fresh for the exam's winner too
        try:
            create(path, {"nonce": nonce, "trials": draw(nonce, spec["families"], math.ceil(spec.get("replay", REPLAY) / len(spec["families"])))})
        except FileExistsError:
            pass
        settle(path)
        lists = score_both(spec, track, exam, read(path), path.parent, a.workers)
        again = decide(spec, *lists, None)
        if again["promote"] and exam["reign"] > 0:      # only a winner is worth the first champion's time
            known = dict(exam, first=reigns(track)[0]["sha"])
            pairs = ("candidate", "champion"), ("first", "candidate")
            again["against"] += since_first(spec, score_both(spec, track, known, read(path), path.parent, a.workers, pairs)[1], lists[1])
        again["promote"] = not again["against"]
        v.update(promote=again["promote"], against=[f"replay: {x}" for x in again["against"]], replay=again)
    v.update(id=eid, track=track, candidate_sha=exam["candidate"], note=exam["note"], at=stamp())
    if v["promote"]:
        reign = exam["reign"] + 1
        create_or_agree(HOME / track / "champions" / f"{reign:03d}.json",
                        {"reign": reign, "sha": exam["candidate"], "note": exam["note"], "exam": eid, "at": stamp()}, "exam", "sha")
    create_or_agree(d / "verdict.json", v, "promote", "candidate_sha")
    print(json.dumps(v, indent=1))


CARD = ("track", "claim", "status", "evidence", "breaks")


def parse_card(text):
    m = re.match(r"---\n(.*?)\n---\n", text, re.S)
    if not m:
        raise SystemExit("a lesson starts with a --- header ---")
    head = dict(line.split(":", 1) for line in m[1].splitlines() if ":" in line)
    head = {k.strip(): v.strip() for k, v in head.items()}
    missing = [k for k in CARD if not head.get(k)]
    if missing:
        raise SystemExit(f"lesson header lacks {missing}: a claim needs its evidence and the case where it breaks")
    if head["status"] not in ("confirmed", "practice", "refuted", "inherited"):
        raise SystemExit("status is confirmed (passed an exam), practice, refuted or inherited")
    return head, text[m.end():].strip()


def cmd_lesson(a):
    text = Path(a.file).read_text()
    head, _ = parse_card(text)
    p = create(HOME / "lessons" / slug(head["track"]) / f"{slug(Path(a.file).stem)}.md", text)
    print(p)


def cards(track):
    for t in dict.fromkeys((track, re.sub(r"-v\d+\Z", "", track), "all")):      # a new version of a track keeps the old one's lessons
        for p in sorted((HOME / "lessons" / t).glob("*.md")):
            yield p, *parse_card(p.read_text())


def cmd_digest(a):
    order = ("confirmed", "inherited", "practice", "refuted")
    got = sorted(cards(a.track), key=lambda c: (c[1]["track"] == "all", order.index(c[1]["status"])))
    print(f"# What earlier rounds learned about {a.track}\n")
    print("`confirmed` passed an exam on fresh trials. `practice` is a lead, not a fact. `refuted` was tried and failed: don't repeat it unchanged.\n")
    for p, h, body in got:
        print(f"## [{h['status']}] {h['claim']}\n\nEvidence: {h['evidence']}\n\nBreaks when: {h['breaks']}\n\n{body}\n")


def cmd_distill(a):
    for path in a.logs:
        print(json.dumps(distill(path), indent=1))


def distill(path):
    """Counts only. Handles hh / embody logs and any track log that ends in a result line."""
    bets, wakes, promoted, rejected, steps, result, last = {}, [], 0, 0, 0, None, None
    switches, note = [], None
    for line in (gzip.open if str(path).endswith(".gz") else open)(path, "rt"):
        try:
            e = json.loads(line)
        except ValueError:
            continue
        name, p = e.get("name"), e.get("payload") or {}
        if name in ("embody.step", "embody.wake"):
            steps += 1
            r = p.get("result")
            if r:
                b = bets.setdefault(r["id"], {"kept": 0, "missed": 0, "missed_when": []})
                b["kept" if r["kept"] else "missed"] += 1
                if not r["kept"] and len(b["missed_when"]) < 3:
                    b["missed_when"].append({"expected": r["expect"], "saw": {k: p["state"].get(k) for k in r["expect"]}, "before": last})
            if p.get("wake"):
                wakes.append({"step": steps, "why": p["wake"]})
            last = p.get("state")
        elif name == "body.promoted":
            promoted += 1
        elif name == "body.rejected":
            rejected += 1
        elif "result" in e:
            result = e["result"]
        elif "t" in e and e.get("note") != note:
            note = e.get("note")
            switches.append([e["t"], note])
    out = {"log": str(path)}
    if steps:
        out.update(steps=steps, bets=bets, wakes=len(wakes), wake_list=wakes[:20], promoted=promoted, rejected=rejected)
    if result:
        out.update(result=result, modes=switches[:40])
    return out


def cmd_board(a):
    text = board()
    tmp = HOME / ".BOARD.tmp"
    tmp.write_text(text)
    tmp.replace(HOME / "BOARD.md")
    print(text)


def board():
    out = ["# Board", "", f"Rebuilt {stamp()} from the records by `loop.py board`. Don't edit it by hand.", ""]
    for d in sorted(p.parent for p in HOME.glob("*/track.json")):
        track, spec, kings = d.name, read(d / "track.json"), reigns(d.name)
        out += [f"## {track}", "", spec["about"], "", f"**Champion:** reign {kings[-1]['reign']}, `{kings[-1]['sha'][:16]}`, {kings[-1]['note']}", ""]
        rows = []
        for e in exams(track):
            v = d / "exams" / e["id"] / "verdict.json"
            if not v.exists():
                rows.append(f"| {e['id']} | {e['note']} | | | | open |")
                continue
            v = read(v)
            rows.append(f"| {e['id']} | {e['note']} | {v['champion']:.3f} | {v['candidate']:.3f} | {v['gain']:+.3f} (p {max(v['p'], .0001):.4f}, bar {v['alpha']:.4f}) | "
                        + (f"replay {v['replay']['gain']:+.3f}; " if "replay" in v else "") + ("**promoted**" if v["promote"] else "rejected: " + "; ".join(v["against"])) + " |")
        if rows:
            out += ["| Exam | Candidate | Champion score | Candidate score | Gain | Verdict |", "|---|---|---:|---:|---|---|", *rows, ""]
        got = [read(p) for p in sorted(d.glob("practice/*/practice.json"))]
        if got:
            best = sorted(got, key=lambda r: -r["summary"]["mean"])[:5]
            out += [f"Practice runs: {len(got)}. Best five, on practice trials only:", "",
                    *(f"- {r['summary']['mean']:.3f} `{r['sha'][:8]}` {r['note']}" for r in best), ""]
    all_cards = [(p.parent.name, parse_card(p.read_text())[0]) for p in sorted((HOME / "lessons").glob("*/*.md"))]
    if all_cards:
        out += ["## Lessons", "", "| Track | Status | Claim | Breaks when |", "|---|---|---|---|"]
        out += [f"| {t} | {h['status']} | {h['claim']} | {h['breaks']} |" for t, h in all_cards]
    return "\n".join(out) + "\n"


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    s = p.add_subparsers(dest="cmd", required=True)
    def add(name, fn, *args):
        q = s.add_parser(name)
        q.set_defaults(fn=fn)
        for names, kw in args:
            q.add_argument(*names, **kw)
    note = (("--note",), {"default": ""})
    workers = (("--workers",), {"type": int, "default": os.cpu_count() or 1})
    add("init", cmd_init, (("track",), {}), (("spec",), {}), (("body",), {}), note)
    add("seeds", cmd_seeds, (("track",), {}), (("n",), {"type": int, "nargs": "?", "default": 4}))
    add("run", cmd_run, (("track",), {}), (("body",), {}), (("--dev",), {"type": int, "default": 4}), (("--out",), {}), note, workers)
    add("regress", cmd_regress, (("track",), {}), (("body",), {}), (("--parent",), {"help": "the body before the patch; the champion if left out"}),
        (("--only",), {"nargs": "+", "help": "just these cases"}), workers)
    add("compare", cmd_compare, (("a",), {}), (("b",), {}))
    add("freeze", cmd_freeze, (("track",), {}), (("body",), {}), (("--note",), {"required": True}))
    add("judge", cmd_judge, (("exam",), {}), workers)
    add("lesson", cmd_lesson, (("file",), {}))
    add("digest", cmd_digest, (("track",), {}))
    add("distill", cmd_distill, (("logs",), {"nargs": "+"}))
    add("board", cmd_board)
    a = p.parse_args(argv)
    a.fn(a)


if __name__ == "__main__":
    main()
