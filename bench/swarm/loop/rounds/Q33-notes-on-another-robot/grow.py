#!/usr/bin/env python3
"""Grow bodies under a metered budget: each mind gets a folder, 60 practice trials and 40 minutes, and never sees the world's code.

Q21's file, for a robot that depends on the arm.

    grow.py serve ROOT                      the practice server; it holds the budgets and keeps every trial's log
    grow.py new ROOT BLOCK ARM              make a folder for one mind (the names in ARMS), print its name
    grow.py prompt ROOT WHO                 print the exact text that mind gets
    grow.py start ROOT WHO...               start the clocks, just before the minds are launched
    grow.py finish ROOT WHO                 take the entry: body/ now, or the copy made when the time ran out

ROOT holds minds/<random name>/ for the minds and private/ for the records. The random name hides the arm.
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
sys.path.insert(0, str(LOOP))
sys.path.insert(0, str(HERE / "robot"))
import loop  # noqa: E402
import track  # noqa: E402

TRIALS, MINUTES, SEED_LIMIT, CORES, EACH = 60, 40, 500_000, 4, 2
Q21 = HERE.parent / "Q21-do-notes-compound-again"
OLD = Q21 / "notes-3.md"
ARMS = {                                        # arm: robot, notes, code. The small arm differs by the model that is started, not here
    "cold": ("second", None, None),
    "notes": ("second", OLD, None),
    "code": ("second", OLD, Q21 / "candidate"),
    "small": ("second", OLD, None),
}
FAMILIES = track.spec("second")["families"]
CHECK = """
import random, sys, time
sys.path.insert(0, sys.argv[1])
from controller import Controller
c, g, q, z = Controller(), random.Random(1).gauss, *eval(sys.argv[2])
start = time.time()
for t in range(3000):
    n = lambda: round(g(0, .004), 5)
    s = dict(t=t, x=n(), y=n(), z=z + n(), vx=n(), vy=n(), vz=n(), roll=n(), pitch=n(), yaw=n(), wx=n(), wy=n(), wz=n(),
             q=[v + n() for v in q], dq=[n() for _ in q], contact=[1, 1], goal=[4.0, 1.0], status="down" if 2000 < t < 2100 else "ok")
    u = c.act(s)
    assert u is None or (len(u) == 12 and all(abs(float(v)) < 1e9 for v in u)), f"tick {t}: {u}"
