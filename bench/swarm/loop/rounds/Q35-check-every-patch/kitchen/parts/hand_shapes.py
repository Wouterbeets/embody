"""Finger shapes, finger commands, and the points of the hand that touch things.

Contract
  Inputs   Hand.command(side, shape, aperture, q, out_q, out_kp, out_kd, stiff): shape by name, aperture 0 (closed as listed) to 1 (all joints at 0).
  Outputs  Fills the seven finger entries of the three output lists and returns the largest joint error (rad). tool_offset(name, side): a contact point (m).
  When     Twice per tick, once per hand, from `hand_command.py`.
  Failure  none here; closed fingers are judged in `hand_steps.py`, which compares them with the shape 'clamp'.
  Used by  skills.json names shapes (`hand`) and contact points (`tool`).
  Numbers  SHAPES (rad, left hand), KP, KD, LEASH (rad the command may lead the finger), TOOLS (m, wrist-yaw frame, left hand).
"""
from hand_joints import HAND, SIGN


class Hand:
    """Mirrored compliant hand. Shapes are closing angles for the left hand; the right hand is the exact negative."""
    #            thumb0 thumb1 thumb2  mid0  mid1  idx0  idx1
    SHAPES = {
        'open':   (0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0),
        'tucked': (0.0, 0.9, 1.2, -0.15, -0.25, -0.15, -0.25),
        'flat':   (0.0, 0.9, 1.2, 0.0, 0.0, 0.0, 0.0),
        'hook':   (0.0, -0.6, 0.0, -0.15, -1.45, -0.15, -1.45),
        'point':  (0.0, 0.9, 1.4, -1.2, -1.5, 0.0, -0.08),
        'cage':   (0.0, -0.5, 0.1, -0.35, -0.60, -0.35, -0.60),
        'claw':   (0.0, -0.45, 0.2, -0.05, -0.30, -0.05, -0.30),
        'clamp':  (0.0, 0.55, 0.6, -0.60, -0.70, -0.60, -0.70),
        'pinch':  (0.0, 0.7, 0.8, -0.80, -0.90, -0.80, -0.90),     # shuts past the thinnest bar, so it still squeezes one of 6 mm
        'power':  (0.0, 0.7, 0.9, -1.2, -1.5, -1.2, -1.5),
    }
    KP, KD, LEASH = 6.0, 0.25, 0.35

    @classmethod
    def command(cls, side, shape, aperture, q, out_q, out_kp, out_kd, stiff=1.0):
        """Position command leashed to the measured finger: torque can never exceed KP*stiff*LEASH."""
        s, tgt = SIGN[side], cls.SHAPES[shape]
        worst = 0.0
        for j, v in zip(HAND[side], tgt):
            want = s * v * (1.0 - aperture)
            err = want - q[j]
            worst = max(worst, abs(err))
            out_q[j] = q[j] + max(-cls.LEASH, min(cls.LEASH, err))
            out_kp[j], out_kd[j] = cls.KP * stiff, cls.KD
        return worst


TOOLS = {   # contact points in the wrist-yaw frame, left hand (mirror flips y)
    'tip': (0.200, 0.005, 0.0), 'index': (0.205, 0.005, 0.0285), 'palm': (0.110, -0.02, 0.0),
    'hook': (0.150, -0.020, 0.0), 'knuckle': (0.165, 0.005, 0.0), 'middle': (0.205, 0.005, -0.0285), 'pinch': (0.165, -0.030, 0.0),
}


def tool_offset(name, side):
    x, y, z = TOOLS[name]
    return (x, y * SIGN[side], z)
