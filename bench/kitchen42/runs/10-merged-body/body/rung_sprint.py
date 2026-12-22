"""L2 track rung: turns the referee's phase into pose goals for the shared transit rung - line up, sprint through, stop, come back."""
import math

START_BACK = 2.36        # m behind the start line to line up (run-up)
SQUARE = (0.10, 0.20)    # launch only when facing down the lane (rad) and near its middle (m)
PAST = 6.0               # m past the finish: the point run towards, never reached at speed
SPRINT, JOG = 9.0, 3.0      # m/s asked for (above any training: the gait caps it at its own vmax); pace None = the stepping walker


class SprintRung:
    def __init__(self, robot, nav_bus):
        self.bus, self.k, self.phase = nav_bus, 0, None

    def attach_derived(self, state, d, loop=None):
        sp = (state.get("task") or {}).get("sprint")
        d.setdefault("task_fell", False)
        if not sp:
            return
        self.bus["loop"] = loop
        if d["z"] < 0.48 or d["upright"] < 0.65:
            self.bus.update(goal_key=None, goal=None, route=[], wp_idx=0, pace=None, through=False)
            self.phase = None
            return
        phase = {"armed": "sprint", "running": "sprint", "stopping": "stop"}.get(sp["state"], "line_up")
        fx, fy = d["axes"][0][:2]
        if sp["state"] == "armed" and self.phase != "sprint" and not (abs(math.atan2(fy, fx)) < SQUARE[0] and abs(d["py"]) < SQUARE[1]):
            phase = "line_up"
        if phase != self.phase:
            self.phase, self.k = phase, self.k + 1
            x, y = {"sprint": (sp["finish_x"] + PAST, 0.0), "stop": (d["px"] + 1.0, d["py"]), "line_up": (sp["start_x"] - START_BACK, 0.0)}[phase]
            self.bus.update(goal_key=f"{phase}:{self.k}", goal=(x, y, 0.0), route=[(x, y, 0.0)], wp_idx=0, yaw_tol=0.20, pos_tol=99.0 if phase == "stop" else 0.12,
                            pace=JOG if phase == "line_up" else SPRINT, through=phase == "sprint", halt=phase == "stop")

    def on_handoff(self, active_id, q_cmd, state):
        pass

    def propose(self, state, q_cmd):
        return {}
