"""L0: analytic waist/arm FK and Jacobian, CoM regression, and the standing leg pose (500 Hz, zero numpy)."""
import math

from l0_spec import (
    L_ELB, L_HIP_P, L_HIP_R, L_KNEE, L_SH_P, L_SH_R,
    R_ELB, R_HIP_P, R_HIP_R, R_KNEE, R_SH_P, R_SH_R,
    WAIST_P, WAIST_R, WAIST_Y, clamp, quat_to_axes,
)

L_ARM_IDXS = (15, 16, 17, 18, 19, 20, 21)
R_ARM_IDXS = (22, 23, 24, 25, 26, 27, 28)

COM_WX = (-0.06587, -0.08769, 0.00497, -0.02470, 0.00151, 0.10383, 0.00072, -0.03229, 0.00148, -0.00072, 0.01921, 0.0, 0.00032, 0.06640)
COM_WZ = (-0.00114, -0.00481, -0.08804, -0.00176, -0.02449, -0.00334, 0.10114, -0.00212, -0.03080, -0.01856, -0.00150, 0.00066, 0.00005, -0.01891)
COM_WY = (0.00038, 0.07908, -0.08085)
FOOT_CENTER_X = 0.035

WAIST_CHAIN = (
    (12, (0.0, 0.0, 0.0),          (1.0, 0.0, 0.0, 0.0), 2),
    (13, (-0.0039635, 0.0, 0.035), (1.0, 0.0, 0.0, 0.0), 0),
    (14, (0.0, 0.0, 0.019),        (1.0, 0.0, 0.0, 0.0), 1),
)
L_ARM_CHAIN = (
    (15, (0.0039563, 0.10022, 0.23778), (0.9902641396131312, 0.13920101962535997, 1.387220195578278e-05, -9.868681391343435e-05), 1),
    (16, (0.0, 0.038, -0.013831),       (0.9902682191424201, -0.13917203079821713, 0.0, 0.0), 0),
    (17, (0.0, 0.00624, -0.1032),       (1.0, 0.0, 0.0, 0.0), 2),
    (18, (0.015783, 0.0, -0.080518),    (1.0, 0.0, 0.0, 0.0), 1),
    (19, (0.1, 0.00188791, -0.01),      (1.0, 0.0, 0.0, 0.0), 0),
    (20, (0.038, 0.0, 0.0),             (1.0, 0.0, 0.0, 0.0), 1),
    (21, (0.046, 0.0, 0.0),             (1.0, 0.0, 0.0, 0.0), 2),
)
R_ARM_CHAIN = (
    (22, (0.0039563, -0.10021, 0.23778), (0.9902641396131312, -0.13920101962535997, 1.387220195578278e-05, 9.868681391343435e-05), 1),
    (23, (0.0, -0.038, -0.013831),       (0.9902682191424201, 0.13917203079821713, 0.0, 0.0), 0),
    (24, (0.0, -0.00624, -0.1032),       (1.0, 0.0, 0.0, 0.0), 2),
    (25, (0.015783, 0.0, -0.080518),     (1.0, 0.0, 0.0, 0.0), 1),
    (26, (0.1, -0.00188791, -0.01),      (1.0, 0.0, 0.0, 0.0), 0),
    (27, (0.038, 0.0, 0.0),              (1.0, 0.0, 0.0, 0.0), 1),
    (28, (0.046, 0.0, 0.0),              (1.0, 0.0, 0.0, 0.0), 2),
)

EEF_OFFSET = (0.05, 0.0, 0.0)
L_TIP_FROM_EEF, R_TIP_FROM_EEF = (0.141, 0.005, 0.0), (0.141, -0.005, 0.0)
L_TIP_OFFSET, R_TIP_OFFSET = (0.191, 0.005, 0.0), (0.191, -0.005, 0.0)


def quat_mul(a, b):
    aw, ax, ay, az = a
    bw, bx, by, bz = b
    return (
        aw * bw - ax * bx - ay * by - az * bz,
        aw * bx + ax * bw + ay * bz - az * by,
        aw * by - ax * bz + ay * bw + az * bx,
        aw * bz + ax * by - ay * bx + az * bw,
    )


