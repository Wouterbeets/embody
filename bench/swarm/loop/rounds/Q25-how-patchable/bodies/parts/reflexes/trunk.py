"""TRUNK: keep the upper body upright, facing the heading, at the wanted height, and the knees off their stops.

reads   rpy gyro q dq com com_vel pos heading turn height
writes  trunk_acc (rad/s2, world), height_acc (m/s2), knee_floor (rad/s2)
runs    every tick
"""
from math import cos, pi, sin

from contract import DT, Promise, clip

UPRIGHT, UPRIGHT_D = 160, 24        # 1/s2, 1/s
FACE, FACE_D = 100, 18
RISE, RISE_D = 150, 22
RISE_MIN, RISE_MAX = -6, 8          # m/s2
SMOOTH = .3                         # s: height of the centre of mass above the pelvis
KNEE_STOP = .08                     # rad: a knee straighter than this is bent again


class Trunk:
    PROMISES = [
        Promise("trunk: upright within 0.2 rad", lambda n: max(abs(n.rpy[0]), abs(n.rpy[1])) < .2, lambda n: max(n.rpy[:2], key=abs)),
        Promise("trunk: pelvis less than 7 cm below the wanted height (m)", lambda n: n.pos[2] > n.height - .07, lambda n: n.height - n.pos[2]),
    ]

    def reset(self, n):
        self.above = None

    def run(self, n):
        (roll, pitch, yaw), (wx, wy, wz) = n.rpy, n.gyro
        # gyro in a frame that only follows the yaw
        sr, cr, sp, cp, sy, cy = sin(roll), cos(roll), sin(pitch), cos(pitch), sin(yaw), cos(yaw)
        mixed = wy * sr + wz * cr
        rate_x, rate_y, rate_z = cp * wx + sp * mixed, wy * cr - wz * sr, -sp * wx + cp * mixed
        acc_x, acc_y = -UPRIGHT * roll - UPRIGHT_D * rate_x, -UPRIGHT * pitch - UPRIGHT_D * rate_y
        turn_to = (n.heading - yaw + pi) % (2 * pi) - pi
        n.trunk_acc = [cy * acc_x - sy * acc_y, sy * acc_x + cy * acc_y, FACE * turn_to + FACE_D * (n.turn - rate_z)]
        above = n.com[2] - n.pos[2]
        self.above = above if self.above is None else self.above
        self.above += (above - self.above) * DT / SMOOTH
        n.height_acc = clip(RISE * (n.height + self.above - n.com[2]) - RISE_D * n.com_vel[2], RISE_MIN, RISE_MAX)
        n.knee_floor = [self.floor(n.q[k], n.dq[k]) for k in (3, 9)]

    def floor(self, angle, speed):
        brake = speed * speed / (2 * max(angle - .05, .03)) if speed < 0 else 0.
        if brake > 50:
            return brake                                # it straightens so fast that it must brake now
        return 400 * (KNEE_STOP - angle) - 40 * speed if angle < KNEE_STOP else -1e4
