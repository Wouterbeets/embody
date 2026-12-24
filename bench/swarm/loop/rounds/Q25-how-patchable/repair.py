#!/usr/bin/env python3
"""Repair bodies under a meter: each repairer gets a body, one failing log, 15 minutes and 20 trials, and never sees the fault's name or code.

    repair.py serve ROOT                        the practice server; it holds the budgets and keeps every trial's log
    repair.py new ROOT BLOCK BODY FAULT SEED    make a folder with the log of FAULT on SEED, print its name (BODY: a folder in bodies/)
    repair.py chain ROOT BLOCK BODY SEED FAULT...    the same for one repairer who gets the faults one after the other
    repair.py prompt ROOT WHO                   print the exact text that repairer gets
    repair.py start ROOT WHO...                 start the clocks, just before the repairers are launched
    repair.py finish ROOT WHO                   take the entry: body/ now, or the copy made when the time ran out

ROOT holds minds/<random name>/ for the repairers and private/ for the records. The random name hides body and fault. Adapted from Q21's grow.py.
"""
import json
import re
import secrets
import shutil
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
LOOP = HERE.parents[1]
sys.path[:0] = [str(LOOP), str(HERE)]
import faults  # noqa: E402
import loop  # noqa: E402

TRIALS, MINUTES, SEED_LIMIT, CORES, EACH, PORT = 20, 15, 500_000, 4, 2, 8625
WORKING = ("plain", "weak_knee", "shove", "payload", "imu_bias", "new_firmware")        # `ice` does nothing in version 3 (found here), so it is not offered
SPEC = dict(json.loads((LOOP / "kit/robo12/track-v3.json").read_text()), run=["{python}", str(HERE / "faults.py"), "{body}", "{family}", "{seed}", "{log}"])
CHECK = re.search(r'CHECK = """(.*?)"""', (HERE.parent / "Q21-do-notes-compound-again/grow.py").read_text(), re.S)[1]


def body_copy(src, dst):
    shutil.copytree(src, dst, ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "*.so"))
    return dst


def record(root, who):
    return root / "private" / f"{who}.json"


def play(body, case, seed, kept):
    """One trial with the log at `kept`.gz. Nothing in the log or the result names the fault."""
    got = loop.trial(SPEC, body, {"plain": "clean"}.get(case, case), seed, kept)
    gz, text = Path(f"{kept}.gz"), ""
    if gz.exists():
        lines = loop.gzip.open(gz, "rt").read().splitlines()
        end = json.loads(lines[-1]) if lines else {}
        if "result" in end:
            end["result"].pop("family")
            lines[-1] = json.dumps(end)
            got.update({k: end["result"].get(k) for k in ("uptime", "progress_m", "skated_m")})
        text = "\n".join(lines) + "\n"
    return got, text


def hand_out(root, who, body, stage):
    """The log of one failing trial with the body as it is now."""
    r, d = loop.read(record(root, who)), root / "minds" / who
    tmp = body_copy(body, root / "private" / "run" / f"{who}-hand-{stage}")
    got, text = play(tmp, r["faults"][stage], r["seed"], root / "private" / "logs" / who / f"handed-{stage}.jsonl")
    shutil.rmtree(tmp)
    (d / "failing.jsonl").write_text(text)
    return got["score"]


def make(root, block, body, seed, kinds, chain):
    assert all(f in faults.NEW for f in kinds) and (HERE / "bodies" / body).is_dir()
    who = secrets.token_hex(4)
    d = root / "minds" / who
    d.mkdir(parents=True)
    (d / "logs").mkdir()
    body_copy(HERE / "bodies" / body, d / "body")
    shutil.copy(HERE / "practice.py", d)
    shutil.copy(HERE / "INTERFACE.md", d)
    loop.create(record(root, who), {"who": who, "block": block, "body": body, "seed": int(seed), "faults": kinds, "chain": chain})
    hand_out(root, who, d / "body", 0)
    print(who)


def new(root, block, body, fault, seed):
    make(root, block, body, seed, [fault], False)


def chain(root, block, body, seed, *kinds):
    make(root, block, body, seed, list(kinds), True)


