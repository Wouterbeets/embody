"""Layer 1 safety floor: damp an invalid state, otherwise hold softly when nothing else has a better idea (500 Hz)."""
from prim_damp import safe_damp_act, soft_hold_act


class SafeRung:
    def __init__(self, robot):
        self.robot = robot

    def on_handoff(self, active_id, q_cmd, state):
        pass

    def propose(self, state, q_cmd):
        ok = bool(state["body"].get("valid", True))
        name, act, want = ("safe_hold", soft_hold_act(self.robot, q_cmd), 0.001) if ok else ("safe_damp", safe_damp_act(self.robot, state["motors"]["q"]), 1.0)
        return {name: {"act": act, "expect": {"body.valid": True}, "within": 10 if ok else 1, "maintain": True, "allow_unbet": True, "want": want, "channel": "rung" if ok else "", "skill": name}}
