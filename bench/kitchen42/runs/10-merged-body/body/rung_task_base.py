"""Layer 2 base class for competing per-task manipulation strategies (500 Hz).

Zero hidden attempt counters and zero hidden misses:
- Each task registers multiple competing strategy IDs (distinct stances/plans).
- The active strategy is chosen directly by embody.Loop's live EWMA trust (want * trust).
- Each pass uses exact within = int((sum_dur + 0.45) * 500) and holds until resolution
  so Loop.observe() honestly records kept/missed and drives automatic L2 fallback!
"""
import json
import math
import os
from pathlib import Path

from prim_arm_ik import ArmServoPrim
from prim_frame import Frame, wrap
from prim_spec import DT
from rung_transit import plan_route


TOUCH = 0.075          # m, the fingertip this near to the anchor: from now on what moves is moved by the hand
FOLLOW = (0.12, 0.10)  # while the hand is on its way: largest correction believed (m), speed of the correction (m/s)
ORIGIN = Path(os.environ.get("SELF_HOME", "/state")) / "cortex" / "task_origin.json"


def task_origin(key, here):
    """Where this very task began: remembered on disk, because a servo restart in the middle of a task happens somewhere else."""
    try:
        old = json.loads(ORIGIN.read_text(encoding="utf-8"))
        if old["key"] == key:
            return Frame(*old["frame"])
    except (OSError, ValueError, KeyError, TypeError):
        pass
    try:
        ORIGIN.parent.mkdir(parents=True, exist_ok=True)
        tmp = ORIGIN.with_suffix(".tmp")
        tmp.write_text(json.dumps({"key": key, "frame": [here.x, here.y, here.z, here.yaw]}), encoding="utf-8")
        os.replace(tmp, ORIGIN)
    except OSError:
        pass
    return here


def task_note(**kw):
    """Add to / read from the memory of the running task (survives a servo restart like the origin does)."""
    try:
        old = json.loads(ORIGIN.read_text(encoding="utf-8"))
        if kw:
            old.update(kw)
            tmp = ORIGIN.with_suffix(".tmp")
            tmp.write_text(json.dumps(old), encoding="utf-8")
            os.replace(tmp, ORIGIN)
        return old
    except (OSError, ValueError):
        return {}