def quat_rot(q, v):
    w, x, y, z = q
    vx, vy, vz = v
    tx, ty, tz = 2.0 * (y * vz - z * vy), 2.0 * (z * vx - x * vz), 2.0 * (x * vy - y * vx)
    return (vx + w * tx + (y * tz - z * ty), vy + w * ty + (z * tx - x * tz), vz + w * tz + (x * ty - y * tx))


def quat_axis_mul(q, acode, ang):
    h = 0.5 * ang
    c, s = math.cos(h), math.sin(h)
    w, x, y, z = q
    if acode == 0:
        return (w * c - x * s, w * s + x * c, y * c + z * s, -y * s + z * c)
    if acode == 1:
        return (w * c - y * s, x * c - z * s, w * s + y * c, x * s + z * c)
    return (w * c - z * s, x * c + y * s, -x * s + y * c, w * s + z * c)


def arm_fk_jac(q, side, p_pos, p_quat, ee_offset=None):
    ee_off = ee_offset or (R_TIP_OFFSET if side == "right" else L_TIP_OFFSET)
    chain = R_ARM_CHAIN if side == "right" else L_ARM_CHAIN
    p, r = p_pos, p_quat
    for jidx, bpos, bquat, ac in WAIST_CHAIN:
        dp = quat_rot(r, bpos)
        p = (p[0] + dp[0], p[1] + dp[1], p[2] + dp[2])
        r = quat_axis_mul(quat_mul(r, bquat), ac, q[jidx])
    j_org, j_ax, idxs = [], [], []
    for jidx, bpos, bquat, ac in chain:
        dp = quat_rot(r, bpos)
        p = (p[0] + dp[0], p[1] + dp[1], p[2] + dp[2])
        r = quat_mul(r, bquat)
        j_org.append(p)
        j_ax.append(quat_to_axes(r)[ac])
        idxs.append(jidx)
        r = quat_axis_mul(r, ac, q[jidx])
    ow = quat_rot(r, ee_off)
    ee = (p[0] + ow[0], p[1] + ow[1], p[2] + ow[2])
    J = [(ja[1] * (ee[2] - jo[2]) - ja[2] * (ee[1] - jo[1]),
          ja[2] * (ee[0] - jo[0]) - ja[0] * (ee[2] - jo[2]),
          ja[0] * (ee[1] - jo[1]) - ja[1] * (ee[0] - jo[0])) for jo, ja in zip(j_org, j_ax)]
    return ee, r, J, idxs


def solve_3x3(A, b):
    M = [[A[i][0], A[i][1], A[i][2], b[i]] for i in range(3)]
    for col in range(3):
        piv = max(range(col, 3), key=lambda r: abs(M[r][col]))
        if abs(M[piv][col]) < 1e-12:
            return (0.0, 0.0, 0.0)
        M[col], M[piv] = M[piv], M[col]
        d = M[col][col]
        for row in range(col + 1, 3):
            f = M[row][col] / d
            for k in range(col, 4):
                M[row][k] -= f * M[col][k]
    x2 = M[2][3] / M[2][2]
    x1 = (M[1][3] - M[1][2] * x2) / M[1][1]
    return ((M[0][3] - M[0][1] * x1 - M[0][2] * x2) / M[0][0], x1, x2)


