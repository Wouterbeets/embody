"""Layer 2 base class for competing per-task manipulation strategies (500 Hz).

Zero hidden attempt counters and zero hidden misses:
- Each task registers multiple competing strategy IDs (distinct stances/plans).
- The active strategy is chosen directly by embody.Loop's live EWMA trust (want * trust).
- Each pass uses exact within = int((sum_dur + 0.45) * 500) and holds until resolution
  so Loop.observe() honestly records kept/missed and drives automatic L2 fallback!
"""
from prim_arm_ik import ArmServoPrim
from rung_corridor import plan_corridor_route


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

    def _pick_strategy(self, tname, loop):
        strats = self.strategies_by_task.get(tname)
        if not strats:
            return None
        if loop is None:
            return strats[0]
        tick = loop.stats.get("ticks", 0)
        elig = [s for s in strats if not hasattr(loop, "_eligible") or loop._eligible(s["id"], tick)]
        pool = elig if elig else strats
        return max(pool, key=lambda s: s["want"] * loop.trust(s["id"]))

    def _publish_goal(self, strat, tidx, d):
        tx, ty, tyaw = strat["stance"]
        gkey = f"{strat['id']}:{tidx}"
        if self.bus.get("goal_key") == gkey:
            return
        self.bus["goal_key"] = gkey
        self.bus["goal"] = (float(tx), float(ty), float(tyaw))
        self.bus["pos_tol"] = float(strat.get("pos_tol", 0.018))
        self.bus["yaw_tol"] = float(strat.get("yaw_tol", 0.045))
        self.bus["route"] = plan_corridor_route(d["px"], d["py"], tx, ty, tyaw)
        self.bus["wp_idx"] = 0

    def attach_derived(self, state, d, loop=None):
        task = state.get("task") or {}
        tname, tidx = task.get("name"), int(task.get("idx", 0))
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
        elif d["z"] < 0.48 or d["upright"] < 0.65:
            if self.active_id is not None:
                self.active_id = self.active_strat = None
                self.servo.reset(state["motors"]["q"])
            self.bus["goal_key"] = None
            self.bus["route"] = []
            self.bus["wp_idx"] = 0
            return

        if self.active_strat is None:
            chosen = self._pick_strategy(tname, loop)
            if chosen is not None:
                self._publish_goal(chosen, tidx, d)
        d["ee_err"] = float(self.servo.last_ee_err)

    def on_result(self, res, q_cmd):
        rid = res.get("id")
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
                self.pass_seq += 1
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
                    "act": {"goal": gkey, "stance": list(strat["stance"])},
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

        qc, kp, kd, _, lbl = self.servo.step(state)
        self.last_wp = lbl
        total_dur = sum(float(w["dur"]) for w in strat["wps"])
        within = max(800, int((total_dur + 1.45) * 500))
        out[strat["id"]] = {
            "act": {"q": qc, "kp": kp, "kd": kd},
            "expect": {"task.idx": {">=": tidx + 1}},
            "within": within,
            "maintain": False,
            "want": float(strat["want"]),
            "channel": "rung",
            "owns": ("body",),
            "skill": tname,
            "attempt_id": f"{strat['id']}:{tidx}:{self.pass_seq}",
        }
        return out
