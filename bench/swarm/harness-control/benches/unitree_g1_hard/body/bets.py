"""What the balance reflex stakes on each act."""


def expectation(kind, state, obs, trim):
    t = state["t"]
    clock = {"t": t + 1}
    if kind == "clock":
        return {"expect": clock}
    if kind == "min":  # the next line or any later one: skipped ticks are not misses (needs ranges)
        return {"expect": {"t": {"min": t + 1}}}
    if kind == "seq":  # the next line, whichever tick it carries (needs the adapter's SEQ=1)
        return {"expect": {"n": state["n"] + 1}}
    if kind == "status":  # honest: still upright next tick (flat packets only: expect sees top-level keys)
        up = state.get("status") == "ok"
        return {"expect": {**clock, "status": "ok"} if up else clock}
    if kind == "status50":  # honest at a useful horizon: upright 100 ms from now
        up = state.get("status") == "ok"
        return {"expect": {"t": t + 50, "status": "ok"}, "within": 50} if up else {"expect": clock}
    if kind == "pitch_exact":  # honest one-step prediction, but expect only knows equality
        if state.get("status") != "ok":
            return {"expect": clock}
        r, p, y = state["rpy"]
        wx, wy, wz = state["gyro"]
        return {"expect": {**clock, "rpy": [round(r + wx * 0.002, 4), round(p + wy * 0.002, 4), round(y + wz * 0.002, 4)]}}
    if kind == "hold50":  # needs `hold` and `steer`: upright on each of the next 50 ticks, acting on all of them
        up = state.get("status") == "ok"
        return {"expect": {"status": "ok"}, "within": 50, "hold": True, "steer": True} if up else {"expect": clock}
    if kind == "pitch":  # needs ranges and dotted paths: gyro-predicted tilt next tick, in whichever schema is live
        a, g, s = ("rpy", "gyro", "status") if "rpy" in state else ("telemetry.imu.euler", "telemetry.imu.omega", "telemetry.state")
        if obs["status"] != "ok":
            return {"expect": clock}
        r, p, _ = obs["rpy"]
        wx, wy, _ = obs["gyro"]
        tol = 0.03  # sensor noise sd is about 0.006 for a difference of two readings
        return {"expect": {**clock, f"{a}.0": {"min": r + wx * .002 - tol, "max": r + wx * .002 + tol},
                           f"{a}.1": {"min": p + wy * .002 - tol, "max": p + wy * .002 + tol}}}
    raise ValueError(kind)
