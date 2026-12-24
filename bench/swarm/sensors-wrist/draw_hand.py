"""Draws module/wrist_hand.bin: how each hand looks to its own wrist camera when that sits exactly where the drawing says, fingers tucked.

    python draw_hand.py        # G1_XML as in ../sensors/SENSORS.md

Left hand, then right: ROWS x COLS uint16 each, depth in 0.1 mm, 0 = nothing of the hand there. No noise, and only the robot in the picture.
"""
import os
import sys
from pathlib import Path

os.environ.setdefault("MUJOCO_GL", "egl")
import mujoco
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE / "module"), str(HERE.parents[1] / "kitchen60/runs/2-unknown-k54/body"), os.environ.get("SENSORS", str(HERE.parent / "sensors"))]
from g1_senses import Wrist, WristCfg
from plain_kitchen import g1_xml, joint_names
from wrist import HAND_FAR, TUCKED


def main():
    s = mujoco.MjSpec.from_file(g1_xml())
    s.worldbody.add_camera(name="spare", pos=[0, -3, 1.5])
    m = s.compile()
    d = mujoco.MjData(m)
    for i, side in enumerate(("left", "right")):
        for name, v in zip(joint_names()[29 + 7 * i:], TUCKED):
            d.qpos[m.jnt_qposadr[m.joint(name).id]] = v if i == 0 else -v
        d.qpos[m.jnt_qposadr[m.joint(f"{side}_elbow_joint").id]] = 0.6
    mujoco.mj_forward(m, d)
    eye, out = Wrist(m, WristCfg(colour=0.0, depth=(0.0, 0.0)), np.random.default_rng(0)), b""
    for side in "lr":
        z = eye.shoot(d, side)[1]
        z = np.where(z < HAND_FAR * 1e4, z, 0).astype("<u2")
        print(side, int((z > 0).sum()), "pixels of hand", z[z > 0].min() / 10, "to", z.max() / 10, "mm")
        out += z.tobytes()
    eye.close()
    (HERE / "module" / "wrist_hand.bin").write_bytes(out)


if __name__ == "__main__":
    main()
