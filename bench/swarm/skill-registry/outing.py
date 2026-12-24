"""One outing: somebody asks for something, the robot sets off, gets the skill on the way, and tests it on arrival.

Arms: `lean` starts with walking only and fetches what it needs. `full` has every skill that fits installed from the start and uses the same
picker. `bets` has them all too, but nobody interprets the request: the harness's loop bets on whatever is on offer.

Clock: picking, download, bench, gate and loading are really done and really timed, and the skill only counts as there after that much
simulated time. Downloads are charged as a 10 Mbit/s link with 50 ms per file."""
import importlib.util
import math
import shutil
import sys
import tempfile
import time
from pathlib import Path

import numpy as np

import install
from lean import TICK, Body, load
from picker import RULE, Meaning, Words, cards, misfit, shortlist

sys.path.insert(0, str(install.HH))
from hh.embody import Loop, holds

FALLEN = "I have fallen over and I am lying on the ground."      # what the body asks the registry for when it is down
MISSES, LIMIT, STAND = 3, 150.0, 60                               # misses in a row before a skill is taken out; s; ticks of standing before a try
TOOLS = {}


def picker(kind="meaning"):
    if kind not in TOOLS:
        TOOLS[kind] = {"meaning": Meaning, "words": Words}[kind](cards())
    return TOOLS[kind]


class Over(Exception):
    pass


