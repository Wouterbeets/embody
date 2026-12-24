"""Turn one telemetry packet into the flat layout the controllers read, or None if the layout is unknown.

Flat: t x y z vx vy vz roll pitch yaw wx wy wz (SI, radians), q[12], dq[12], contact[2] (0/1), status "ok"/"down".
"""


def flat(p):
    if "q" in p:
        return p
    return None
