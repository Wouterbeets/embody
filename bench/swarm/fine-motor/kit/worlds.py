"""One interface over DexJoCo, Shadow Hand, Adroit and ALOHA: reset(seed) -> obs, step(action) -> (obs, done, success).

Sensor tiers, chosen by the caller and recorded in every score:
  eyes='exact'  object poses straight from the simulator, every tick
  eyes='camera' the same poses as a camera tracker might give them: 15 Hz, 66 ms late,
                a per-episode bias (3 mm, 2 deg) and per-frame jitter (1 mm, 0.5 deg)
  eyes='covered' as camera, but an object whose origin is within 9 cm of a palm or fingertip cannot be seen:
                its last seen pose is repeated and obs['seen'][name] is False (DexJoCo only)
  eyes='pixels' poses, hinge angles and table height worked out from the benchmark's own camera images by pixels.py.
                The only tier that is vision. Needs TASK/eye.npz (DexJoCo only)
  hinges=True   object joint angles go through the camera tier too (2 deg or 3 mm bias). Off by default, and then
                obs['hinges'] is EXACT AND CURRENT IN EVERY TIER: say so if your body reads it (DexJoCo only)
  touch=True    contact force in newtons on each fingertip and palm; None when off
  every=n       pixels only: a set of pictures every n ticks of 20 ms. Fewer is harder for the body and much faster to run
  blur=k        multiplies the camera tier's bias and jitter, to find where a body breaks
Only 'pixels' is vision, which is what the published policies mostly work from.
"""
import importlib
import os
import sys
from collections import deque
from pathlib import Path

os.environ.setdefault('MUJOCO_GL', 'egl')
import mujoco  # noqa: E402
import numpy as np
from scipy.spatial.transform import Rotation

SRC = Path(os.environ.get('FM_HOME', Path.home() / 'fm')) / 'src'
sys.path[:0] = [str(SRC / 'dexjoco/dexjoco1/src'), str(SRC / 'gym-aloha')]
FINGERS = ('ff', 'mf', 'rf', 'th')


class Eyes:
    """Reports {name: (pos, quat wxyz)} and {joint: angle} at the chosen tier."""

    def __init__(self, tier, dt, seed, blur=1.0):
        self.tier, self.blur, self.rng = tier, blur, np.random.default_rng([seed, 77])
        self.period, self.late = max(1, round(1 / 15 / dt)), max(1, round(0.066 / dt))
        self.bias, self.queue, self.shown, self.tick = {}, deque(), None, 0

    def noisy(self, name, pose):
        if name not in self.bias:
            self.bias[name] = self.blur * self.rng.normal(0, 0.003, 3), self.blur * self.rng.normal(0, np.radians(2) / 3 ** .5, 3)
        shift, twist = self.bias[name]
        turn = Rotation.from_rotvec(twist + self.blur * self.rng.normal(0, np.radians(.5) / 3 ** .5, 3))
        quat = (turn * Rotation.from_quat(pose[1], scalar_first=True)).as_quat(scalar_first=True)
        return pose[0] + shift + self.blur * self.rng.normal(0, 0.001, 3), quat

    def __call__(self, poses):
        if self.tier == 'exact':
            return poses
        if self.tick % self.period == 0:
            self.queue.append((self.tick + self.late, {k: self.noisy(k, v) for k, v in poses.items()}))
        if self.shown is None:
            self.shown = self.queue[0][1]
        while self.queue and self.queue[0][0] <= self.tick:
            self.shown = self.queue.popleft()[1]
        self.tick += 1
        return self.shown

    def cover(self, poses, hidden):
        """Keep the last sight of every hidden object."""
        fresh = self(poses)
        self.kept = {k: self.kept[k] if k in hidden and k in getattr(self, 'kept', {}) else v for k, v in fresh.items()}
        return self.kept


class HingeEyes(Eyes):
    """The same camera for joint angles. Its own noise stream, so switching it on does not change the poses."""

    def __init__(self, *a):
        super().__init__(*a)
        self.rng = np.random.default_rng([a[2], 78])

    def noisy(self, name, value):
        angle, slides = value
        big, small = (0.003, 0.001) if slides else (np.radians(2), np.radians(.5))
        self.bias.setdefault(name, self.blur * self.rng.normal(0, big))
        return angle + self.bias[name] + self.blur * self.rng.normal(0, small), slides


