"""The kitchen on paper: no physics, only how long each job took the real robot and how often it failed (outings.json, from the receipts). Minutes of planning practice in seconds.

    python paper.py REQUESTS.json OUT [--draw N] [--only name,name] [--letter 1|2]     # one thread per request: OUT/<a name that says nothing>/letter-N.md out, plan-N.json in, receipt.json at the end
"""
import argparse
import hashlib
import json
import random
import threading
from pathlib import Path

import mind

HERE = Path(__file__).resolve().parent
OUTINGS = json.loads((HERE / "outings.json").read_text())        # {job: {"first": [[done, seconds], ...], "again": [...]}}
WALK, SHOT, MISS, BUDGET = 8., 8.9, .03, 90.


class Kitchen:
    def __init__(self, name, ask, out, seed, letter):
        self.version, self.since = letter, {}
        self.name, self.ask, self.out, self.rng = name, ask, out, random.Random(f"{name}/{seed}")
        self.t, self.now, self.log, self.steps, self.words, self.diary, self.told = 1.2, {"CloseDrawer"}, [], [], [], [], []
        self.made = self.shots = self.n = 0
        self.tried, self.speech = set(), [tuple(x) for x in ask["said"]]
        out.mkdir(parents=True, exist_ok=True)

    def tell(self, what, **k):
        e = dict(what=what, tick=round(self.t * 500), **k); self.steps.append(e); self.diary.append(e)

    def wake(self, why):
        """Returns the new plan. The kitchen stands still meanwhile, as the simulator does."""
        self.n += 1
        (self.out / f"letter-{self.n}.md").write_text(mind.letter(self.n, self.told, why, self.t, self.ask["cap"], self.made, self.shots, [j for j in mind.REPERTOIRE if j in self.now] if self.version == 1 else {j: self.since.get(j, 0) for j in mind.REPERTOIRE if j in self.now}, self.diary, self.version))
        f = self.out / f"plan-{self.n}.json"
        got = mind.answer(f)
        self.words.append(dict(tick=round(self.t * 500), why=why, say=got.get("say", ""), steps=got["steps"]))
        self.t += .6
        return [dict(s) for s in got["steps"]]

    def hear(self):
        self.told.append(self.speech.pop(0)); return "you have just been spoken to"

    def set(self, job):
        held = {e.get("held") for e in self.log}
        if job not in held and not (job == "CloseDrawer" and "OpenDrawer" not in held): self.log.append(dict(tick=round(self.t * 500), held=job))
        self.now.add(job); self.since[job] = self.t; self.now -= {dict(OpenDrawer="CloseDrawer", CloseDrawer="OpenDrawer", OpenMicrowave="TurnOnMicrowave").get(job)}

    def go(self, dt):
        """Let time pass; False when someone speaks or the time is up before it has."""
        until = min(self.t + dt, self.speech[0][0] if self.speech else 1e9, self.ask["cap"])
        whole = until == self.t + dt; self.t = until; return whole

    def do(self, s):
        """One step -> 'done', 'failed' or None when it was cut off."""
        j = s["do"]
        if j == "Shoot":
            if not self.go(self.rng.uniform(.7, 1.3) * WALK): return None
            k = 0
            while k < s.get("n", 1):
                if not self.go(self.rng.uniform(.8, 1.2) * SHOT): return None
                self.shots += 1
                if self.rng.random() > MISS: k += 1; self.made += 1; self.log.append(dict(tick=round(self.t * 500), basket=self.made))
            return "done"
        if j not in OUTINGS and (j != "Wait" or self.version == 1): return "failed"             # no such skill
        if j == "Wait": return "done" if self.go(max(0., float(s.get("until", 0)) - self.t)) else None
        if j in self.now: return "done" if self.go(1.) else None
        pool = OUTINGS[j]["first"] + OUTINGS[j]["again"]
        ok, dt = self.rng.choice([x for x in pool if x[0]] if j in self.tried else pool)        # on paper a second try always works: this is about planning, not hands
        if j == "TurnOnMicrowave" and "OpenMicrowave" in self.now or j == "CloseDrawer" and "OpenDrawer" not in self.now: ok, dt = False, BUDGET
        self.tried.add(j)
        if not self.go(dt): return None
        if ok: self.set(j)
        return "done" if ok else "failed"

    def play(self):
        plan, t0 = self.wake(self.hear()), self.t
        while plan and self.t < self.ask["cap"]:
            s = plan.pop(0); t0 = self.t; self.tell("story.start", do=s["do"])
            got = self.do(s)
            if got is None:
                if self.t >= self.ask["cap"]: break
                plan = self.wake(self.hear()); continue
            again = got == "failed" and plan and not s.get("again")
            if again: plan.append({**s, "again": True})
            self.tell("story.step", do=s["do"], outcome="later" if again else got, took_s=round(self.t - t0, 1))
            if got == "failed": plan = self.wake(f"{s['do']} did not work")
            elif not plan: self.tell("story.end"); plan = self.wake("every step of the plan is done")
            if not plan and self.speech:                    # nothing to do, but the person is still around
                self.t = max(self.t, self.speech[0][0]); plan = self.wake(self.hear())
        r = dict(name=self.name, letter=self.version, reason="cap" if self.t >= self.ask["cap"] else "the mind is satisfied", sim_s=round(self.t, 1), baskets=self.made, shots=self.shots, now=sorted(self.now),
                 log=self.log, steps=self.steps, mind=self.words)
        (self.out / "receipt.json").write_text(json.dumps(r, indent=1))


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("requests"); ap.add_argument("out"); ap.add_argument("--draw", default="1"); ap.add_argument("--only"); ap.add_argument("--letter", type=int, default=2)
    a = ap.parse_args(); asked = json.loads(Path(a.requests).read_text())
    T = [threading.Thread(target=Kitchen(n, q, Path(a.out) / hashlib.sha256(f"{n}/{d}/{a.letter}".encode()).hexdigest()[:6], d, a.letter).play) for n, q in asked.items() if not a.only or n in a.only.split(",") for d in a.draw.split(",")]
    for t in T: t.start()
    for t in T: t.join()