class Outing:
    def __init__(self, seed, request, place="ball", arm="lean", shove=False, swap=None, extra=None, mind=None, truth=None):
        """mind: {"skill", "check", "s"} decided by a mind for this request in `s` seconds; skill None fetches nothing. The check belongs to the
        request: a skill that wins its own bet and fails the check did something else, and is set aside. truth: the sense that says whether
        the person got what they wanted; for the score only.
        swap: {card: {file: path}} broken packages. extra: cards put on top of the list, for those trials."""
        self.b, self.arm, self.request, self.swap = Body(seed, place), arm, request, swap or {}
        self.index = {**cards(), **(extra or {})}
        self.top = list(extra or {})
        self.tmp = Path(tempfile.mkdtemp(prefix="outing-"))
        self.dir = install.new_body(self.tmp)
        self.loop, self.skills, self.jobs, self.busy_until = Loop(), {}, {}, 0
        self.aside, self.misses, self.removed, self.log, self.wait, self.lying, self.rising = [], {}, [], [], 0, 0, False
        self.shove = int(self.b.rng.integers(120, 250)) if shove else None
        self.act_ms, self.mind, self.check, self.truth = [], mind, (mind or {}).get("check"), truth or {"ball": "goal", "track": "line"}[place]
        if arm != "lean":
            for n, c in self.index.items():
                if c["files"] and not misfit(c):
                    assert install.add(self.dir, n, c)["ok"], n
                    self.adopt(n)

    # ---- the registry
    def pick(self, text):
        t0 = time.monotonic()
        usable, passed = shortlist(picker().rank(text), self.index, RULE["meaning"])
        return usable, passed, time.monotonic() - t0

    def order(self, name, spent=0.0):
        """Install `name` in the background. It is there once the time it really took has passed on the robot's clock."""
        if name in self.skills or name in self.jobs:
            return
        t0 = time.monotonic()
        out = install.add(self.dir, name, self.index[name], swap=self.swap.get(name))
        took = time.monotonic() - t0 + spent + sum(install.TRIP + f["bytes"] / install.RATE for f in self.index[name]["files"])
        self.busy_until = max(self.busy_until, self.b.t) + math.ceil(took / TICK)
        self.jobs[name] = self.busy_until, out
        self.note("ordered", skill=name, takes_s=round(took, 2))

    def adopt(self, name):
        t0 = time.perf_counter()
        here = self.dir / "skills" / name
        self.skills[name] = load(here, name).Skill(here, self.b)
        spec = importlib.util.spec_from_file_location("live_propose", self.dir / "propose.py")
        self.table = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.table)
        return time.perf_counter() - t0

    def drop(self, name, why):
        self.note("removed", skill=name, why=why)
        install.remove(self.dir, name)
        del self.skills[name]
        self.removed.append(name)
        spec = importlib.util.spec_from_file_location("live_propose", self.dir / "propose.py")
        self.table = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.table)

    def note(self, what, **kw):
        self.log.append({"t": round(self.b.t * TICK, 2), "what": what, **kw})

    # ---- time
    def step(self, q):
        b = self.b
        if self.shove is not None and self.shove <= b.t < self.shove + 15:
            a = self.shove_dir = getattr(self, "shove_dir", b.rng.uniform(0, 2 * np.pi))
            b.d.xfrc_applied[b.r.pelvis, :2] = 450 * np.cos(a), 450 * np.sin(a)
        else:
            b.d.xfrc_applied[b.r.pelvis] = 0
        b.step(q)
        self.lying += not b.up()
        for n, (when, out) in list(self.jobs.items()):
            if b.t >= when:
                del self.jobs[n]
                if out["ok"]:
                    out["load_s"] = self.adopt(n)
                    self.note("installed", **{k: round(v, 3) if isinstance(v, float) else v for k, v in out.items()})
                else:
                    self.removed.append(n)
                    self.note("refused", **{k: v for k, v in out.items() if k in ("skill", "stage", "why")})
        if b.t * TICK > LIMIT:
            raise Over

    def stand(self, ticks=1):
        """Stand on the walking network. A fall is dealt with first, unless that is what we are doing."""
        for _ in range(ticks):
            if self.b.low >= 10 and not self.rising:
                self.rise()
            self.step(self.b.walk(0.0, 0.0))

    def follow(self, path):
        """Walk along `path()` until it says it has arrived; a fall on the way is dealt with first."""
        while True:
            if self.b.low >= 10:
                self.rise()
            q = path()
            if q is None:
                return
            self.step(q)

    def rise(self):
        """Down on the floor: the body itself asks for a skill."""
        self.note("fell")
        self.rising = True
        for _ in range(3):
            if "get-up" not in self.skills:
                for n in self.pick(FALLEN)[0] if "get-up" not in self.jobs else []:
                    self.order(n)
                    break
                while self.jobs and "get-up" not in self.skills:
                    self.step(self.b.last_q)
            if "get-up" not in self.skills:
                raise Over
            if self.play(["get-up"]):
                self.b.begin_walk()
                self.stand(25)
                if self.b.up():
                    self.note("up again")
                    self.rising = False
                    return
        raise Over

    def play(self, order, ready=False):
        """Bet once on one of the skills in `order` and drive with it until the bet is settled. True if it was kept, None if none is on
        offer. The loop takes the best odds; equal odds go to whoever comes first."""
        b = self.b
        table = lambda s: self.table.propose(s)
        offer = lambda s: {k: table(s)[k] for k in order if k in table(s)}
        self.loop.pending.clear()
        bet = self.loop.tick(b.facts(ready), offer)["bet"]
        if not bet:
            return None
        name = self.now = bet["act"]
        sk = self.skills[name]
        try:
            sk.begin()
            self.met = self.got = False
            while True:
                t0 = time.perf_counter()
                q = sk.act()
                self.act_ms.append(1e3 * (time.perf_counter() - t0))
                if not np.isfinite(q).all():
                    raise ValueError("not a number")
                self.step(q)
                sk.after()
                now = b.facts(True)
                self.met |= bool(self.check) and holds(now, self.check)
                self.got |= now[self.truth]
                r = self.loop.tick(now, lambda s: {})["result"]
                if r:
                    return r["kept"]
        except Over:
            raise
        except Exception as e:                      # the skill's own code broke while it had the robot
            self.note("crashed", skill=name, why=f"{type(e).__name__}: {e}")
            self.loop.pending.clear()
            self.misses[name] = MISSES
            return False

    # ---- the outing
    def run(self):
        b = self.b
        res = {"request": self.request, "arm": self.arm, "place": b.place}
        done, first, tries, reached, played = False, None, 0, None, []
        if self.mind:
            usable, passed, spent = [self.mind["skill"]] if self.mind["skill"] else [], {}, self.mind["s"]
        else:
            usable, passed, spent = self.pick(self.request)
        if self.top:
            usable = self.top + [u for u in usable if u not in self.top]
        if self.arm == "bets":
            usable = list(self.skills); b.rng.shuffle(usable)
        res["usable"], res["passed_over"] = list(usable), passed
        try:
            if usable and self.arm == "lean":
                self.order(usable[0], spent)
            self.follow(b.approach)
            reached = b.t
            self.stand(STAND)
            if not usable:
                self.stand(90)
            while usable:
                while self.jobs:
                    self.wait += 1
                    self.stand()
                usable = [u for u in usable if u not in self.removed]
                if not usable:
                    break
                if self.arm == "lean" and usable[0] not in self.skills:
                    self.order(usable[0])
                    continue
                b.start, b.goal = b.r.pos[0, :2].copy(), False
                ok = self.play(usable if self.arm == "bets" else usable[:1], ready=True)
                if ok is None:                          # nothing on offer: not on our feet at this moment
                    self.stand(25)
                    continue
                name, tries = self.now, tries + 1
                played.append(name)
                other = self.check and ok and not self.met              # it did what it promised, and that is not what was asked
                ok = self.met if self.check else ok
                self.note("try", skill=name, kept=bool(ok), got=self.got, **({"other": True} if other else {}))
                first = bool(ok) if first is None else first
                if ok:
                    done = True
                    break
                if other:
                    self.note("set aside", skill=name, why="won its own bet, failed the request's check")
                    usable.remove(name); self.aside.append(name)
                    if usable and usable[0] not in self.skills:
                        self.order(usable[0])
                self.misses[name] = self.misses.get(name, 0) + 1
                if self.misses[name] >= MISSES and not other:
                    self.drop(name, f"{MISSES} misses")
                    usable.remove(name)
                b.put_ball(False)
                while 0 < b.low < 10:
                    self.step(b.last_q)
                b.begin_walk()
                if b.place == "ball":
                    if usable:
                        self.follow(b.go_back)
                        self.follow(b.approach)
                        self.stand(10)
                        b.put_ball(True)
                        self.stand(STAND - 10)
                else:
                    self.stand(STAND * 2)
            if done:
                f = b.facts()
                res["asked"] = f[self.truth]      # what the person wanted, not what the skill bet on
                res["done_at_s"] = round(b.t * TICK, 2)
                res["after_arrival_s"] = round((b.t - reached) * TICK, 2)
                falls = b.falls
                if name == "sprint":
                    for n in range(100):
                        self.step(b.walk(max(0.0, 5 - n * 0.08), 0.0))
                else:
                    sk = self.skills[name]
                    for _ in range(100):
                        self.step(sk.act()); sk.after()
                res["fell_after"] = b.falls > falls or not b.up()
        except Over:
            self.note("gave up")
        finally:
            shutil.rmtree(self.tmp, ignore_errors=True)
        return {"asked": False, **res, "ok": done, "first_try": bool(first), "tries": tries, "played": played, "falls": b.falls, "lying_s": round(self.lying * TICK, 2), "waited_s": round(self.wait * TICK, 2),
                "installed": [x["skill"] for x in self.log if x["what"] == "installed"], "removed": self.removed, "aside": self.aside, "up": b.up(),
                "act_ms_p99": round(float(np.percentile(self.act_ms, 99)), 2) if self.act_ms else None, "end_s": round(b.t * TICK, 2), "log": self.log}


def go(job):
    t0 = time.time()
    seed, kw = job
    return {**Outing(seed, **{k: v for k, v in kw.items() if k != "tag"}).run(), "seed": seed, "tag": kw.get("tag"), "wall_s": round(time.time() - t0, 1)}


def many(jobs, out=None, cores=4):
    """Play (seed, options) jobs on a few cores; one JSON line each, so an interrupted run can be resumed."""
    import json
    import multiprocessing as mp
    import pitch
    pitch._library()
    done, rows = set(), []
    if out and Path(out).exists():
        rows = [json.loads(x) for x in Path(out).read_text().splitlines()]
        done = {r["key"] for r in rows}
    key = lambda j: json.dumps([j[0], {k: v for k, v in j[1].items() if k != "extra"}], sort_keys=True)
    todo = [j for j in jobs if key(j) not in done]
    with mp.get_context("spawn").Pool(cores) as pool:
        fh = open(out, "a") if out else None
        for r, k in zip(pool.imap(go, todo), map(key, todo)):
            r["key"] = k
            rows.append(r)
            if fh:
                fh.write(json.dumps(r) + "\n"); fh.flush()
    return rows
