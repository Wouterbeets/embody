#!/usr/bin/env python3
"""hh stdio adapter for bench/franka_kitchen. Physics, noise, scoring and the 0.5 s stale-command rule are the
ORIGINAL KitchenWorld, imported unchanged; the camera is off (retina_path=None).

Env: SEED, STEPS, MOTOR_NOISE=0/1, BLIND=0/1, LOCKSTEP=1/0, SUBJECTS=1/2, OUT_JSON, EMBODY (repo path)
  SUBJECTS=1  one line per tick, act = {"u":[9]} (null = no command, the original's hold-0.5s-then-zero rule applies)
  SUBJECTS=2  two lines per tick: subject "plan" (act {"plan": "..."} is only stored and echoed) then subject "arm" (act {"u":[9]})
State = original state_dict() plus flat keys computed from it alone (hh `expect` can only compare top-level keys):
  done_<task>, moved_<task> (dist fell by > 0.02 since tick 0), stalled (all |dq|<0.03 for 10 ticks), plan, plan_age.
"""
import json, os, sys, time, threading, queue
sys.path.insert(0, os.environ.get("EMBODY", "/home/user/embody") + "/bench/franka_kitchen")
import numpy as np
from world import KitchenWorld, ALL_TASKS, DT  # noqa: E402  (sys.path[0] is the bench, not this file)

E = os.environ.get
key = lambda t: t.replace(" ", "_")


class Adapter:
    def __init__(self, seed=1, steps=280, noise=False, blind=False):
        self.w = KitchenWorld(seed, 0, noise, blind, None, "", 480, 360, 1.0)
        self.steps, self.plan, self.plan_t = steps, None, 0
        self.d0 = self.w.state_dict()["task"]["dists"]
        self.still = self.nulls = self.stale = 0
        self.trace, self.done_step = [], {}

    def now(self):
        return 1000.0 + self.w.t * DT

    def state(self, subject=None):
        s = self.w.state_dict()
        for t in ALL_TASKS:
            s["done_" + key(t)] = t in s["task"]["done"]
            s["moved_" + key(t)] = self.d0[t] - s["task"]["dists"][t] > 0.02
        s["stalled"] = self.still >= 10
        s["plan"], s["plan_age"] = self.plan, self.w.t - self.plan_t
        if subject:
            s = {"subject": subject, **s}
        return s

    def act(self, a, now=None):
        if a is None:
            self.nulls += 1
        elif "plan" in a and "u" not in a:
            self.plan, self.plan_t = a["plan"], self.w.t
        else:
            if "plan" in a and a["plan"] != self.plan:
                self.plan, self.plan_t = a["plan"], self.w.t
            self.w.apply_action(a, self.now() if now is None else now)

    def tick(self, now=None):
        now = self.now() if now is None else now
        self.stale += (now - self.w.last_cmd_wall) > 0.50
        self.w.step(now)
        self.still = self.still + 1 if np.abs(self.w.obs["observation"][9:18]).max() < 0.03 else 0
        for t in self.w.completed_now:
            self.done_step.setdefault(t, self.w.t)

    def summary(self):
        return {**self.w.summary(), "done_step": self.done_step, "null_acts": self.nulls, "stale_ticks": self.stale}


def main():
    a = Adapter(int(E("SEED", "1")), int(E("STEPS", "280")), E("MOTOR_NOISE", "0") == "1", E("BLIND", "0") == "1")
    two = E("SUBJECTS", "1") == "2"
    subs = ["plan", "arm"] if two else [None]
    say = lambda s: print(json.dumps(s, separators=(",", ":")), flush=True)
    lat = []
    if E("LOCKSTEP", "1") == "1":
        while a.w.t < a.steps:
            for sub in subs:
                t0 = time.perf_counter()
                say(a.state(sub))
                line = sys.stdin.readline()
                if not line:
                    break
                lat.append(time.perf_counter() - t0)
                a.act(json.loads(line))
            else:
                a.tick()
                continue
            break
        for sub in subs:  # last observation, so the final bets get judged
            say(a.state(sub)); sys.stdin.readline()
    else:  # wall clock: the world never waits; like the original it pushes every tick and drops when the pipe is full
        os.set_blocking(1, False)
        acts = queue.Queue()
        threading.Thread(target=lambda: [acts.put((time.monotonic(), l)) for l in sys.stdin], daemon=True).start()
        sent, dropped, nxt, a.fresh = [], 0, time.monotonic(), []
        time.sleep(float(E("WARMUP", "0")))
        buf = b""
        while a.w.t < a.steps:
            while not acts.empty():
                at, line = acts.get()
                if sent:
                    st, sat = sent.pop(0); lat.append(at - sat); a.fresh.append(a.w.t - st)
                a.act(json.loads(line), at)
            a.tick(time.monotonic())
            for sub in subs:
                if buf:
                    try: buf = buf[os.write(1, buf):]
                    except BlockingIOError: pass
                if buf: dropped += 1; continue
                buf = (json.dumps(a.state(sub), separators=(",", ":")) + "\n").encode()
                sent.append((a.w.t, time.monotonic()))
                try: buf = buf[os.write(1, buf):]
                except BlockingIOError: pass
            nxt = max(time.monotonic(), nxt + DT)
            time.sleep(max(0, nxt - time.monotonic()))
    out = a.summary()
    if lat:
        out["act_ms_p50"], out["act_ms_p99"] = [round(1000 * float(np.percentile(lat, p)), 2) for p in (50, 99)]
    if E("LOCKSTEP", "1") != "1":
        out.update(dropped=dropped, acts_got=len(lat), act_age_ticks_max=max(a.fresh, default=None),
                   fresh_act_pct=round(100 * sum(f <= 1 for f in a.fresh) / max(1, a.w.t * len(subs)), 1))
    txt = json.dumps(out)
    if E("OUT_JSON"):
        open(E("OUT_JSON"), "w").write(txt)
    print("SUMMARY " + txt, file=sys.stderr, flush=True)
    os._exit(0)


if __name__ == "__main__":
    main()
