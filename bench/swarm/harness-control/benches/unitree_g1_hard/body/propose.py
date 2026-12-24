"""29-DOF G1 squat/balance reflex: embody's two residents (tune, motor) in one propose() body.

control.py    the bench's own functions: G1EvoSlot (online motor/IMU tuner), compute_torques, decode_state
config.json   {"use_evo", "bet", "undecodable", "resume"}
mapping.json  null, or {status,rpy,gyro,vel,com_rel,q,dq -> dot path from the packet root} for a nested packet
"""
import json
from pathlib import Path

from bets import expectation
from control import G1EvoSlot, N_MOTORS, NOMINAL_TRIM, compute_torques, decode_state, resolve_tune

HERE = Path(__file__).resolve().parent
CFG = json.loads((HERE / "config.json").read_text())
MAPPING = json.loads((HERE / "mapping.json").read_text())
evo = G1EvoSlot() if CFG["use_evo"] else None
first = True


def resume(trim):
    """A swap starts a new process, so take the tuner's last estimate back from the trim the world echoes."""
    evo.bias = list(trim[:2])
    evo.gain_hat = [1.0 / x for x in trim[2:2 + N_MOTORS]]
    evo.offset_hat = list(trim[2 + N_MOTORS:2 + 2 * N_MOTORS])
    evo.stic_hat = list(trim[2 + 2 * N_MOTORS:])


def propose(state):
    global first
    t = state["t"]
    if first and evo and CFG["resume"]:
        old = (state.get("echo") or {}).get("trim")
        if isinstance(old, list) and len(old) == len(NOMINAL_TRIM):
            resume(old)
    first = False
    ver, trim = resolve_tune(t, evo.step(t, state) if evo else None)
    try:
        obs, fw2 = decode_state(state, MAPPING)
    except Exception:
        obs, fw2 = None, False
    if obs is None:
        if CFG["undecodable"] == "empty":
            return {}  # no idea what this packet means: offer no bet, which wakes the mind
        act = {"origin": t, "u": [0.0] * N_MOTORS, "version": 0, "trim": trim if CFG["resume"] else NOMINAL_TRIM, "fw2": False}
        expect = {"t": t + 1}
        if CFG["undecodable"] == "limp":  # stay limp but keep acting; bet on the old schema, so the wake is a miss
            expect["fw"] = 1
        return {"limp": {"act": act, "expect": expect}}
    act = {"origin": t, "u": compute_torques(obs, trim), "version": ver, "trim": trim, "fw2": fw2}
    return {"balance": {"act": act, **expectation(CFG["bet"], state, obs, trim)}}