print(f"ok, {(time.time() - start) / 3:.2f} ms per call")
"""


def body_copy(src, dst):
    shutil.copytree(src, dst, ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "*.so"))
    return dst


def record(root, who):
    return root / "private" / f"{who}.json"


def new(root, block, arm):
    robot, notes, code = ARMS[arm]
    who = secrets.token_hex(4)
    d = root / "minds" / who
    (d / "body").mkdir(parents=True)
    (d / "logs").mkdir()
    shutil.copy(HERE / "practice.py", d)
    (d / "INTERFACE.md").write_text(track.interface(robot))
    if notes:
        shutil.copyfile(notes, d / "NOTES.md")
    if code:
        body_copy(code, d / "champion")
    loop.create(record(root, who), {"who": who, "block": block, "arm": arm})
    print(who)


def prompt(root, who):
    (_, notes, code), out = ARMS[loop.read(record(root, who))["arm"]], []
    for line in re.search(r"```text\n(.*?)```", (HERE / "PROMPT.md").read_text(), re.S)[1].splitlines():
        tag = re.match(r"\[(NOTES|CODE)\] ?", line)
        if not tag or {"NOTES": notes, "CODE": code}[tag[1]]:
            out.append(line[tag.end():] if tag else line)
    print("\n".join(out).replace("{DIR}", str(root / "minds" / who)))


def start(root, *whos):
    for who in whos:
        loop.create(root / "private" / f"{who}.start", str(time.time()))


def finish(root, who):
    late, dst = root / "private" / f"{who}.deadline", root / "private" / "entries" / who
    minutes = (time.time() - float((root / "private" / f"{who}.start").read_text())) / 60
    body_copy(late if late.exists() else root / "minds" / who / "body", dst)
    print(who, "deadline copy" if late.exists() else "as left", f"{minutes:.1f} min", loop.digest_of(dst)[:16])


class Server:
    def __init__(self, root):
        self.root, self.lock, self.used, self.gates = root, threading.Lock(), {}, {}
        self.cores = threading.Semaphore(CORES)
        for line in self.lines():
            self.used[line["who"]] = self.used.get(line["who"], 0) + 1
        threading.Thread(target=self.deadlines, daemon=True).start()

    def lines(self):
        p = self.root / "private" / "trials.jsonl"
        return [json.loads(x) for x in p.read_text().splitlines()] if p.exists() else []

    def robot(self, who):
        return ARMS[loop.read(record(self.root, who))["arm"]][0]

    def minutes(self, who):
        p = self.root / "private" / f"{who}.start"
        return (time.time() - float(p.read_text())) / 60 if p.exists() else None

    def deadlines(self):
        while True:
            for p in (self.root / "private").glob("*.start"):
                late = p.with_suffix(".deadline")
                if self.minutes(p.stem) >= MINUTES and not late.exists() and not (self.root / "private" / "entries" / p.stem).exists():
                    body_copy(self.root / "minds" / p.stem / "body", late)
            time.sleep(2)

    def trial(self, who, sent, family, seed, n):
        with self.gates[who], self.cores:
            name = f"{n:02d}-{family}-{seed}.jsonl"
            kept = self.root / "private" / "logs" / who / name
            body = body_copy(sent, self.root / "private" / "run" / f"{who}-{n:02d}")     # its own copy, so two trials never compile into one folder
            got = loop.trial(track.spec(self.robot(who)), body, family, seed, kept)
            shutil.rmtree(body)
            gz, end = Path(f"{kept}.gz"), {}
            if gz.exists():
                text = loop.gzip.open(gz, "rt").read()
                (self.root / "minds" / who / "logs" / name).write_text(text)
                end = json.loads(text.splitlines()[-1]).get("result", {}) if text else {}
        row = dict(got, who=who, n=n, minute=round(self.minutes(who), 1), sha=loop.digest_of(sent)[:16], **{k: end.get(k) for k in ("uptime", "progress_m", "skated_m")})
        with self.lock, (self.root / "private" / "trials.jsonl").open("a") as fh:
            fh.write(json.dumps(row) + "\n")
        out = f"{n:02d} {family}:{seed} score {got['score']:.3f} falls {got['guards']['falls']:.0f}"
        if end:
            out += (f" uptime {end['uptime']:.2f} progress {end['progress_m']:.1f} m, of which sliding {end['skated_m']:.1f} m"
                    f" slide {got['guards']['slide']:.2f} effort {got['guards']['effort']:.3f} log logs/{name}")
        return out + (f" ERROR {got['error'][-300:]}" if "error" in got else "")

    def answer(self, who, do):
        gone = self.minutes(who)
        if gone is None:
            yield "unknown folder or clock not started"
            return
        d = self.root / "minds" / who
        if do[0] == "run":
            if gone >= MINUTES:
                yield "time is up: body/ as it was at 40 minutes is your entry"
                return
            try:
                want = [(f, int(s)) for f, s in (x.split(":") for x in do[1:])]
                assert want and all(f in FAMILIES and 0 <= s < SEED_LIMIT for f, s in want)
            except (ValueError, AssertionError):
                yield f"use: run FAMILY:SEED ... with families {', '.join(FAMILIES)} and seeds 0 to {SEED_LIMIT - 1}"
                return
            with self.lock:
                first = self.used.get(who, 0)
                if first + len(want) > TRIALS:
                    yield f"that is {len(want)} trials and you have {TRIALS - first} left"
                    return
                self.used[who] = first + len(want)
                self.gates.setdefault(who, threading.Semaphore(EACH))
            body = body_copy(d / "body", self.root / "private" / "sent" / f"{who}-{first + 1:02d}")
            with ThreadPoolExecutor(EACH) as ex:
                for f in as_completed([ex.submit(self.trial, who, body, fam, s, first + i) for i, (fam, s) in enumerate(want, 1)]):
                    yield f.result()
        elif do[0] == "check":
            tmp = body_copy(d / "body", self.root / "private" / "checks" / f"{who}-{secrets.token_hex(3)}")
            try:
                r = subprocess.run([sys.executable, "-c", CHECK, str(tmp), repr(track.rest(self.robot(who)))], capture_output=True, text=True, timeout=60)
                yield (r.stdout + r.stderr)[-1500:].strip()
            except subprocess.TimeoutExpired:
                yield "too slow: 3000 calls took over 60 s"
        yield f"used {self.used.get(who, 0)} of {TRIALS} trials and {self.minutes(who):.1f} of {MINUTES} minutes"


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

    ThreadingHTTPServer(("127.0.0.1", 8612), Handler).serve_forever()


if __name__ == "__main__":
    what, root = sys.argv[1], Path(sys.argv[2]).resolve()
    (root / "private").mkdir(parents=True, exist_ok=True)
    {"serve": serve, "new": new, "prompt": prompt, "start": start, "finish": finish}[what](root, *sys.argv[3:])