CHAIN = """
You will repair the same body four times. When you are done with a repair, or its time is up, run `python3 practice.py next`: it takes your entry, puts the log of a new failing case
in failing.jsonl, and gives you 15 new minutes and 20 new trials. `failing` then means the new case, and `failing1`, `failing2` ... the earlier ones, which now count as cases that work.
The robot has only one of these troubles at a time. Keep what you repaired. Do all four before you answer.
"""


def prompt(root, who):
    text = re.search(r"```text\n(.*?)```", (HERE / "PROMPT.md").read_text(), re.S)[1]
    if loop.read(record(root, who))["chain"]:
        text = text.replace("\nRules:\n", CHAIN + "\nRules:\n").replace("at most 200 words", "at most 400 words")
    print(text.replace("{DIR}", str(root / "minds" / who)))


def start(root, *whos):
    for who in whos:
        loop.create(root / "private" / f"{who}.start-0", str(time.time()))


def take(root, who, stage):
    late, dst = root / "private" / f"{who}.deadline-{stage}", root / "private" / "entries" / f"{who}-{stage}"
    minutes = (time.time() - float((root / "private" / f"{who}.start-{stage}").read_text())) / 60
    body_copy(late if late.exists() else root / "minds" / who / "body", dst)
    loop.create(root / "private" / f"{who}.end-{stage}", {"minutes": round(min(minutes, MINUTES), 2), "late": late.exists(), "sha": loop.digest_of(dst)[:16]})
    return f"{who} stage {stage}: {'copy at the deadline' if late.exists() else 'as left'}, {minutes:.1f} min"


def stage_of(root, who):
    return max((int(p.name.rsplit("-", 1)[1]) for p in (root / "private").glob(f"{who}.start-*")), default=None)


def finish(root, who):
    print(take(root, who, stage_of(root, who)))