def forces(model, data, groups):
    """Sum of contact normal force per group; groups maps body id -> name. Self contact is ignored."""
    out = dict.fromkeys(groups.values(), 0.0)
    wrench = np.zeros(6)
    for i in range(data.ncon):
        c = data.contact[i]
        a, b = (groups.get(int(model.geom_bodyid[g])) for g in (c.geom1, c.geom2))
        if (a is None) == (b is None):
            continue
        mujoco.mj_contactForce(model, data, i, wrench)
        out[a or b] += float(wrench[0])
    return out


class World:
    dt, blur, hinge_noise, every, full = 0.02, 1.0, False, 6, False

    def __init__(self, eyes='exact', touch=False):
        self.tier, self.touch = eyes, touch

    def begin(self, seed):
        self.t = 0
        if self.tier == 'pixels':
            if getattr(self, 'eyes', None) is None:
                from pixels import PixelEyes
                self.eyes = PixelEyes(self, self.every)
            self.eyes.begin()
            return
        self.eyes = Eyes(self.tier, self.dt, seed, self.blur)
        self.hinge_eyes = HingeEyes(self.tier if self.hinge_noise else 'exact', self.dt, seed, self.blur)

    def shot(self, camera, size):
        """The benchmark's own picture, shadows and all, for pixels.py."""
        m, d = self.sim()
        if getattr(self, '_shot', None) is None:
            m.vis.global_.offwidth = m.vis.global_.offheight = max(size, m.vis.global_.offwidth)
            if 'FM_SHADOW' in os.environ:       # practice pictures only: 1024 draws two-armed scenes in half the time, shadow edges a little coarser
                m.vis.quality.shadowsize = int(os.environ['FM_SHADOW'])
            self._shot = mujoco.Renderer(m, size, size)
        if hasattr(self.env, 'update_screen_texture') and getattr(self, '_screen_at', None) != (id(self.eyes), self.t):
            self._screen_at = id(self.eyes), self.t         # the photograph task's camera shows what it sees on its own screen
            self.env.renderer, mode, self.env.render_mode = self._shot, self.env.render_mode, 'rgb_array'
            self.env.update_screen_texture()
            self.env.renderer, self.env.render_mode = None, mode
        self._shot.update_scene(d, camera=camera)
        return self._shot.render()

    def frame(self, camera, size=480):
        """RGB frame for clips only. Never reaches the body."""
        m, d = self.sim()
        if getattr(self, '_ren', None) is None:
            m.vis.global_.offwidth = m.vis.global_.offheight = max(size, m.vis.global_.offwidth)
            self._ren = mujoco.Renderer(m, size, size)
            for flag in (mujoco.mjtRndFlag.mjRND_SHADOW, mujoco.mjtRndFlag.mjRND_REFLECTION):
                self._ren.scene.flags[flag] = 0  # software rendering: shadows cost most of the time
        self._ren.update_scene(d, camera=camera)
        return self._ren.render().copy()


