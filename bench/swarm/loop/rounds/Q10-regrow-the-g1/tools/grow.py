#!/usr/bin/env python3
"""Grow bodies under a metered budget: each mind gets a folder, 60 practice trials and 60 minutes, and never sees the world's code.

    grow.py serve ROOT                      the practice server; it holds the budgets and keeps every trial's log
    grow.py new ROOT ARM NOTES              make a folder for one mind (ARM: notes, none, both, code), print its name
    grow.py resume ROOT MINUTES WHO...      after an outage: clocks stop at MINUTES, and a fresh mind can carry on in the same folder
    grow.py finish ROOT WHO                 take the entry: body/ now, or the copy made when the time ran out

ROOT holds minds/<random name>/ for the minds and private/ for the records. The random name hides the arm.
"""
import json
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
LOOP = HERE.parents[2]
sys.path.insert(0, str(LOOP))
import loop  # noqa: E402

TRIALS, MINUTES, SEED_LIMIT, CORES, EACH = 60, 60, 500_000, 4, 2
KIT = LOOP / "kit/g1floor"
SPEC = json.loads((KIT / "track.json").read_text())
CHECK = """
import json, math, random, sys, time
sys.path.insert(0, sys.argv[1])
from controller import Controller
g, q = random.Random(1).gauss, [-.3, 0, 0, .62, -.32, 0] * 2 + [0] * 31
c = Controller(json.loads(sys.argv[2]))
start = time.time()
for t in range(3000):
    n = lambda: round(g(0, .004), 4)
    z, up = (.1, .1) if t < 1000 else (.75, 1.)
    body = dict(pelvis_pos=[n(), n(), z], pelvis_quat=[math.sqrt((1 + up) / 2), 0, math.sqrt((1 - up) / 2), 0], pelvis_vel=[n(), n(), n()],
                pelvis_angvel=[n(), n(), n()], upright=up, fallen=t < 1000, foot_fn=[170., 170.], valid=True, l_hand=[.2, .2, .8], r_hand=[.2, -.2, .8],
                l_foot=[0, .1, .04], r_foot=[0, -.1, .04])
    u = c.act(dict(t=t / 500, tick=t, goal=[.5, 0., .2] if t > 2000 else [0., 0., 0.], body=body,
                   motors=dict(q=[v + n() for v in q], dq=[n() for _ in q], tau=[0.] * 43)))
    assert u is None or all(len(v) == 43 and all(abs(float(x)) < 1e9 for x in v) for k, v in u.items() if v is not None), f"tick {t}: {u}"
    json.dumps(getattr(c, "note", None))
print(f"ok, {(time.time() - start) / 3:.2f} ms per call")
"""


ROBOT = subprocess.run([sys.executable, "-c", "import json, sys; sys.path.insert(0, sys.argv[1]); import world;"
                        "print(json.dumps(world.G1Floor(0).spec()))", str(KIT)], capture_output=True, text=True, check=True).stdout


def body_copy(src, dst):
    shutil.copytree(src, dst, ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "*.so"))
    return dst


def record(root, who):
    return root / "private" / f"{who}.json"


def nets(dst):
    """The sealed part: the champion's two weight files, unchanged, behind a loader that knows nothing about how they are used."""
    dst.mkdir(parents=True)
    for f in ("net.py", "mlp.c"):
        shutil.copy(HERE / "nets" / f, dst)
    for old, name in (("getup_policy", "getup"), ("loco_policy", "walk")):
        shutil.copyfile(KIT / "champion" / f"{old}.bin", dst / f"{name}.bin")
        meta = json.loads((KIT / "champion" / f"{old}.json").read_text())
        (dst / f"{name}.json").write_text(json.dumps({k: meta[k] for k in ("dims", "q0", "scale", "kp", "kd")}))


def new(root, arm, notes):
    who = secrets.token_hex(4)
    d = root / "minds" / who
    (d / "body").mkdir(parents=True)
    (d / "logs").mkdir()
    shutil.copy(HERE / "practice.py", d)
    shutil.copy(HERE.parent / "INTERFACE.md", d)
    nets(d / "body" / "nets")
    if arm in ("notes", "both"):
        shutil.copyfile(notes, d / "NOTES.md")
    if arm in ("code", "both"):
        body_copy(KIT / "champion", d / "champion")
    loop.create(record(root, who), {"who": who, "arm": arm})
    print(who)


