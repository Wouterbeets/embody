"""The Unitree G1's upper body with its own Dex3-1 hands at a DexJoCo table, in place of the Panda arm and Allegro hand.

    make('g1:hammer_nail', eyes='exact', touch=True)          # or: run.py body.py g1:hammer_nail --touch
    make('g1floor:hammer_nail')                               # the same without the 16 cm step it stands on

The task file, its randomisation, its clock and its success rule are DexJoCo's own and are not edited: the env class is
built unchanged on a model in which only the robot differs. No published number exists for this robot.

action: 14 numbers = right wrist target pos(3), quat wxyz(4), 7 finger angle targets in the order of FINGERS.
The wrist frame is right_wrist_yaw_link: x along the forearm to the fingers, y out of the palm, z towards the index finger.

The robot: menagerie's g1_with_hands with its motors, gains and torque limits as published. Legs removed, pelvis fixed.
The arm controller belongs to the world, as DexJoCo's does: damped inverse kinematics over waist and right arm at 500 Hz,
joint speed limits, and gravity compensation for the robot's own links (never for what it holds).
"""
import importlib
import os
import sys
from pathlib import Path
from types import SimpleNamespace

import mujoco
import numpy as np

import worlds

sys.path.append(str(Path(__file__).resolve().parents[2] / 'sensors'))
WAIST = tuple(f'waist_{a}_joint' for a in ('yaw', 'roll', 'pitch'))
ARM = WAIST + tuple(f'right_{j}_joint' for j in ('shoulder_pitch', 'shoulder_roll', 'shoulder_yaw', 'elbow',
                                                'wrist_roll', 'wrist_pitch', 'wrist_yaw'))
FINGERS = tuple(f'right_hand_{f}_joint' for f in ('thumb_0', 'thumb_1', 'thumb_2', 'index_0', 'index_1', 'middle_0', 'middle_1'))
TIPS = {'thumb': ('right_hand_thumb_2_link', (0, 0.045, 0)), 'index': ('right_hand_index_1_link', (0.045, 0, 0)),
        'middle': ('right_hand_middle_1_link', (0.045, 0, 0))}
STAND = np.array([-0.66, 0.0, 0.95])                      # pelvis at the table's edge, robot on a 16 cm step
FLOOR = np.array([-0.70, 0.0, 0.793])                     # the same without the step: task 'g1floor:...'
HOME = np.array([0, 0, .05, -.45, -1.35, 0, -.25, -.1, .3, .4])    # palm down 37 cm above the table, elbow out
OPEN = np.array([0, 0.5, 0, 0.3, 0.2, 0.3, 0.2])
SPEED = np.array([1.5, 1.5, 1.5] + [6.0] * 7)             # rad/s
LEFT = {'left_shoulder_roll_joint': 0.25, 'left_elbow_joint': 1.5}


def g1_xml():
    if 'G1_XML' in os.environ:
        return os.environ['G1_XML']
    import mujoco_menagerie
    return str(Path(mujoco_menagerie.get('unitree_g1').path()) / 'g1_with_hands.xml')


def robot(stand):
    """The G1 from the pelvis up, bolted at `stand`."""
    g = mujoco.MjSpec.from_file(g1_xml())
    for k in list(g.keys):
        g.delete(k)
    for s in list(g.sensors):
        g.delete(s)
    for side in ('left', 'right'):
        for a in list(g.actuators):
            if a.name.startswith(side) and any(p in a.name for p in ('hip', 'knee', 'ankle')):
                g.delete(a)
        g.delete(g.body(f'{side}_hip_pitch_link'))
    g.delete(g.joint('floating_base_joint'))
    g.body('pelvis').pos = stand
    g.worldbody.add_geom(type=mujoco.mjtGeom.mjGEOM_CYLINDER, pos=[stand[0], stand[1], stand[2] / 2 - .05], contype=0,
                         conaffinity=0, size=[.05, stand[2] / 2 - .05, 0], rgba=[.3, .3, .3, 1], group=1)   # the post it is bolted to
    wrist = g.body('right_wrist_yaw_link')
    wrist.add_site(name='attachment_site')
    for b in g.bodies:
        if b.name != 'world':
            b.gravcomp = 1.0
    for a in g.actuators:                                  # the motors carry the compensation: it counts against their limit
        j = g.joint(a.target)
        j.actgravcomp, j.actfrclimited, j.actfrcrange = True, True, a.forcerange
    return g