class DexJoCo(World):
    """action: 23 numbers per arm = flange target pos(3), quat wxyz(4), 16 finger angle targets. Right arm first."""

    def __init__(self, task, eyes='exact', touch=False, dynamics=False, full=False):
        super().__init__(eyes, touch)
        mod = importlib.import_module('dexjoco.envs.' + task)
        cls = next(v for k, v in vars(mod).items() if k.endswith('Env') and isinstance(v, type))
        self.env = cls(render_mode='none', randomize_dynamics=dynamics, randomize=full)
        self.limit, self.task, self.full = mod.MAX_EPISODE_STEPS, task, full
        m, d = self.env.model, self.env.data
        if full:                                # where the camera that rand-full moves would normally stand
            mujoco.mj_forward(m, d)
            c = self.env.front_camera_id
            self.unmoved = d.cam_xpos[c].copy(), d.cam_xmat[c].reshape(3, 3).copy()
        self.two = task.startswith('bimanual_')
        self.sides = {'R': '_right', 'L': '_left'} if self.two else {'R': ''}
        self.camera = 'front' if 'front' in [m.camera(i).name for i in range(m.ncam)] else 'back'
        robot, self.feel, self.tips = set(), {}, {}
        for b in range(1, m.nbody):
            if m.body(b).name.startswith('base') or m.body_parentid[b] in robot:
                robot.add(b)
        for side, tail in self.sides.items():
            for b in robot:
                name = m.body(b).name
                if tail and not name.endswith(tail):
                    continue
                part = name[:2] if name[:2] in FINGERS and name[2] == '_' else 'palm' if 'palm' in name else None
                if part:
                    self.feel[b] = side + part
                    if name == part + '_tip' + tail:
                        self.tips[side + part] = b
        self.robot = robot
        self.things = [b for b in range(1, m.nbody)
                       if b not in robot and not m.body(b).name.startswith(('target', 'table'))]
        self.hinges = [j for j in range(m.njnt) if m.jnt_bodyid[j] not in robot
                       and m.jnt_type[j] != mujoco.mjtJoint.mjJNT_FREE]

    def sim(self):
        return self.env.model, self.env.data

    def look(self, raw):
        m, d = self.sim()
        obs = {'t': self.t, 'time': self.t * self.dt, 'touch': None}
        for i, side in enumerate(self.sides):
            p = np.asarray(raw['agent_pos'][23 * i:23 * i + 23], float)
            obs[side] = {'pos': p[:3], 'quat': p[3:7], 'fingers': p[7:],
                         'tips': {f: d.xpos[self.tips[side + f]].copy() for f in FINGERS if side + f in self.tips},
                         'wrist_force': d.sensor('panda/wrist_force' + self.sides[side]).data.copy()}
        if self.tier == 'pixels':
            from pixels import bend
            obs['things'], obs['seen'], obs['table_z'] = self.eyes()
            obs['hinges'] = {m.joint(j).name: bend(m, j, obs['things']) for j in self.hinges}
            if self.touch:
                obs['touch'] = forces(m, d, self.feel)
            return obs
        poses = {m.body(b).name: (d.xpos[b].copy(), d.xquat[b].copy()) for b in self.things}
        hidden = set()
        if self.tier == 'covered':
            hand = np.array([d.xpos[b] for b in self.feel if b in self.tips.values() or 'palm' in m.body(b).name])
            hidden = {k for k, (x, _) in poses.items() if np.linalg.norm(hand - x, axis=1).min() < .09}
        obs['things'] = self.eyes.cover(poses, hidden) if self.tier == 'covered' else self.eyes(poses)
        obs['seen'] = {k: k not in hidden for k in poses}
        angles = {m.joint(j).name: (float(d.qpos[m.jnt_qposadr[j]]), m.jnt_type[j] == mujoco.mjtJoint.mjJNT_SLIDE) for j in self.hinges}
        obs['hinges'] = {k: v for k, (v, _) in self.hinge_eyes(angles).items()}
        obs['table_z'] = float(d.site('table_top').xpos[2])
        if self.touch:
            obs['touch'] = forces(m, d, self.feel)
        return obs

    def reset(self, seed):
        self.begin(seed)
        raw, _ = self.env.reset(seed=seed)
        return self.look(raw)

    def step(self, action):
        raw, _, end, cut, self.info = self.env.step(np.asarray(action, float))
        self.t += 1
        return self.look(raw), bool(end or cut), bool(self.info['is_success'])


