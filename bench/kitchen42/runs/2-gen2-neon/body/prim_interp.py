"""Layer 0 atomic 500 Hz smoothstep interpolator and verified floor-force pose primitives."""
from prim_spec import (
    L_ANK_P, L_ANK_R, L_ELB, L_HIP_P, L_HIP_R, L_HIP_Y, L_KNEE, L_SH_P, L_SH_R, L_SH_Y,
    N_MOTORS, R_ANK_P, R_ANK_R, R_ELB, R_HIP_P, R_HIP_R, R_KNEE, R_SH_P, R_SH_R, R_SH_Y,
    WAIST_P, WAIST_R, WAIST_Y, clamp,
)

# 5/5 verified Supine Kip-Up genome (4 keyframes x 14 + bal_scale)
VERIFIED_KIP_GENOME = [
    -2.42, 0.34,  0.07, -0.37, 0.00,  0.00,  1.45,  0.32, 1.41, 0.02,  0.00,  0.00,  0.00, 0.65,
    -2.48, 2.72, -0.55,  0.48, 0.00,  0.00, -1.75,  0.22, 1.70, 0.28,  0.00,  0.00,  0.00, 0.32,
    -1.21, 2.39, -0.85,  0.48, 0.25, -0.11, -1.01, -0.06, 1.54, 0.06, -0.22, -0.15,  0.99, 0.87,
    -0.69, 1.11, -0.36,  0.41, 0.31,  0.70, -1.81,  0.65, 1.21, 0.26,  0.42,  0.38, -1.10, 1.35,
    1.00,
]

# 2/2 verified Flat-Prone -> Supine flip genome (2 keyframes x 14 + d1, d2)
VERIFIED_PRONE_GENOME = [
    -3.038038, -0.187924, -1.464131, -0.844764,  2.539849, -0.411369,  0.724106,  0.297826,  0.771966, -1.930649,  1.339633,  2.177517, -0.561675,  0.660692,
    -3.550626,  1.242358, -2.108937, -1.192359,  2.080887, -2.792497,  0.382329, -0.098598,  0.270331,  0.677767, -0.213097, -0.206864,  0.111736,  1.408059,
    0.322842, 0.350000,
]


def smoothstep_q(q0, q1, t, dur):
    if dur <= 0.0:
        return list(q1)
    s = clamp(t / dur, 0.0, 1.0)
    u = s * s * (3.0 - 2.0 * s)
    return [q0[i] + u * (q1[i] - q0[i]) for i in range(N_MOTORS)]


def cyclic_poses(q_start, poses, durs, t_total):
    """Evaluate a multi-pose cyclic trajectory smoothly at 500 Hz."""
    period = sum(durs)
    cyc_t = t_total % period
    acc = 0.0
    for idx, dur in enumerate(durs):
        if cyc_t < acc + dur or idx == len(durs) - 1:
            q0 = q_start if (t_total < durs[0] and idx == 0) else poses[idx - 1]
            return smoothstep_q(q0, poses[idx], cyc_t - acc, dur)
        acc += dur
    return list(poses[-1])