def merge(xml, stand):
    """The task's scene with the Panda taken out and the G1 put in, compiled."""
    s = mujoco.MjSpec.from_file(str(xml))
    arm = s.body('base') or next(b for b in s.worldbody.bodies if b.find_all('joint') and 'joint1' in [j.name for j in b.find_all('joint')])
    mine = {x.name for x in arm.find_all('body')} | {arm.name}
    joints = {j.name for j in arm.find_all('joint')}
    for x in list(s.sensors):
        if x.name.startswith(('franka/', 'panda/', 'allegro')):
            s.delete(x)
    for x in list(s.actuators):
        if x.target in joints or x.name.startswith('actuator'):
            s.delete(x)
    for x in list(s.excludes):
        if x.bodyname1 in mine or x.bodyname2 in mine:
            s.delete(x)
    for x in list(s.tendons) + list(s.equalities) + list(s.keys):
        s.delete(x)
    s.delete(arm)
    g1 = robot(stand)
    for kind in ('materials', 'meshes', 'textures'):       # the Panda's leftovers share a few names with the G1's
        taken = {x.name for x in getattr(g1, kind)}
        for x in list(getattr(s, kind)):
            if x.name in taken:
                s.delete(x)
    s.option.integrator = mujoco.mjtIntegrator.mjINT_IMPLICITFAST
    s.attach(g1, prefix='', suffix='', frame=s.worldbody.add_frame())
    for name, kind in (('franka/flange_pos', mujoco.mjtSensor.mjSENS_FRAMEPOS), ('franka/flange_quat', mujoco.mjtSensor.mjSENS_FRAMEQUAT)):
        s.add_sensor(name=name, type=kind, objtype=mujoco.mjtObj.mjOBJ_SITE, objname='attachment_site')
    for j in FINGERS:
        s.add_sensor(name=f'allegro_right/{j}_pos', type=mujoco.mjtSensor.mjSENS_JOINTPOS, objtype=mujoco.mjtObj.mjOBJ_JOINT, objname=j)
    return s.compile()


class Arm:
    """Wrist pose in, joint targets out. It plans on the joints it commanded, not on where contact pushed them."""

    def __init__(self, stand):
        self.m = robot(stand).compile()
        self.d = mujoco.MjData(self.m)
        self.q = self.m.jnt_qposadr[[self.m.joint(n).id for n in ARM]]
        self.v = self.m.jnt_dofadr[[self.m.joint(n).id for n in ARM]]
        self.lo, self.hi = self.m.jnt_range[[self.m.joint(n).id for n in ARM]].T
        self.hi = self.hi.copy()
        self.hi[ARM.index('right_shoulder_roll_joint')] = -0.05     # any further in and the upper arm rubs on the chest
        self.site = self.m.site('attachment_site').id
        self.elbow = self.m.body('right_elbow_link').id
        self.rest, self.floor = HOME.copy(), -np.inf          # floor: the elbow is kept above this height where the task allows

    def reset(self):
        self.d.qpos[:] = 0
        self.d.qpos[self.q] = HOME
        mujoco.mj_kinematics(self.m, self.d)
        mujoco.mj_comPos(self.m, self.d)

    def miss(self, pos, quat):
        e = np.zeros(6)
        e[:3] = pos - self.d.site_xpos[self.site]
        now, inv, dq = np.zeros(4), np.zeros(4), np.zeros(4)
        mujoco.mju_mat2Quat(now, self.d.site_xmat[self.site])
        mujoco.mju_negQuat(inv, now)
        mujoco.mju_mulQuat(dq, np.asarray(quat, float) / np.linalg.norm(quat), inv)
        mujoco.mju_quat2Vel(e[3:], dq if dq[0] >= 0 else -dq, 1.0)
        return e

    def step(self, pos, quat, dt):
        e = self.miss(pos, quat)
        gain = min(1.0, 40 * dt)
        e *= gain
        J = np.zeros((6, self.m.nv))
        mujoco.mj_jacSite(self.m, self.d, J[:3], J[3:], self.site)
        J = J[:, self.v]
        q = self.d.qpos[self.q].copy()
        w = np.array([0.25, 0.1, 0.25] + [1.0] * 7)       # the waist helps when the arm cannot
        room = np.minimum(q - self.lo, self.hi - q)
        near = np.clip(room / 0.15, 0.02, 1.0)
        drift = 2.0 * dt * (self.rest - q)
        away = np.sign(self.rest - q)
        low = self.floor - self.d.xpos[self.elbow][2]
        if low > 0:
            up = np.zeros((3, self.m.nv))
            mujoco.mj_jacBody(self.m, self.d, up, None, self.elbow)
            up = up[2, self.v]
            drift = drift + up * low * min(1.0, 20 * dt) / (up @ up + 1e-3)
        W = w * near
        A = (J * W) @ J.T + 1e-4 * np.eye(6)
        dq = W * (J.T @ np.linalg.solve(A, e))
        free = drift - W * (J.T @ np.linalg.solve(A, J @ drift))
        free = np.where((near < 1) & (np.sign(free) != away), 0, free)
        dq = dq + free
        dq /= max(1.0, float(np.max(np.abs(dq) / (SPEED * dt))))
        self.d.qpos[self.q] = np.clip(q + dq, self.lo, self.hi)
        mujoco.mj_kinematics(self.m, self.d)
        mujoco.mj_comPos(self.m, self.d)
        return self.d.qpos[self.q].copy()


