"""Layer 0 whole-body mass model: horizontal CoM offset from the pelvis (Astra's fit), shared by step_catch and the arm servo."""
import math


def mass_offset(q, body, axes):
    """World-frame horizontal offset of the whole-body CoM from the pelvis (Astra's fit to subtree CoM in random poses)."""
    sin, cos = math.sin, math.cos
    wy, wr, wp = q[12:15]
    cy, sy, cr, sr, cp, sp = cos(wy), sin(wy), cos(wr), sin(wr), cos(wp), sin(wp)
    ex = -sin(q[15]) * cos(q[16]) - sin(q[22]) * cos(q[23])
    ey = sin(q[16]) + sin(q[23])
    ez = -cos(q[15]) * cos(q[16]) - cos(q[22]) * cos(q[23])
    kx = -sin(q[0]) - sin(q[6])
    ky = sin(q[1]) + sin(q[7])
    kz = -cos(q[0]) - cos(q[6])
    p = body["pelvis_pos"]
    x, y, z = axes
    off = []
    for j in (0, 1):
        tx, ty = cy * x[j] + sy * y[j], cy * y[j] - sy * x[j]
        tz, ty = cr * z[j] - sr * ty, cr * ty + sr * z[j]
        ux, uz = cp * tx - sp * tz, sp * tx + cp * tz
        off.append(0.008550 * x[j] - 0.026699 * z[j] - 0.000792 * tx + 0.007589 * tz + 0.000716 * ux + 0.080612 * uz
                   + 0.045235 * (body["l_hand"][j] + body["r_hand"][j] - 2 * p[j])
                   + 0.006275 * (ex * ux + ey * ty + ez * uz)
                   + 0.026813 * (kx * x[j] + ky * y[j] + kz * z[j])
                   + 0.044210 * (body["l_foot"][j] + body["r_foot"][j] - 2 * p[j]))
    return off
