"""Get up from the floor: the kitchen body's network, unchanged. It was grown on a hard floor in another simulator set-up."""
from getup import GetUp


class Skill:
    def __init__(self, here, body):
        self.b, self.net = body, GetUp(here / "getup.npz")

    def begin(self):
        self.net.reset()
        self.t = 0

    def act(self):
        return self.net.tick(self.state())["q"][:29]

    def after(self):
        self.t += 10

    def state(self):
        r = self.b.r
        return {"tick": self.t, "body": {"pelvis_pos": r.pos[0].tolist(), "pelvis_quat": r.quat[0].tolist(), "pelvis_vel": r.v[0].tolist(),
                                         "pelvis_angvel": self.b.gyro().tolist(), "upright": float(r.R[0, 2, 2]), "foot_fn": self.b.soles()},
                "motors": {"q": r.q[0].tolist(), "dq": r.dq[0].tolist()}}