class Server:
    def __init__(self, root):
        self.root, self.lock, self.used, self.gates = root, threading.Lock(), {}, {}
        self.cores = threading.Semaphore(CORES)
        for line in self.lines():
            key = line["who"], line["stage"]
            self.used[key] = self.used.get(key, 0) + 1
        threading.Thread(target=self.deadlines, daemon=True).start()

    def lines(self):
        p = self.root / "private" / "trials.jsonl"
        return [json.loads(x) for x in p.read_text().splitlines()] if p.exists() else []

    def minutes(self, who, stage):
        return (time.time() - float((self.root / "private" / f"{who}.start-{stage}").read_text())) / 60

    def deadlines(self):
        while True:
            for p in (self.root / "private").glob("*.start-*"):
                who, stage = p.name.split(".start-")
                late = p.with_name(f"{who}.deadline-{stage}")
                if self.minutes(who, stage) >= MINUTES and not late.exists() and not (self.root / "private" / "entries" / f"{who}-{stage}").exists():
                    body_copy(self.root / "minds" / who / "body", late)
            time.sleep(2)

    def trial(self, who, stage, sent, shown, case, seed, n):
        with self.gates[who], self.cores:
            name = f"{stage + 1}-{n:02d}-{shown}-{seed}.jsonl"
            body = body_copy(sent, self.root / "private" / "run" / f"{who}-{stage}-{n:02d}")
            got, text = play(body, case, seed, self.root / "private" / "logs" / who / name)
            shutil.rmtree(body)
            if text:
                (self.root / "minds" / who / "logs" / name).write_text(text)
        got = dict(got, family=case, who=who, stage=stage, n=n, minute=round(self.minutes(who, stage), 1), sha=loop.digest_of(sent)[:16])
        with self.lock, (self.root / "private" / "trials.jsonl").open("a") as fh:
            fh.write(json.dumps(got) + "\n")
        out = f"{n:02d} {shown}:{seed} score {got['score']:.3f} falls {got['guards']['falls']:.0f}"
        if got.get("uptime") is not None:
            out += (f" uptime {got['uptime']:.2f} progress {got['progress_m']:.1f} m, of which sliding {got['skated_m']:.1f} m"
                    f" slide {got['guards']['slide']:.2f} effort {got['guards']['effort']:.3f} log logs/{name}")
        return out + (f" ERROR {got['error'][-300:]}" if "error" in got else "")

    def answer(self, who, do):
        stage = stage_of(self.root, who) if re.fullmatch(r"[0-9a-f]{8}", who) else None
        if stage is None:
            yield "unknown folder or clock not started"
            return
        r, d, key = loop.read(record(self.root, who)), self.root / "minds" / who, (who, stage)
        ended = (self.root / "private" / f"{who}.end-{stage}").exists()
        cases = dict({c: c for c in WORKING}, failing=r["faults"][stage], **{f"failing{i + 1}": f for i, f in enumerate(r["faults"][:stage])})
        gone = self.minutes(who, stage)
        if do[0] == "next" and r["chain"] and not ended:
            if stage + 1 == len(r["faults"]):
                yield "that was the last one: body/ is your entry"
                return
            yield take(self.root, who, stage).split(": ")[1]
            entry = self.root / "private" / "entries" / f"{who}-{stage}"
            if (self.root / "private" / f"{who}.deadline-{stage}").exists():       # later edits don't count, so the next repair starts without them
                shutil.rmtree(d / "body")
                body_copy(entry, d / "body")
                yield "body/ is back at how it was when the time ran out"
            hand_out(self.root, who, entry, stage + 1)
            loop.create(self.root / "private" / f"{who}.start-{stage + 1}", str(time.time()))
            yield f"repair {stage + 2} of {len(r['faults'])}: failing.jsonl is new, the clock runs"
            return
        if do[0] == "run":
            if gone >= MINUTES or ended:
                yield "time is up: body/ as it was at 15 minutes is your entry" + (". Go on with: python3 practice.py next" if r["chain"] and stage + 1 < len(r["faults"]) else "")
                return
            try:
                want = [(c, int(s)) for c, s in (x.split(":") for x in do[1:])]
                assert want and all(c in cases and 0 <= s < SEED_LIMIT for c, s in want)
            except (ValueError, AssertionError):
                yield f"use: run CASE:SEED ... with cases {', '.join(cases)} and seeds 0 to {SEED_LIMIT - 1}"
                return
            with self.lock:
                first = self.used.get(key, 0)
                if first + len(want) > TRIALS:
                    yield f"that is {len(want)} trials and you have {TRIALS - first} left"
                    return
                self.used[key] = first + len(want)
                self.gates.setdefault(who, threading.Semaphore(EACH))
            body = body_copy(d / "body", self.root / "private" / "sent" / f"{who}-{stage}-{first + 1:02d}")
            with ThreadPoolExecutor(EACH) as ex:
                for f in as_completed([ex.submit(self.trial, who, stage, body, c, cases[c], s, first + i) for i, (c, s) in enumerate(want, 1)]):
                    yield f.result()
        elif do[0] == "check":
            tmp = body_copy(d / "body", self.root / "private" / "checks" / f"{who}-{secrets.token_hex(3)}")
            try:
                out = subprocess.run([sys.executable, "-c", CHECK, str(tmp)], capture_output=True, text=True, timeout=60)
                yield (out.stdout + out.stderr)[-1500:].strip()
            except subprocess.TimeoutExpired:
                yield "too slow: 3000 calls took over 60 s"
        yield f"used {self.used.get(key, 0)} of {TRIALS} trials and {self.minutes(who, stage):.1f} of {MINUTES} minutes"


def serve(root):
    server = Server(root)

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            ask = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            self.send_response(200)
            self.end_headers()
            for line in server.answer(ask["who"], ask["do"]):
                self.wfile.write((line + "\n").encode())
                self.wfile.flush()

        def log_message(self, *a):
            pass

    ThreadingHTTPServer(("127.0.0.1", PORT), Handler).serve_forever()


if __name__ == "__main__":
    what, root = sys.argv[1], Path(sys.argv[2]).resolve()
    (root / "private").mkdir(parents=True, exist_ok=True)
    {"serve": serve, "new": new, "chain": chain, "prompt": prompt, "start": start, "finish": finish}[what](root, *sys.argv[3:])