class TaskStrategyRung:
    """Reusable L2 coordinator for one or more RoboCasa tasks with competing strategy IDs."""

    def __init__(self, robot, nav_bus, strategies_by_task):
        self.robot = robot
        self.bus = nav_bus
        self.strategies_by_task = strategies_by_task  # {task_name: [strat_dict, ...]}
        self.servo = ArmServoPrim(robot)
        self.active_id = None
        self.active_strat = None
        self.cur_task = None
        self.cur_idx = -1
        self.last_wp = ""
        self.cooldown_ticks = 0
        self.pass_seq = 0
        # prep strategies (strat["prep"]) change the WORLD for a later strategy instead of advancing the task: their bet is
        # the observable hand passage (tip y >= prep.y_min during wp prep.label, then waypoints done) -> derived.prep_ok.
        self.blocked = {}          # strategy id -> walks to its stance that got nowhere (an open flap in the way): ranks it behind reachable ones
        self.ticks = 0
        self.prep_ok = False
        self.prep_reached = False
        self.prep_done_tick = {}
        self.touched = False       # the hand has reached the thing in this pass
        self.frame = None          # fixture frame the strategies are written in; None = world
        self.spawn = None          # where this task began: origin = pelvis, +y = the way the feet pointed

    def on_new_task(self, tname, d):
        """Hook: a new task began."""

    def aim(self, state, d):
        """Hook, every tick without a running pass: choose frame and strategies from what is perceived."""

    def steer(self, seen, d):
        """Eyes open: during the approach the frame, and with it every hand target, glides to where the thing is seen now. What moves before the
        hand is there is followed; what moves after the touch is the hand's own doing, and the skill counts on the old place."""
        side = self.servo.last_side
        self.touched = self.touched or math.dist(self.servo.last_ee, (0.0, 0.0, 0.0)) < TOUCH and self.servo.wp_idx > 0
        if seen is None or self.touched or side is None:
            return
        f = self.frame
        gap = math.dist((f.x, f.y, f.z), (seen.x, seen.y, seen.z))
        d["steer_gap"] = gap
        if gap > FOLLOW[0] or gap < 0.002 or abs(wrap(seen.yaw - f.yaw)) > 0.1:
            return
        k = min(1.0, FOLLOW[1] * DT / gap)
        self.frame = Frame(f.x + k * (seen.x - f.x), f.y + k * (seen.y - f.y), f.z + k * (seen.z - f.z), f.yaw)

    def _begin(self, state, tname, d):
        x_fwd, _, z_up = d["axes"]
        lying = d["upright"] < 0.5
        fx, fy = (-z_up[0], -z_up[1]) if lying else (x_fwd[0], x_fwd[1])   # supine: feet towards the fixture
        task = state["task"]
        self.spawn = task_origin([tname, int(task.get("idx", 0)), int(task.get("score", 0))], Frame.facing(d["px"], d["py"], 0.0, fx, fy))
        self.on_new_task(tname, d)

    def _pick_strategy(self, tname, loop):
        strats = self.strategies_by_task.get(tname)
        if not strats:
            return None
        if loop is None:
            return strats[0]
        tick = loop.stats.get("ticks", 0)
        strats = [s for s in strats if not s.get("prep")
                  or self.ticks - self.prep_done_tick.get(s["id"], -10**9) > int(s["prep"].get("rest_ticks", 45000))] or strats
        elig = [s for s in strats if not hasattr(loop, "_eligible") or loop._eligible(s["id"], tick)]
        pool = elig if elig else strats
        return max(pool, key=lambda s: s["want"] * loop.trust(s["id"]) * 0.5 ** self.blocked.get(s["id"], 0))

    def _publish_goal(self, strat, tidx, d):
        tx, ty, tyaw = self.frame.pose_out(strat["stance"]) if self.frame is not None else strat["stance"]
        gkey = f"{strat['id']}:{tidx}"
        if self.bus.get("goal_key") == gkey:
            return
        self.bus["goal_key"] = gkey
        self.bus["goal"] = (float(tx), float(ty), float(tyaw))
        self.bus["pos_tol"] = float(strat.get("pos_tol", 0.018))
        self.bus["yaw_tol"] = float(strat.get("yaw_tol", 0.045))
        self.bus["route"] = plan_route(d, tx, ty, tyaw)
        self.bus["wp_idx"] = 0

    def attach_derived(self, state, d, loop=None):
        task = state.get("task") or {}
        tname, tidx = task.get("name"), int(task.get("idx", 0))
        self.ticks += 1
        d["prep_ok"] = bool(self.prep_ok)
        # A fall in the middle of a pass is that strategy's MISS (bet key "fail"), not a void: cab1_sweep_w on a closed door fell
        # twice in a row live (r021) and stayed at trust .5 because the recovery rung's preemption voided the bet each time.
        if self.active_id is not None and (d["z"] < 0.55 or d["upright"] < 0.72):
            d["task_fell"] = True
        else:
            d.setdefault("task_fell", False)
        if tname not in self.strategies_by_task:
            if self.active_id is not None:
                self.active_id = self.active_strat = None
            return
        if self.cooldown_ticks > 0:
            self.cooldown_ticks -= 1
        if tname != self.cur_task or tidx != self.cur_idx:
            self.cur_task, self.cur_idx = tname, tidx
            self.active_id = self.active_strat = None
            self.cooldown_ticks = 0
            self.servo.reset(state["motors"]["q"])
            self.blocked = {}
            self._begin(state, tname, d)
        elif d["z"] < 0.48 or d["upright"] < 0.65:
            if self.active_id is not None:
                self.active_id = self.active_strat = None
                self.servo.reset(state["motors"]["q"])
            self.bus["goal_key"] = None
            self.bus["route"] = []
            self.bus["wp_idx"] = 0
            return

        if self.active_strat is None:
            self.aim(state, d)
            chosen = self._pick_strategy(tname, loop)
            if chosen is not None:
                self._publish_goal(chosen, tidx, d)
        d["ee_err"] = float(self.servo.last_ee_err)

    def on_result(self, res, q_cmd):
        rid = res.get("id")
        if rid in ("nav_walk", "nav_run") and not res.get("kept") and self.active_id is None and self.bus.get("goal_key"):
            sid = self.bus["goal_key"].rsplit(":", 1)[0]
            if any(s["id"] == sid for s in self.strategies_by_task.get(self.cur_task) or []):
                self.blocked[sid] = self.blocked.get(sid, 0) + 1
        if rid and rid == self.active_id and res.get("kept") and (self.active_strat or {}).get("prep"):
            # prep kept: the world is prepared; rest this prep and let the next tick pick the real task strategy.
            self.prep_done_tick[rid] = self.ticks
            self.active_id = self.active_strat = None
            self.prep_ok = self.prep_reached = False
            self.cooldown_ticks = 100
            self.servo.reset(q_cmd)
            self.bus["goal_key"] = None
            return
        if rid and rid == self.active_id:
            self.prep_ok = self.prep_reached = False
        if rid and rid == self.active_id and not res.get("kept"):
            # Honest L2 miss resolved by Loop! Clear active strategy so next tick picks fallback!
            self.active_id = None
            self.active_strat = None
            self.cooldown_ticks = 150
            self.servo.reset(q_cmd)
            self.bus["goal_key"] = None

    def on_handoff(self, active_id, q_cmd, state):
        strats = self.strategies_by_task.get(self.cur_task) or []
        by_id = {s["id"]: s for s in strats}
        if active_id in by_id:
            if active_id != self.active_id:
                self.active_id = active_id
                self.active_strat = by_id[active_id]
                self.blocked.pop(active_id, None)
                self.pass_seq += 1
                self.prep_ok = self.prep_reached = False
                self.touched = False
                self.servo.reset(q_cmd, self.active_strat["wps"])
        elif self.active_id is not None:
            self.active_id = self.active_strat = None
            self.servo.reset(q_cmd)

    def propose(self, state, q_cmd):
        task = state.get("task") or {}
        tname, tidx = task.get("name"), int(task.get("idx", 0))
        strats = self.strategies_by_task.get(tname)
        if not strats:
            return {}
        d = state["derived"]
        if d["z"] < 0.55 or d["upright"] < 0.72:
            return {}

        out = {}
        if self.active_strat is None:
            gkey = self.bus.get("goal_key") or ""
            strat = next((s for s in strats if gkey.startswith(s["id"] + ":")), strats[0])
            if not self.bus.get("aligned"):
                # Concurrent 10 Hz L2 goal slot (owns=('goal',), every=50) — never preempts 500 Hz body slot!
                out[f"goal_{tname}"] = {
                    "act": {"goal": gkey, "stance": list(self.bus["goal"] or strat["stance"])},
                    "expect": {"derived.step_aligned": True},
                    "within": 15000,
                    "maintain": False,
                    "want": 0.60,
                    "channel": "goal",
                    "owns": ("goal",),
                    "every": 50,
                    "skill": f"goal_{tname}",
                    "attempt_id": f"goal:{gkey}",
                }
                return out
            if self.cooldown_ticks > 0:
                return out
            if d["z"] < 0.66 or d["upright"] < 0.90 or d["min_fn"] < 65.0:
                return out
            self.servo.reset(q_cmd, strat["wps"])
        else:
            strat = self.active_strat

        qc, kp, kd, _, lbl = self.servo.step(self.frame.local(state) if self.frame is not None else state)
        self.last_wp = lbl
        prep = strat.get("prep")
        if prep:
            if lbl == prep["label"] and self.servo.last_ee[1] >= float(prep["y_min"]):
                self.prep_reached = True
            if self.servo.done and self.prep_reached:
                self.prep_ok = True
        total_dur = sum(float(w["dur"]) + float(w.get("settle", (0.0, 0.0))[1]) + (1.4 if "feel" in w else 0.0) for w in strat["wps"])
        within = max(800, int((total_dur + 1.45) * 500))
        out[strat["id"]] = {
            "act": {"q": qc, "kp": kp, "kd": kd},
            "expect": {"derived.target_seen": True} if strat.get("look") else {"derived.prep_ok": True} if prep else {"task.idx": {">=": tidx + 1}},
            "within": within,
            "maintain": False,
            "want": float(strat["want"]),
            "channel": "rung",
            "owns": ("body",),
            "skill": tname,
            "attempt_id": f"{strat['id']}:{tidx}:{self.pass_seq}",
            "task_strategy": True,      # looking counts too: folded to a low trust it lost to idle standing and the body never looked again
            "fail": {"derived.task_fell": True},
        }
        return out
