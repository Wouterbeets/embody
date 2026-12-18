"""Offline: compare sensor origins to the actual end effectors; no renderer or inference."""

import unittest
from types import SimpleNamespace

import mujoco
import numpy as np
from robosuite.models import MujocoWorldBase
from robosuite.models.arenas import EmptyArena
from robosuite.models.grippers.sonic_dex3_gripper import (
    SonicDex3LeftGripper,
    SonicDex3RightGripper,
)
from robosuite.models.robots.manipulators.sonic_g1_robot import SonicG1
from world import build_g1_motor_map


def assemble():
    robot = SonicG1(idn=0)
    robot.add_gripper(SonicDex3RightGripper(idn="0_right"), robot.eef_name["right"])
    robot.add_gripper(SonicDex3LeftGripper(idn="0_left"), robot.eef_name["left"])
    arena = MujocoWorldBase()
    arena.merge(EmptyArena())
    arena.merge(robot)
    model = arena.get_model(mode="mujoco")
    mapping = build_g1_motor_map(SimpleNamespace(model=SimpleNamespace(_model=model)))
    return model, mapping


class HandTelemetry(unittest.TestCase):
    def test_each_channel_tracks_its_grip_and_only_its_own_arm(self):
        model, mapping = assemble()
        data = mujoco.MjData(model)
        self.assertEqual(model.nu, 43)
        for side, joint in [("left", 15), ("right", 22)]:
            with self.subTest(side=side):
                mujoco.mj_resetData(model, data)
                mujoco.mj_forward(model, data)
                hand = mapping[side[0] + "_hand_body"]
                other = mapping["r_hand_body" if side == "left" else "l_hand_body"]
                site = model.site(f"gripper0_{side}_grip_site").id
                before = data.xpos.copy()
                self.assertNotEqual(hand, mapping["pelvis_body_id"])
                np.testing.assert_allclose(
                    data.xpos[hand], data.site_xpos[site], atol=1e-6
                )
                data.qpos[mapping["qpos_adr"][joint]] = 0.5
                mujoco.mj_forward(model, data)
                self.assertGreater(np.linalg.norm(data.xpos[hand] - before[hand]), 0.05)
                np.testing.assert_allclose(data.xpos[other], before[other], atol=1e-6)
                np.testing.assert_allclose(
                    data.xpos[hand], data.site_xpos[site], atol=1e-6
                )


if __name__ == "__main__":
    unittest.main()