def est_com_pelv(q):
    hp = 0.5 * (q[L_HIP_P] + q[R_HIP_P])
    kn = 0.5 * (q[L_KNEE] + q[R_KNEE])
    wp, wy, wr = q[WAIST_P], q[WAIST_Y], q[WAIST_R]
    hr = 0.5 * (q[L_HIP_R] - q[R_HIP_R])
    hr_avg = 0.5 * (q[L_HIP_R] + q[R_HIP_R])
    s1, c1 = math.sin(hp), math.cos(hp)
    s2, c2 = math.sin(hp + kn), math.cos(hp + kn)
    s3, c3 = math.sin(wp), math.cos(wp)
    ch = math.cos(hr)
    la4, ra4 = wp + q[L_SH_P], wp + q[R_SH_P]
    s4 = 0.5 * (math.sin(la4) + math.sin(ra4))
    c4 = 0.5 * (math.cos(la4) + math.cos(ra4))
    s5 = 0.5 * (math.sin(la4 + q[L_ELB]) + math.sin(ra4 + q[R_ELB]))
    c5 = 0.5 * (math.cos(la4 + q[L_ELB]) + math.cos(ra4 + q[R_ELB]))
    s6 = 0.5 * (math.sin(la4 - q[L_ELB]) + math.sin(ra4 - q[R_ELB]))
    c6 = 0.5 * (math.cos(la4 - q[L_ELB]) + math.cos(ra4 - q[R_ELB]))
    v = (1.0, s1, c1, s2, c2, s3, c3, s4, c4, s5, c5, s6, c6, ch)
    cx = sum(w * x for w, x in zip(COM_WX, v))
    cz = sum(w * x for w, x in zip(COM_WZ, v))
    le = -0.5 * math.sin(q[L_SH_P]) - 0.5 * math.sin(q[L_SH_P] + q[L_ELB])
    re = -0.5 * math.sin(q[R_SH_P]) - 0.5 * math.sin(q[R_SH_P] + q[R_ELB])
    cy = COM_WY[0] + COM_WY[1] * math.sin(hr_avg) + COM_WY[2] * math.sin(wr) + 0.018 * (math.sin(q[L_SH_R]) + math.sin(q[R_SH_R])) + 0.012 * math.sin(wy) * (le + re)
    return cx, cy, cz


def stand_leg_pose(height_m=0.752):
    h = clamp(height_m, 0.660, 0.792)
    if h >= 0.752:
        u = (h - 0.752) / 0.040
        return -0.32 + u * 0.21, 0.03 - u * 0.01, 0.65 - u * 0.41, -0.36 + u * 0.23
    u = (0.752 - h) / 0.092
    return -0.32 - u * 0.36, 0.03 + u * 0.02, 0.65 + u * 0.65, -0.36 - u * 0.27


def mass_offset(q, body, axes):
    """Horizontal whole-body CoM minus pelvis (Astra fit: 3.44 mm p95 on 2,000 held-out poses)."""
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
    out = []
    for j in (0, 1):
        tx, ty = cy * x[j] + sy * y[j], cy * y[j] - sy * x[j]
        tz, ty = cr * z[j] - sr * ty, cr * ty + sr * z[j]
        ux, uz = cp * tx - sp * tz, sp * tx + cp * tz
        out.append(
            0.008550 * x[j] - 0.026699 * z[j] - 0.000792 * tx + 0.007589 * tz + 0.000716 * ux + 0.080612 * uz
            + 0.045235 * (body["l_hand"][j] + body["r_hand"][j] - 2 * p[j])
            + 0.006275 * (ex * ux + ey * ty + ez * uz)
            + 0.026813 * (kx * x[j] + ky * y[j] + kz * z[j])
            + 0.044210 * (body["l_foot"][j] + body["r_foot"][j] - 2 * p[j])
        )
    return out


def hull_margin(pts, x, y):
    """Signed distance from (x, y) to the convex hull edge (positive inside) and the outward normal there."""
    pts = sorted(pts)
    chain = []
    for seq in (pts, pts[::-1]):
        part = []
        for p in seq:
            while len(part) > 1 and (part[-1][0] - part[-2][0]) * (p[1] - part[-2][1]) <= (part[-1][1] - part[-2][1]) * (p[0] - part[-2][0]):
                part.pop()
            part.append(p)
        chain += part[:-1]
    best, nx, ny = 1e9, 0.0, 0.0
    px, py = chain[-1]
    for qx, qy in chain:
        ex, ey = qx - px, qy - py
        n = math.hypot(ex, ey) or 1e-9
        m = (ex * (y - py) - ey * (x - px)) / n
        if m < best:
            best, nx, ny = m, ey / n, -ex / n
        px, py = qx, qy
    return best, nx, ny