class G1Table(worlds.DexJoCo):
    """DexJoCo's task with the G1 in the Panda's place. obs is the kit's, with these differences:
    R.fingers has 7 angles, R.tips has thumb, index, middle; R.arm and R.arm_torque are the ten joints of ARM (Nm, as the
    motors report them), R.finger_torque likewise. There is no wrist force sensor on this robot, so there is none here.
    obs['touch'] is {'cells': 33 forces in N of the right hand, 'tick'} from g1_senses, None when touch is off."""

    def __init__(self, task, eyes='exact', touch=False, dynamics=False, stand=STAND):
        worlds.World.__init__(self, eyes, touch)
        mod = importlib.import_module('dexjoco.envs.' + task)
        cls = next(v for k, v in vars(mod).items() if k.endswith('Env') and isinstance(v, type))
        self.arm = Arm(np.asarray(stand, float))
        model = merge(mod.XML_PATH, np.asarray(stand, float))
        stage = SimpleNamespace(from_xml_path=lambda path: model)
        proxy = type('Mujoco', (), {'__getattr__': lambda s, k: stage if k == 'MjModel' else getattr(mujoco, k)})()
        swap = {'mujoco': proxy, 'ARM_JOINTS': ARM, 'ARM_ACTUATORS': ARM, 'ARM_HOME': HOME, 'FINGER_JOINTS': FINGERS,
                'FINGER_ACTUATORS': FINGERS, 'opspace': self._servo}
        swap |= {k: OPEN.astype(np.float32) for k in vars(mod) if k.endswith('FINGER_HOME')}
        vars(mod).update(swap)                            # one task per process, as run.py does
        self.env = cls(render_mode='none', randomize_dynamics=dynamics)
        self.limit, self.task, self.two, self.sides = mod.MAX_EPISODE_STEPS, task, False, {'R': ''}
        m = self.env.model
        self.camera = 'front'
        root = m.body('pelvis').id
        self.robot = {b for b in range(m.nbody) if m.body_rootid[b] == root}
        self.tip = {f: (m.body(b).id, np.array(p)) for f, (b, p) in TIPS.items()}
        self.things = [b for b in range(1, m.nbody) if b not in self.robot and not m.body(b).name.startswith(('target', 'table'))]
        self.hinges = [j for j in range(m.njnt) if m.jnt_bodyid[j] not in self.robot and m.jnt_type[j] != mujoco.mjtJoint.mjJNT_FREE]
        self.left = [(m.actuator(j).id, m.jnt_qposadr[m.joint(j).id], q) for j, q in LEFT.items()]

    def _servo(self, model, data, pos, ori, **_):
        """Stands where DexJoCo's arm controller stood; called before every 2 ms physics step."""
        if self.touch and self.tick:
            self.sensed = self.rig.step(self.tick)
        self.tick += 1
        return self.arm.step(pos, ori, model.opt.timestep)

    def look(self, raw):
        m, d = self.sim()
        p, e = np.asarray(raw['agent_pos'], float), self.env
        obs = {'t': self.t, 'time': self.t * self.dt, 'touch': None}
        obs['R'] = {'pos': p[:3], 'quat': p[3:7], 'fingers': p[7:],
                    'tips': {f: d.xpos[b] + d.xmat[b].reshape(3, 3) @ o for f, (b, o) in self.tip.items()},
                    'arm': d.qpos[m.jnt_qposadr[e.arm_joint_ids]].copy(), 'arm_torque': d.actuator_force[e.arm_actuator_ids].copy(),
                    'finger_torque': d.actuator_force[e.finger_actuator_ids].copy()}
        obs['things'] = self.eyes({m.body(b).name: (d.xpos[b].copy(), d.xquat[b].copy()) for b in self.things})
        obs['hinges'] = {m.joint(j).name: float(d.qpos[m.jnt_qposadr[j]]) for j in self.hinges}
        obs['table_z'] = float(d.site('table_top').xpos[2])
        if self.touch:
            now = self.sensed.get('tactile')
            obs['touch'] = {'cells': np.array(now['r']) if now else np.zeros(33), 'tick': now['tick'] if now else 0}
        return obs

    def reset(self, seed):
        self.begin(seed)
        self.tick, self.sensed = 0, {}
        self.arm.reset()
        raw, _ = self.env.reset(seed=seed)
        m, d = self.sim()
        for a, q, v in self.left:
            d.qpos[q] = d.ctrl[a] = v
        d.ctrl[self.env.arm_actuator_ids] = HOME
        d.ctrl[self.env.finger_actuator_ids] = OPEN
        mujoco.mj_forward(m, d)
        self.arm.floor = float(d.site('table_top').xpos[2]) + .10
        if self.touch:
            from g1_senses import SenseRig
            self.rig = SenseRig(m, d, senses=('tactile',), seed=seed)
        return self.look(self.env.observation())
