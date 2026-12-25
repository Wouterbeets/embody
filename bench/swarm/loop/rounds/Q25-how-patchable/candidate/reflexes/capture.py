"""CAPTURE: where the robot is falling to. A foot set down there would bring it to a stop.

reads   mode stance com com_vel momentum mass foot fall_rate
writes  capture
runs    every tick
While walking, speed is taken from the momentum about the standing sole, so a swinging leg or trunk counts too.
"""


class Capture:
    def reset(self, n):
        pass

    def run(self, n):
        vx, vy = n.com_vel[0], n.com_vel[1]
        if n.mode != "stand":
            sole, (px, py, pz) = n.foot[n.stance], (n.mass * v for v in n.com_vel)
            about_x = n.momentum[0] - (sole[1] * pz - sole[2] * py)
            about_y = n.momentum[1] - (sole[2] * px - sole[0] * pz)
            vx, vy = about_y / (n.mass * n.com[2]), -about_x / (n.mass * n.com[2])
        n.capture = complex(n.com[0] + vx / n.fall_rate, n.com[1] + vy / n.fall_rate)
