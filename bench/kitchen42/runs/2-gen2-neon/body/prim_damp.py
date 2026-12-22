"""Layer 0 atomic safe-damping and joint-hold primitive (500 Hz)."""


def safe_damp_act(robot, q_now):
    """Low-stiffness damped hold at current joint positions."""
    return {"q": list(q_now), "kp": robot.kp_damp, "kd": robot.kd_damp}


def soft_hold_act(robot, q_cmd):
    """Gentle flat-floor posture hold."""
    return {"q": list(q_cmd), "kp": robot.kp_flat, "kd": robot.kd_flat}