class Gym(World):
    """Gymnasium-Robotics Shadow Hand ('HandManipulateBlock...') and Adroit ('AdroitHandDoorSparse-v2').
    obs['raw'] is the benchmark's own observation. For Adroit the camera tier blurs the object part of it
    and touch gives newtons on fingertips and palm. Neither is wired for the Shadow Hand (use its own touch tasks).
    Shadow Hand success is read at the last step, as in the papers. For Adroit it is any step, as in the env."""

    def __init__(self, task, eyes='exact', touch=False):
        super().__init__(eyes, touch)
        self.adroit = task[10:].split('Sparse')[0].split('-')[0] if task.startswith('Adroit') else None
        if eyes != 'exact' and not (self.adroit and eyes == 'camera'):
            raise ValueError(f'the {eyes} tier is not wired for {task}')
        import gymnasium
        import gymnasium_robotics
        gymnasium.register_envs(gymnasium_robotics)
        self.env = gymnasium.make(task)
        self.limit, self.task = self.env.spec.max_episode_steps, task
        self.dt, self.camera = float(self.env.unwrapped.dt), 'fixed' if self.adroit else -1
        self.last = task.startswith('HandManipulate')
        self.feel = {}
        if self.adroit:
            m = self.sim()[0]
            for b in range(m.nbody):
                name = m.body(b).name
                if name[:2] in FINGERS + ('lf',) and name.endswith('distal'):
                    self.feel[b] = name[:2]
                elif name in ('palm', 'lfmetacarpal'):
                    self.feel[b] = 'palm'

    def sim(self):
        return self.env.unwrapped.model, self.env.unwrapped.data

    def look(self, raw):
        obs = {'t': self.t, 'time': self.t * self.dt, 'raw': raw}
        if self.adroit:
            if self.tier == 'camera':
                obs['raw'] = self.through_camera(raw.copy())
            obs['touch'] = forces(*self.sim(), self.feel) if self.touch else None
        return obs

    def through_camera(self, raw):
        """Adroit's own observation with everything about the objects replaced by what the camera tier saw.
        The hand's joints and palm position stay exact. Goals and fixtures get the same kind of bias, jitter and lag."""
        m, d = self.sim()
        still = np.array([1., 0, 0, 0])

        def pose(b):
            return d.body(b).xpos.copy(), d.body(b).xquat.copy()

        def site(s):
            return d.site(s).xpos.copy(), still

        def hinge(j):
            return np.zeros(3), Rotation.from_rotvec([0, 0, d.joint(j).qpos[0]]).as_quat(scalar_first=True)

        def angle(p):
            return Rotation.from_quat(p[1], scalar_first=True).as_rotvec()[2]

        def axis(p):
            return Rotation.from_quat(p[1], scalar_first=True).as_matrix()[:, 2]

        if self.adroit == 'Door':
            s = self.eyes({'handle': site('S_handle'), 'door': hinge('door_hinge'), 'latch': hinge('latch')})
            raw[27], raw[28], raw[32:35] = angle(s['latch']), angle(s['door']), s['handle'][0]
            raw[35:38], raw[38] = raw[29:32] - raw[32:35], 1. if raw[28] > 1 else -1.
        elif self.adroit == 'Hammer':
            from gymnasium_robotics.utils.rotations import quat2euler
            slide = np.array([0, 0, d.joint('nail_dir').qpos[0]]), still
            s = self.eyes({'hammer': pose('Object'), 'nail': site('S_target'), 'slide': slide})
            raw[26], raw[27:33] = s['slide'][0][2], self.speed(s['hammer'])
            raw[36:39], raw[39:42], raw[42:45] = s['hammer'][0], quat2euler(s['hammer'][1]), s['nail'][0]
        elif self.adroit == 'Pen':
            s = self.eyes({'pen': pose('Object'), 'goal': pose('target')})
            raw[24:27], raw[27:33], raw[33:36] = s['pen'][0], self.speed(s['pen']), axis(s['pen'])
            raw[36:39] = axis(s['goal'])
            raw[39:42], raw[42:45] = raw[24:27] - d.site('eps_ball').xpos, raw[33:36] - raw[36:39]
        else:
            s = self.eyes({'ball': pose('Object'), 'goal': site('target')})
            palm = d.site('S_grasp').xpos
            raw[30:33], raw[33:36] = palm - s['ball'][0], palm - s['goal'][0]
            raw[36:39] = s['ball'][0] - s['goal'][0]
        return raw

    def speed(self, pose):
        """Object velocity from the last two camera frames, world axes."""
        if self.t == 0:
            self.seen = pose, np.zeros(6)
        if pose is not self.seen[0]:
            old = self.seen[0]
            turn = Rotation.from_quat(pose[1], scalar_first=True) * Rotation.from_quat(old[1], scalar_first=True).inv()
            self.seen = pose, np.r_[pose[0] - old[0], turn.as_rotvec()] / (self.eyes.period * self.dt)
        return self.seen[1]

    def reset(self, seed):
        self.begin(seed)
        self.env.action_space.seed(seed)
        raw, _ = self.env.reset(seed=seed)
        self.goal_steps, self.first_win = 0, -1
        return self.look(raw)

    def step(self, action):
        raw, _, end, cut, self.info = self.env.step(np.asarray(action, self.env.action_space.dtype))
        self.t += 1
        done = bool(end or cut)
        win = bool(self.info.get('is_success', self.info.get('success', False)))
        if self.adroit:  # runs to the end, so the score can also say how long the goal was held. The body is not told.
            self.goal_steps += win
            self.first_win = self.t if win and self.first_win < 0 else self.first_win
            self.info = {'goal_steps': self.goal_steps, 'first_win': self.first_win}
            return self.look(raw), done, win
        if self.last:
            win = win and done
        return self.look(raw), done or win, win


