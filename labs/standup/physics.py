"""Headless, no assistance, one PD command per MuJoCo tick. No live I/O."""
import math

import mujoco as mj
import numpy as np

HZ = 500


class Rig:
    def __init__(self, root):
        self.model = m = mj.MjModel.from_binary_path(str(root / 'kitchen.mjb'))
        self.data = mj.MjData(m)
        with np.load(root / 'rig.npz') as meta:
            self.pose = meta['pose']
            self.qa, self.va = meta['qpos_adr'], meta['qvel_adr']
            self.qmin, self.qmax = meta['q_min'], meta['q_max']
            self.act, self.limit = meta['actuator_ids'], meta['effort_limit']
            self.bq, self.bv = int(meta['base_qpos_adr']), int(meta['base_qvel_adr'])
            self.pelvis = root_body = int(meta['pelvis_body_id'])
            self.feet = int(meta['l_foot_body']), int(meta['r_foot_body'])
        assert m.opt.timestep == 1 / HZ and len(self.act) == 43
        self.kp_cap = np.r_[np.full(29, 250.), np.full(14, 25.)]
        self.kd_cap = np.r_[np.full(29, 40.), np.full(14, 5.)]
        self.hands = m.body('gripper0_left_eef').id, m.body('gripper0_right_eef').id
        self.wrench = np.zeros(6)
        # -2 floor, -1 other environment, 0/1 feet, 2 other body contact.
        self.part = []
        for g, body in enumerate(m.geom_bodyid):
            b = body
            while b and b != root_body:
                b = m.body_parentid[b]
            floor = m.body(body).name == 'floor_room_main' or m.geom(g).name.startswith('floor_room_')
            self.part.append(self.feet.index(body) if body in self.feet else 2 if b else -2 if floor else -1)
        self.floor = np.where(np.array(self.part) == -2)[0]
        self.robot = np.where(np.array(self.part) >= 0)[0]
        assert len(self.floor) and {0, 1, 2} <= set(self.part)
        self.friction = m.geom_friction[:, 0].copy()

    def reset(self, yaw=0., friction=1., strength=1., offsets=None):
        m, d = self.model, self.data
        mj.mj_resetData(m, d)
        d.qpos[:] = self.pose
        self.strength = strength
        for ids in (self.floor, self.robot):
            m.geom_friction[ids, 0] = self.friction[ids] * friction
        if yaw:
            quat = d.qpos[self.bq + 3:self.bq + 7]
            rot = np.array([math.cos(yaw / 2), 0., 0., math.sin(yaw / 2)])
            mj.mju_mulQuat(quat, rot, quat.copy())
        if offsets is not None:
            d.qpos[self.qa] = np.clip(d.qpos[self.qa] + offsets, self.qmin, self.qmax)
        mj.mj_forward(m, d)

    def step(self, q, kp, kd):
        m, d = self.model, self.data
        mj.mj_step1(m, d)
        target = np.clip(q, self.qmin, self.qmax)
        tau = np.minimum(kp, self.kp_cap) * (target - d.qpos[self.qa]) - np.minimum(kd, self.kd_cap) * d.qvel[self.va]
        d.ctrl[self.act] = np.clip(tau, -self.limit, self.limit) * self.strength
        mj.mj_step2(m, d)
        return target

    def contacts(self):
        """Controller's foot loads and independent vertical floor support / other load."""
        forces, support = [0., 0.], [0., 0., 0.]
        d = self.data
        for i in range(d.ncon):
            c = d.contact[i]
            a, b = self.part[c.geom1], self.part[c.geom2]
            if a < 0 and b < 0:
                continue
            mj.mj_contactForce(self.model, d, i, self.wrench)
            f = max(0., self.wrench[0])
            if a in (0, 1):
                forces[a] += f
            if b in (0, 1):
                forces[b] += f
            if (a < 0) != (b < 0):
                j = max(a, b) if min(a, b) == -2 and abs(c.frame[2]) > 0.9 else 2
                support[j] += f
        return forces, support

    def observe(self):
        d, b, v = self.data, self.bq, self.bv
        p, vel = d.qpos[b:b+7], d.qvel[v:v+6]
        forces, support = self.contacts()
        body = {
            'pelvis_pos': p[:3].round(4).tolist(), 'pelvis_quat': p[3:].round(4).tolist(),
            'pelvis_vel': vel[:3].round(3).tolist(), 'pelvis_angvel': vel[3:].round(3).tolist(),
            'foot_fn': [round(float(f), 1) for f in forces],
            'l_hand': d.xpos[self.hands[0]].round(4).tolist(), 'r_hand': d.xpos[self.hands[1]].round(4).tolist(),
            'l_foot': d.xpos[self.feet[0]].round(4).tolist(), 'r_foot': d.xpos[self.feet[1]].round(4).tolist(),
        }
        return body, support