def resume(root, minutes, *whos):
    """After an outage: stop the clocks at `minutes` and leave each folder a record of its own trials and bodies for a fresh mind."""
    rows = [json.loads(x) for x in (root / "private" / "trials.jsonl").read_text().splitlines()]
    for who in whos:
        d = root / "minds" / who / "history"
        d.mkdir()
        (root / "private" / f"{who}.start").unlink()
        (root / "private" / f"{who}.spent").write_text(minutes)
        sent = sorted(p for p in (root / "private" / "sent").glob(f"{who}-*"))
        first = [int(p.name.split("-")[1]) for p in sent]
        for p, n in zip(sent, first):
            shutil.copytree(p, d / f"body-from-trial-{n:02d}", ignore=shutil.ignore_patterns("nets", "__pycache__"))
        with (d / "results.txt").open("w") as fh:
            for r in sorted((r for r in rows if r["who"] == who), key=lambda r: r["n"]):
                fh.write(f"trial {r['n']:02d} body-from-trial-{max(n for n in first if n <= r['n']):02d} {r['family']}:{r['seed']} score {r['score']:.3f} "
                         f"falls {r['guards']['falls']:.0f} stood at {r['guards']['stand_s']:.2f} s\n")
        shutil.copy(HERE.parent / "CONTINUE.md", root / "minds" / who)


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
            got = loop.trial(SPEC, body, family, seed, kept)
            shutil.rmtree(body)
            gz, end = Path(f"{kept}.gz"), {}
            if gz.exists():
                text = loop.gzip.open(gz, "rt").read()
                (self.root / "minds" / who / "logs" / name).write_text(text)
                end = json.loads(text.splitlines()[-1]).get("result", {}) if text else {}
        row = dict(got, who=who, n=n, minute=round(self.minutes(who), 1), sha=loop.digest_of(sent)[:16])
        with self.lock, (self.root / "private" / "trials.jsonl").open("a") as fh:
            fh.write(json.dumps(row) + "\n")
        out = f"{n:02d} {family}:{seed} score {got['score']:.3f} falls {got['guards']['falls']:.0f}"
        if end:
            out += f" stood at {got['guards']['stand_s']:.2f} s effort {got['guards']['effort']:.4f} log logs/{name}"
        return out + (f" ERROR {got['error'][-300:]}" if "error" in got else "")

    def answer(self, who, do):
        if not record(self.root, who).exists():
            yield "unknown folder"
            return
        if self.minutes(who) is None:           # the clock starts with a mind's first call, so waiting for a free slot costs nobody time
            spent = self.root / "private" / f"{who}.spent"          # minutes used before an interruption that was not the mind's fault
            loop.create(self.root / "private" / f"{who}.start", str(time.time() - 60 * float(spent.read_text() if spent.exists() else 0)))
        gone = self.minutes(who)
        d = self.root / "minds" / who
        if do[0] == "run":
            if gone >= MINUTES:
                yield "time is up: body/ as it was at 60 minutes is your entry"
                return
            try:
                want = [(f, int(s)) for f, s in (x.split(":") for x in do[1:])]
                assert want and all(f in SPEC["families"] and 0 <= s < SEED_LIMIT for f, s in want)
            except (ValueError, AssertionError):
                yield f"use: run FAMILY:SEED ... with families {', '.join(SPEC['families'])} and seeds 0 to {SEED_LIMIT - 1}"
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
                r = subprocess.run([sys.executable, "-c", CHECK, str(tmp), ROBOT], capture_output=True, text=True, timeout=60)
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

    ThreadingHTTPServer(("127.0.0.1", 8613), Handler).serve_forever()


if __name__ == "__main__":
    what, root = sys.argv[1], Path(sys.argv[2]).resolve()
    (root / "private").mkdir(parents=True, exist_ok=True)
    {"serve": serve, "new": new, "resume": resume, "finish": finish}[what](root, *sys.argv[3:])