class Aloha(World):
    """gym-aloha 'insertion' and 'transfer_cube', 50 Hz.
    action: 14 numbers = left arm 6 joint angles, left gripper 0..1, then the right arm."""
    limit = 400  # episode length used by the ACT paper's simulated tasks

    def __init__(self, task, eyes='exact', touch=False, hold=False):
        super().__init__(eyes, touch)
        if eyes in ('covered', 'pixels'):
            raise ValueError('that tier is only wired for DexJoCo')
        self.hold, self.recent = hold, deque(maxlen=5)
        from gym_aloha.env import AlohaEnv
        self.env, self.task, self.camera = AlohaEnv(task), task, 'angle'
        self.env._format_raw_obs = lambda raw: raw
        self.env._env.physics.render = lambda *a, **k: None
        m, _ = self.sim()
        self.feel = {b: ('L' if 'left/' in m.body(b).name else 'R') + side
                     for b in range(m.nbody) for side in ('left', 'right')
                     if m.body(b).name.endswith(f'/{side}_finger_link')}
        self.things = [int(m.jnt_bodyid[j]) for j in range(m.njnt) if m.jnt_type[j] == mujoco.mjtJoint.mjJNT_FREE]

    def sim(self):
        p = self.env._env.physics
        return p.model.ptr, p.data.ptr

    def look(self, raw):
        m, d = self.sim()
        obs = {'t': self.t, 'time': self.t * self.dt, 'touch': None}
        for i, side in enumerate(('left', 'right')):
            b = m.body(f'vx300s_{side}/gripper_link').id
            obs['LR'[i]] = {'joints': raw['qpos'][7 * i:7 * i + 6].copy(), 'grip': float(raw['qpos'][7 * i + 6]),
                            'pos': d.xpos[b].copy(), 'quat': d.xquat[b].copy()}
        obs['things'] = self.eyes({m.body(b).name: (d.xpos[b].copy(), d.xquat[b].copy()) for b in self.things})
        if self.touch:
            obs['touch'] = forces(m, d, self.feel)
        return obs

    def reset(self, seed):
        self.begin(seed)
        self.kept = 0
        self.recent.clear()
        return self.look(self.env.reset(seed=seed)[0])

    def finished(self):
        """Stricter than the benchmark, which pays for one touch: the job is done and stays done for half a second.
        Cube: both left pads on it, right hand off it, clear of the table. Insertion: the peg is 18 mm or more inside
        the socket (the pin is at 20), each piece is in its hand, and both are clear of the table."""
        m, d = self.sim()
        now = {frozenset((m.geom(c.geom1).name, m.geom(c.geom2).name)) for c in d.contact[:d.ncon]}
        self.recent.append(now)                      # contacts flicker, so a touch counts for five ticks
        touch = set().union(*self.recent)

        def pads(side, thing):
            return [any({p, thing_geom} == set(pair) for pair in touch for thing_geom in thing)
                    for p in (f'vx300s_{side}/10_{f}_gripper_finger' for f in ('left', 'right'))]
        if self.task == 'transfer_cube':
            good = all(pads('left', ['red_box'])) and not any(pads('right', ['red_box'])) \
                and frozenset(('red_box', 'table')) not in touch
        else:
            shell = [f'socket-{i}' for i in range(1, 5)]
            s, p = d.body('socket'), d.body('peg')
            along, *aside = s.xmat.reshape(3, 3).T @ (p.xpos - s.xpos)
            good = abs(along) < .102 and max(map(abs, aside)) < .012 and any(pads('left', shell)) \
                and any(pads('right', ['red_peg'])) \
                and not any(frozenset((g, 'table')) in touch for g in shell + ['red_peg'])
        self.kept = self.kept + 1 if good else 0
        return self.kept >= 25

    def step(self, action):
        raw, _, _, _, self.info = self.env.step(np.asarray(action, float))
        self.t += 1
        win = self.finished() if self.hold else bool(self.info['is_success'])
        return self.look(raw), win or self.t >= self.limit, win


def make(task, eyes='exact', touch=False, dynamics=False, hold=False, blur=1.0, hinges=False, every=6, full=False):
    world = pick(task, eyes, touch, dynamics, hold, full)
    world.blur, world.hinge_noise, world.every = blur, hinges, every
    return world


def pick(task, eyes, touch, dynamics, hold, full=False):
    if full and (':' in task or task in ('insertion', 'transfer_cube') or task.startswith(('HandManipulate', 'Adroit'))):
        raise ValueError('rand-full is a DexJoCo setting')
    if hold and task not in ('insertion', 'transfer_cube'):
        raise ValueError('the hold rule is only written for ALOHA')
    if task.startswith(('HandManipulate', 'Adroit')):
        return Gym(task, eyes, touch)
    if task in ('insertion', 'transfer_cube'):
        return Aloha(task, eyes, touch, hold)
    if task.startswith(('g1:', 'g1floor:')):  # the G1's own upper body and Dex3-1 hand instead of the Panda and Allegro
        from g1_table import FLOOR, STAND, G1Table
        who, task = task.split(':')
        return G1Table(task, eyes, touch, dynamics, FLOOR if who == 'g1floor' else STAND)
    return DexJoCo(task, eyes, touch, dynamics, full)