def build_floor_library(robot):
    """Precompute verified floor recovery & wall-escape keyframe poses."""
    def kip_kf(k):
        o = k * 14
        hp, kn, ap, wp, wr, wy, sp, sr, el, hr, ahp, akn, asp = VERIFIED_KIP_GENOME[o:o + 13]
        return robot.pose({
            L_HIP_P: hp + ahp, R_HIP_P: hp - ahp, L_HIP_R: hr, R_HIP_R: -hr,
            L_KNEE: kn + akn, R_KNEE: kn - akn, L_ANK_P: ap, R_ANK_P: ap,
            L_ANK_R: -0.25 * hr, R_ANK_R: 0.25 * hr,
            WAIST_P: wp, WAIST_R: wr, WAIST_Y: wy,
            L_SH_P: sp + asp, R_SH_P: sp - asp, L_SH_R: sr, R_SH_R: -sr, L_ELB: el, R_ELB: el,
        })

    def prone_kf(k):
        o = k * 14
        rs, rsr, ls, lsr, le, lhp, lhr, lhy, lkn, rhp, rhr, wp, wr, wy = VERIFIED_PRONE_GENOME[o:o + 14]
        return robot.pose({
            R_SH_P: rs, R_SH_R: rsr, R_ELB: 1.55,
            L_SH_P: ls, L_SH_R: lsr, L_ELB: le,
            L_HIP_P: lhp, L_HIP_R: lhr, L_HIP_Y: lhy, L_KNEE: lkn,
            R_HIP_P: rhp, R_HIP_R: rhr, R_KNEE: 0.05,
            WAIST_P: wp, WAIST_R: wr, WAIST_Y: wy,
        })

    return {
        "kip_poses": [kip_kf(k) for k in range(4)],
        "kip_durs": [float(VERIFIED_KIP_GENOME[k * 14 + 13]) for k in range(4)],
        "prone_poses": [prone_kf(0), prone_kf(1)],
        "prone_durs": (float(VERIFIED_PRONE_GENOME[28]) * 1.5, float(VERIFIED_PRONE_GENOME[29]) * 1.5),
        "prone_flop": robot.pose({
            R_SH_P: -2.95, R_SH_R: -0.05, R_ELB: 1.55, R_HIP_P: 0.0, R_HIP_R: 0.0, R_KNEE: 0.05,
            L_SH_P: 1.10, L_SH_R: 0.80, L_ELB: 1.45, L_HIP_P: 0.80, L_HIP_R: 0.50, L_KNEE: 0.15,
            WAIST_R: 0.35, WAIST_Y: -0.50,
        }),
        "supine_ready": robot.pose({L_SH_P: 0.22, R_SH_P: 0.22}),
        "arm_clear": robot.pose({
            L_SH_P: -0.65, L_SH_R: 0.45, L_SH_Y: 0.0, L_ELB: 1.20,
            R_SH_P: -0.65, R_SH_R: -0.45, R_SH_Y: 0.0, R_ELB: 1.20,
        }),
        "kip_pivot": (
            [
                robot.pose({
                    L_HIP_P: -0.15, L_HIP_R: 0.85, L_KNEE: 0.15,
                    R_HIP_P: -1.35, R_HIP_R: -0.15, R_KNEE: 2.25, R_ANK_P: -0.35,
                    WAIST_Y: 0.95, WAIST_R: -0.25,
                    L_SH_P: -1.60, L_SH_R: 0.95, L_ELB: 0.50,
                    R_SH_P: 0.85, R_SH_R: -0.95, R_ELB: 1.30,
                }),
                robot.pose({
                    L_HIP_P: -0.10, L_HIP_R: 0.10, L_KNEE: 0.05,
                    R_HIP_P: -0.10, R_HIP_R: -0.75, R_KNEE: 0.15, R_ANK_P: 0.25,
                    WAIST_Y: -0.95, WAIST_R: 0.20,
                    L_SH_P: 0.70, L_SH_R: 0.95, L_ELB: 1.20,
                    R_SH_P: -1.60, R_SH_R: -0.95, R_ELB: 0.50,
                }),
            ],
            (0.42, 0.45),
        ),
        "tuck_roll": (
            [
                robot.pose({
                    L_HIP_P: -1.55, R_HIP_P: -1.55, L_KNEE: 2.45, R_KNEE: 2.45,
                    L_HIP_R: 0.10, R_HIP_R: -0.10, WAIST_P: 0.35, WAIST_R: 0.45, WAIST_Y: 0.85,
                    L_SH_P: 0.85, L_SH_R: 1.15, L_ELB: 1.40,
                    R_SH_P: -2.40, R_SH_R: -0.10, R_ELB: 1.45,
                }),
                robot.pose({
                    L_HIP_P: -1.40, R_HIP_P: -0.80, L_KNEE: 2.35, R_KNEE: 1.85,
                    L_HIP_R: 0.75, R_HIP_R: -0.55, WAIST_P: 0.15, WAIST_R: -0.45, WAIST_Y: -1.05,
                    L_SH_P: -0.20, L_SH_R: 1.55, L_ELB: 0.90,
                    R_SH_P: -2.85, R_SH_R: -0.20, R_ELB: 1.50,
                }),
            ],
            (0.55, 0.70),
        ),
        "side_collapse": robot.pose({
            L_HIP_P: -0.20, L_HIP_R: 0.60, L_KNEE: 0.20,
            R_HIP_P: -1.30, R_HIP_R: -0.90, R_KNEE: 1.80,
            L_SH_P: -2.60, L_SH_R: 0.10, L_ELB: 0.20,
            R_SH_P: 1.10, R_SH_R: -1.20, R_ELB: 1.40,
            WAIST_Y: -1.10, WAIST_R: -0.50, WAIST_P: -0.20,
        }),
        "ball_shove": (
            [
                robot.pose({L_HIP_P: -1.45, R_HIP_P: -1.45, L_KNEE: 2.35, R_KNEE: 2.35, L_SH_P: 0.40, R_SH_P: 0.40, L_SH_R: 0.20, R_SH_R: -0.20, L_ELB: 1.50, R_ELB: 1.50, WAIST_P: 0.40}),
                robot.pose({L_HIP_P: 0.05, R_HIP_P: 0.05, L_HIP_R: 0.65, R_HIP_R: -0.65, L_KNEE: 0.05, R_KNEE: 0.05, L_SH_P: -2.60, R_SH_P: -2.60, L_SH_R: 0.65, R_SH_R: -0.65, L_ELB: 0.0, R_ELB: 0.0, WAIST_P: -0.25}),
            ],
            (0.45, 0.50),
        ),
        "fast_side_shove": (
            [
                robot.pose({0: 2.008, 1: 1.643, 3: 1.413, 6: 2.279, 7: -1.731, 9: 2.202, 12: 1.951, 13: 0.079, 14: 0.013, 15: 0.119, 16: 1.464, 18: -1.054, 22: -1.242, 23: -1.600, 25: -0.856}),
                robot.pose({0: -0.634, 1: -0.834, 3: 1.176, 6: 0.247, 7: -1.712, 9: 0.964, 12: -1.203, 13: -1.323, 14: -0.261, 15: 0.430, 16: 0.753, 18: -0.789, 22: 1.010, 23: -2.006, 25: 0.017}),
            ],
            (0.40, 0.55),
        ),
        "heel_scoot": (
            [
                robot.pose({L_HIP_P: -1.30, R_HIP_P: -1.30, L_KNEE: 2.20, R_KNEE: 2.20, L_ANK_P: -0.40, R_ANK_P: -0.40, L_SH_P: -2.50, R_SH_P: -2.50, L_ELB: -0.40, R_ELB: -0.40, WAIST_P: 0.25}),
                robot.pose({L_HIP_P: -0.35, R_HIP_P: -0.35, L_KNEE: 2.20, R_KNEE: 2.20, L_ANK_P: 0.40, R_ANK_P: 0.40, L_SH_P: -3.05, R_SH_P: -3.05, L_ELB: 1.55, R_ELB: 1.55, WAIST_P: -0.35}),
                robot.pose({L_HIP_P: 0.05, R_HIP_P: 0.05, L_KNEE: 0.15, R_KNEE: 0.15, L_ANK_P: 0.10, R_ANK_P: 0.10, L_SH_P: 0.20, R_SH_P: 0.20, L_ELB: 0.10, R_ELB: 0.10, WAIST_P: 0.0}),
            ],
            (0.40, 0.45, 0.40),
        ),
        "wall_kick": (
            [
                robot.pose({L_HIP_P: -1.45, R_HIP_P: -1.45, L_KNEE: 2.30, R_KNEE: 2.30, L_ANK_P: -0.60, R_ANK_P: -0.60, L_SH_P: -2.20, L_SH_R: 0.40, L_ELB: 1.45, R_SH_P: -2.20, R_SH_R: -0.40, R_ELB: 1.45, WAIST_P: 0.35}),
                robot.pose({L_HIP_P: 0.05, R_HIP_P: 0.05, L_KNEE: 0.05, R_KNEE: 0.05, L_ANK_P: 0.45, R_ANK_P: 0.45, L_SH_P: 0.60, L_SH_R: 0.65, L_ELB: 1.45, R_SH_P: 0.60, R_SH_R: -0.65, R_ELB: 1.45, WAIST_P: -0.25}),
            ],
            (0.50, 0.45),
        ),
    }
