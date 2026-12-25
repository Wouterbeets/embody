"""Eyes that work from the benchmark's own camera images: pictures in, object poses out, on a CPU.

  python pixels.py gather TASK body.py [more bodies]   practice pictures with labels, about 20 minutes on 4 cores
  python pixels.py learn TASK [minutes] [start.npz]    fit one small network, about 30 minutes on 4 cores
  python pixels.py check TASK body.py                  pose error on practice episodes the network never saw
  python run.py body.py TASK --eyes pixels             play with it

How it works. Each object carries a few marked points, picked automatically from its shape. One network finds every mark in every
picture. The marks from all cameras of one instant are then fitted with one pose per object plus one reading per hinge or slide, using
the cameras' known positions and the object's known build. A round part is marked on its axis and
at the corners of its outline; its spin about the axis is a guess.
Table height and hinge angles come out of the same fit, so in this tier obs holds nothing about the scene that did not come from pictures.

Pictures are what DexJoCo renders for its policies: its cameras, its lights and shadows, 640 x 640, here averaged down to 320 x 320.
Learning uses the simulator's true poses as labels, on practice seeds (100000 and up) played by our own bodies. No human demonstrations.
The cameras stand where the benchmark's `rand-obj` setting puts them.

With --full after any command (run.py too): the benchmark's `rand-full` setting, which moves one camera and changes lights and table top.
The network then also finds the robot's own joints in each picture. The robot knows where those are, so they tell where the moved camera stands.
"""
import copy
import gc
import json
import os
import sys
import time
from collections import deque
from pathlib import Path

os.environ.setdefault('MUJOCO_GL', 'egl')
os.environ.setdefault('LP_NUM_THREADS', '1')          # one core per episode; the software renderer otherwise takes them all
import mujoco  # noqa: E402
import numpy as np  # noqa: E402
from scipy.optimize import least_squares  # noqa: E402
from scipy.spatial.transform import Rotation  # noqa: E402

HOME = Path(os.environ.get('FM_EYES', Path(__file__).resolve().parent.parent))     # weights: HOME/TASK/eye.npz
DATA = Path(os.environ.get('FM_HOME', Path.home() / 'fm')) / 'pictures'
ARM_GAP, HIDDEN, STILL = .08, .1, .01    # rand-full: metres behind the arm, weight of a mark hidden there, metres a thing may move between looks
NEAR, TABLE_RANGE = .15, .06                 # metres: table marks closer to the lens, or read further from the usual height, are not used
# rand-full, only for tasks named here (their eyes were frozen with it): keep an eye on a thing that a hand carries off.
FOLLOW = {'bimanual_assembly'}
SURE, FIRM, FEW = .5, .2, 3                  # belief a mark needs to count at all; weight that makes it a good one; good ones needed to go on following
SLACK = 1.5                                  # cells: what not knowing exactly where the moved camera stands adds to every mark in its picture
THINGS = 1.                                 # rand-full: weight of a thing's mark, next to the robot's own, in placing the moved camera
LOST = 4.                                   # the same, above which we do not trust where we think the moved camera stands
SHAKY = .5                                  # weighted squared error per mark above which a pose is tried again from other turns
PRINTED = {'bimanual_unlock_ipad': 'btn_'}   # task -> glued-on bodies whose middles are marks too: print shows better than corners
ARM = ('link0', 'link2', 'link3', 'link4', 'link5', 'link7', 'allegro_palm', 'ff_tip', 'mf_tip', 'rf_tip', 'th_tip')   # the robot's own marks
GRID, SHOT = 160, 640                       # heat map cells per side, rendered pixels per side


# ---- the scene: which marks, which cameras ---------------------------------------------------------------------------
def spread(points, n):
    """n points far from each other, starting with the one furthest from the middle."""
    pick = [int(np.argmax(np.linalg.norm(points - points.mean(0), axis=1)))]
    while len(pick) < min(n, len(points)):
        pick.append(int(np.argmin(-np.min(np.linalg.norm(points[:, None] - points[pick], axis=2), axis=1))))
    return points[pick]


def round_about(p):
    """If the points are round about an axis of their frame, two points on that axis and its radius; else None. Turning a disc shows no camera anything."""
    lo, hi = p.min(0), p.max(0)
    mid, at = (lo + hi) / 2, np.linspace(0, np.pi * 2, 24, endpoint=False)
    for a in range(3):
        u, v = [i for i in range(3) if i != a]
        flat, ok = (p - mid)[:, [u, v]], True
        for low in (0, 1 / 3, 2 / 3):
            slab = flat[(p[:, a] >= lo[a] + low * (hi - lo)[a] - 1e-6) & (p[:, a] <= lo[a] + (low + 1 / 3) * (hi - lo)[a] + 1e-6)]
            if len(slab):
                reach = (slab @ np.array([np.cos(at), np.sin(at)])).max(0)
                ok &= np.ptp(reach) < .04 * max(reach.max(), 1e-6)
        if ok:
            ends = np.array([mid, mid])
            ends[:, a] = lo[a], hi[a]
            return ends, float(reach.max())
    return None


def outline(m, body):
    """Surface points of a body's visible shape, in its own frame. A round body gives points on its axis only."""
    geoms = [g for g in range(m.ngeom) if m.geom_bodyid[g] == body and m.geom_rgba[g, 3] > 0]
    seen = [g for g in geoms if m.geom_group[g] < 3] or geoms
    kinds, out = m.geom_type[seen], []
    box = np.array([[x, y, z] for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)], float)
    G = mujoco.mjtGeom
    turned = [abs(Rotation.from_quat(m.geom_quat[g], scalar_first=True).apply([0, 0, 1])[2]) < .999 for g in seen]
    if seen and all(k in (G.mjGEOM_CYLINDER, G.mjGEOM_CAPSULE) for k in kinds) and not any(turned) \
            and np.abs(m.geom_pos[seen][:, :2]).max() < 1e-4:
        return np.array([[0, 0, m.geom_pos[g][2] + s * m.geom_size[g][1]] for g in seen for s in (-1, 1)])
    for g in seen:
        size = m.geom_size[g]
        if m.geom_type[g] == G.mjGEOM_MESH:
            a, n = m.mesh_vertadr[m.geom_dataid[g]], m.mesh_vertnum[m.geom_dataid[g]]
            p = m.mesh_vert[a:a + n][:: max(1, n // 400)].astype(float)
        elif m.geom_type[g] in (G.mjGEOM_CYLINDER, G.mjGEOM_CAPSULE):
            p = box * [size[0], size[0], size[1]]
        elif m.geom_type[g] == G.mjGEOM_SPHERE:
            p = box * size[0] / 3 ** .5
        else:
            p = box * size
        out.append(Rotation.from_quat(m.geom_quat[g], scalar_first=True).apply(p) + m.geom_pos[g])
    if not out:
        return np.zeros((0, 3))
    return np.concatenate(out)


class Scene:
    """Marks and cameras of one task, and the arithmetic between them."""

    def __init__(self, world, marks=8):
        self.w, (m, d) = world, world.sim()
        have = [m.camera(i).name for i in range(m.ncam)]
        self.cams = [c for c in (('front', 'left', 'right') if 'front' in have and not getattr(world, 'two', False) else ('back',)) if c in have] \
            + [c for c in have if c.startswith('handcam')]
        self.parts, self.round, self.fixed, shapes, loose = {}, {}, {}, {}, set()     # fixed: body -> (the part it is glued to, where on it)
        for b in world.things:                          # bodies glued together are one part
            up, p, joined = int(m.body_parentid[b]), outline(m, b), m.body_jntnum[b] > 0
            if up in shapes and not len(shapes[up][0]) and m.body_parentid[up] == 0 and not m.body_jntnum[up]:
                loose.add(b)                            # an empty shell: what hangs in it may be put anywhere at reset
            if up in self.fixed and not joined and b not in loose:
                home, pos, rot = self.fixed[up]
                here = Rotation.from_quat(m.body_quat[b], scalar_first=True)
                self.fixed[b] = home, pos + rot.apply(m.body_pos[b]), rot * here
                shapes[home].append(self.fixed[b][1] + self.fixed[b][2].apply(p) if len(p) else p)
            else:
                self.fixed[b], shapes[b] = (b, np.zeros(3), Rotation.identity()), [p]
        for b, p in shapes.items():
            p = np.concatenate(p)
            name, turned = m.body(b).name, round_about(p) if len(p) > 2 else None
            p = p if len(p) else np.zeros((1, 3))
            turned = turned if turned and turned[1] > 1e-4 else None
            extra = [at for c, (home, at, _) in self.fixed.items() if home == b != c
                     and m.body(c).name.startswith(PRINTED.get(getattr(world, 'task', ''), '?'))]
            here = turned[0] if turned else spread(p, marks) if len(p) > 2 else p
            self.parts[name] = (b, np.concatenate([here, extra]) if extra else here)
            if turned:
                self.round[name] = turned[1]
        self.names = {b: m.body(b).name for b in self.fixed}
        self.trees = {}                                 # root part -> its parts, and the joints that move them
        for name, (b, _) in self.parts.items():
            up = int(m.body_parentid[b])
            if up in self.fixed and b not in loose:
                root = next(r for r, t in self.trees.items() if self.names[self.fixed[up][0]] in t[0])
                self.trees[root][0].append(name)
                self.trees[root][1].extend(range(m.body_jntadr[b], m.body_jntadr[b] + m.body_jntnum[b]))
            else:
                self.trees[name] = [name], []
        top = m.site('table_top')
        self.table = [int(top.bodyid[0]), np.array([[x, y, 0] for x in (-.35, 0, .35) for y in (-.6, 0, .6)], float)]
        self.slices, n = {}, 0
        for k in self.parts:
            more = 6 if k in self.round else len(self.parts[k][1])
            self.slices[k], n = slice(n, n + more), n + more
        self.slices['table'], self.n = slice(n, n + 9), n + 9
        self.follow = getattr(world, 'full', False) and getattr(world, 'task', '') in FOLLOW
        self.moved, self.found = None, None             # rand-full: the camera that moves, and where we think it stands
        if getattr(world, 'full', False):
            self.moved = m.camera(world.env.front_camera_id).name
            self.arm = [m.body(k + tail).id for tail in world.sides.values() for k in ARM]
            self.slices['robot'], self.n = slice(self.n, self.n + len(self.arm)), self.n + len(self.arm)
            self.only = copy.copy(m)                    # a copy of the model in which rays meet nothing but the robot
            self.only.geom_group[:] = [5 if m.body_rootid[b] in m.body_rootid[self.arm] else 0 for b in m.geom_bodyid]

    def robot(self):
        """Where the robot's own marks are: its joint readings say so."""
        return self.w.sim()[1].xpos[self.arm].copy()

    def behind(self, points, eye):
        """How far each point lies behind the robot's own arm, seen from `eye` (0 = in the clear). Needs only the robot's joint readings."""
        out, hit = np.zeros(len(points)), np.zeros(1, np.int32)
        for i, p in enumerate(points):
            far = np.linalg.norm(p - eye)
            near = mujoco.mj_ray(self.only, self.w.sim()[1], eye, (p - eye) / far, np.array([0, 0, 0, 0, 0, 1], np.uint8), 1, -1, hit)
            out[i] = max(0., far - near) if near >= 0 else 0.
        return out

    def limbs(self, root, pos, rot, bends):
        """Pose of every part of a tree, from its root's pose and its joints' readings."""
        m, out = self.w.sim()[0], {root: (pos, rot)}
        for name in self.trees[root][0][1:]:
            b = self.parts[name][0]
            home, p, r = self.fixed[int(m.body_parentid[b])]
            p0, r0 = out[self.names[home]]
            p, r = p0 + r0.apply(p + r.apply(m.body_pos[b])), r0 * r * Rotation.from_quat(m.body_quat[b], scalar_first=True)
            for j in range(m.body_jntadr[b], m.body_jntadr[b] + m.body_jntnum[b]):
                q = bends[self.trees[root][1].index(j)] - m.qpos0[m.jnt_qposadr[j]]
                if m.jnt_type[j] == mujoco.mjtJoint.mjJNT_SLIDE:
                    p = p + r.apply(m.jnt_axis[j]) * q
                else:
                    pin = p + r.apply(m.jnt_pos[j])
                    r = r * Rotation.from_rotvec(m.jnt_axis[j] * q)
                    p = pin - r.apply(m.jnt_pos[j])
            out[name] = p, r
        return out

    def spots(self, name, pos, rot, eye):
        """World positions of a part's marks. A round part adds the four corners of its outline, which depend on where the camera stands."""
        p = pos + rot.apply(self.parts[name][1])
        if name not in self.round:
            return p
        side = np.cross(p[1] - p[0], p - eye)
        side *= self.round[name] / (np.linalg.norm(side, axis=1, keepdims=True) + 1e-9)
        return np.concatenate([p, p + side, p - side])

    def truth(self, eye):
        """World position of every mark for a camera at `eye`, from the simulator. For labels only."""
        d = self.w.sim()[1]
        out = [self.spots(k, d.xpos[b], Rotation.from_matrix(d.xmat[b].reshape(3, 3)), eye) for k, (b, _) in self.parts.items()]
        return np.concatenate(out + [d.site('table_top').xpos + self.table[1]] + ([self.robot()] if self.moved else []))

    def camera(self, name):
        """Position, axes and focal length in cells. A wrist camera moves with the flange, which the arm's own joints give."""
        m, d = self.w.sim()
        c = m.camera(name).id
        return d.cam_xpos[c].copy(), d.cam_xmat[c].reshape(3, 3).copy(), GRID / 2 / np.tan(np.radians(m.cam_fovy[c]) / 2)

    def known(self, name):
        """The camera as the eye may know it: the moved one has to be worked out from pictures."""
        return self.found if name == self.moved else self.camera(name)

    def shoot(self, name):
        """What the benchmark's policy would be shown, averaged 2 x 2, as (160, 160, 12) bytes."""
        img = self.w.shot(name, SHOT).astype(np.uint16)
        img = (img[::2, ::2] + img[1::2, ::2] + img[::2, 1::2] + img[1::2, 1::2] + 2) // 4
        return img.reshape(GRID, 2, GRID, 2, 3).transpose(0, 2, 1, 3, 4).reshape(GRID, GRID, 12).astype(np.uint8)


def project(points, cam):
    """World points to (column, row) in cells, and depth."""
    pos, axes, f = cam
    p = (points - pos) @ axes
    z = np.maximum(-p[..., 2], 1e-3)
    return np.stack([GRID / 2 + f * p[..., 0] / z, GRID / 2 - f * p[..., 1] / z], -1), -p[..., 2]


# ---- the network -----------------------------------------------------------------------------------------------------
WIDTH = (32, 64, 96, 128)                  # channels at 80, 40, 20 and 10 cells a side


def start(rng, marks, cams):
    r, p = np.random.default_rng(rng), {}

    def conv(name, a, b, k=3):
        p[name] = r.normal(0, (2 / (k * k * a)) ** .5, (k, k, a, b)).astype(np.float32)
        p[name + 'b'] = np.zeros(b, np.float32)
    conv('in', 48 + 2, WIDTH[0])
    for i, w in enumerate(WIDTH):
        p[f'cam{i}'] = np.zeros((cams, w), np.float32)
        conv(f'd{i}a', w, w), conv(f'd{i}b', w, w)
        if i + 1 < len(WIDTH):
            conv(f'down{i}', w, WIDTH[i + 1])
            conv(f'up{i}', WIDTH[i + 1], w, 1), conv(f'u{i}', w, w)
    conv('out', WIDTH[0], 4 * marks, 1)
    conv('gone', WIDTH[-1], marks, 1)
    p['out'] *= .1
    p['gone'] *= .1
    return p


def forward(p, x, cam):
    """Heat maps (batch, rows, columns, marks) and, per mark, a score for 'not in the picture'."""
    import jax
    import jax.numpy as jnp

    def conv(name, x, stride=1):
        return jax.lax.conv_general_dilated(x, p[name], (stride, stride), 'SAME', dimension_numbers=('NHWC', 'HWIO', 'NHWC')) + p[name + 'b']

    def norm(x):
        return x / jnp.sqrt(jnp.mean(x * x, axis=(1, 2, 3), keepdims=True) + 1e-5)
    b, half = len(x), GRID // 2                     # fold 2 x 2 neighbours into channels: a quarter of the work, no detail lost
    x = x.reshape(b, half, 2, half, 2, 12).transpose(0, 1, 3, 2, 4, 5).reshape(b, half, half, 48)
    at = jnp.linspace(-1, 1, half)
    yx = jnp.stack(jnp.meshgrid(at, at, indexing='ij'), -1)
    x = jnp.concatenate([x, jnp.broadcast_to(yx, (b, half, half, 2))], -1)
    x, keep = conv('in', x), []
    for i in range(len(WIDTH)):
        y = jax.nn.relu(norm(conv(f'd{i}a', x)) + p[f'cam{i}'][cam][:, None, None])
        x = x + conv(f'd{i}b', y)
        if i + 1 < len(WIDTH):
            keep.append(x)
            x = jax.nn.relu(norm(conv(f'down{i}', x, 2)))
    gone = conv('gone', x).mean((1, 2))
    for i in reversed(range(len(WIDTH) - 1)):
        y = conv(f'up{i}', x)
        y = jnp.repeat(jnp.repeat(y, 2, 1), 2, 2) + keep[i]
        x = y + conv(f'u{i}', jax.nn.relu(norm(y)))
    x = conv('out', jax.nn.relu(norm(x)))
    x = x.reshape(b, half, half, 2, 2, -1).transpose(0, 1, 3, 2, 4, 5).reshape(b, GRID, GRID, -1)
    return x, gone


def read(heat, gone):
    """Mark positions (column, row) in cells, their spread, and how much of the belief sits at the peak."""
    n = heat.shape[-1]
    flat = heat.reshape(-1, n).astype(np.float64)
    top = np.maximum(flat.max(0), gone)
    prob = np.exp(flat - top)
    prob /= prob.sum(0) + np.exp(gone - top)
    prob = prob.reshape(GRID, GRID, n)
    where, spreads, sure = np.zeros((n, 2)), np.zeros(n), np.zeros(n)
    for k in range(n):
        r, c = np.unravel_index(np.argmax(prob[..., k]), (GRID, GRID))
        r0, c0 = max(0, r - 4), max(0, c - 4)
        w = prob[r0:r + 5, c0:c + 5, k]
        sure[k] = w.sum()
        w = w / max(w.sum(), 1e-9)
        rows, cols = np.arange(w.shape[0]) + r0 + .5, np.arange(w.shape[1]) + c0 + .5
        x, y = (w.sum(0) * cols).sum(), (w.sum(1) * rows).sum()
        where[k] = x, y
        spreads[k] = np.sqrt(((w.sum(0) * (cols - x) ** 2).sum() + (w.sum(1) * (rows - y) ** 2).sum()) / 2)
    return where, spreads, sure


# ---- marks to poses --------------------------------------------------------------------------------------------------
def crossing(views):
    """The point nearest to several sight lines: views = [(cam, (column, row), weight)]."""
    A, b = np.zeros((3, 3)), np.zeros(3)
    for (pos, axes, f), (x, y), w in views:
        ray = axes @ np.array([(x - GRID / 2) / f, -(y - GRID / 2) / f, -1.0])
        ray /= np.linalg.norm(ray)
        P = w * (np.eye(3) - np.outer(ray, ray))
        A, b = A + P, b + P @ pos
    return np.linalg.solve(A + 1e-9 * np.eye(3), b)


def settle(scene, root, views, guess, loose=(.1, 1., 1.)):
    """Best pose of one tree of parts. views = [(cam, where, weight)], guess = (pos, rotation, joint readings), loose = how far to stray."""
    pos0, rot0, bends0 = guess
    m, (names, joints) = scene.w.sim()[0], scene.trees[root]
    size = np.array([.02 if m.jnt_type[j] == mujoco.mjtJoint.mjJNT_SLIDE else .3 for j in joints])
    low = np.array([m.jnt_range[j][0] if m.jnt_limited[j] else -np.inf for j in joints])
    high = np.array([m.jnt_range[j][1] if m.jnt_limited[j] else np.inf for j in joints])
    stiff = 1 / np.r_[[loose[0]] * 3, [loose[1]] * 3, size * 3 * loose[2]]

    at = scene.limbs(root, pos0, rot0, bends0)
    pivot = np.concatenate([at[k][0] + at[k][1].apply(scene.parts[k][1]) for k in names]).mean(0)   # turn about the middle of the marks

    def place(v):
        turn = Rotation.from_rotvec(v[3:6])
        return pivot + turn.apply(pos0 - pivot) + v[:3], turn * rot0, bends0 + v[6:]

    def miss(v):
        pos, rot, bends = place(v)
        at = scene.limbs(root, pos, rot, bends)
        out = [((project(np.concatenate([scene.spots(k, *at[k], cam[0]) for k in names]), cam)[0] - where) * w[:, None]).ravel()
               for cam, where, w in views]
        return np.concatenate(out + [v * stiff, (np.clip(bends, low, high) - bends) / (size + 1e-9) * 30])
    fit = least_squares(miss, np.zeros(6 + len(joints)), loss='soft_l1', max_nfev=40, x_scale=np.r_[[.01] * 3, [.1] * 3, size / 3])
    return place(fit.x), fit.cost / max(1, sum((w > 0).sum() for *_, w in views))


class Fitter:
    """Turns the marks found in one set of pictures into poses, starting from the last ones."""

    def __init__(self, scene, usual):
        self.scene, self.usual = scene, usual           # usual: {part: (pos, quat)} averaged over practice resets
        self.last, self.wrists = {}, {}                 # last pose of every part and of every wrist camera

    def __call__(self, seen):
        """seen = [(cam, where, spread, sure)] for one instant -> ({name: (pos, quat)}, {name: bool}, table height)"""
        scene, poses, good = self.scene, {}, {}
        least, firmly = (SURE, FIRM) if scene.follow else (.3, .5)
        wrists = {c: scene.camera(c) for c in scene.cams if c.startswith('handcam')} if scene.follow else {}
        for root, (names, joints) in scene.trees.items():
            if root in self.last and wrists:                # it may have gone along with a hand since the last look
                self.last[root] = self.along(root, names, seen, wrists)
            s, views = np.concatenate([np.arange(scene.n)[scene.slices[k]] for k in names]), []
            for cam, where, wide, sure in seen:
                vague = scene.follow and scene.found is not None and cam[0] is scene.found[0]
                w = np.where(sure[s] > least, sure[s], 0) / np.hypot(wide[s], SLACK if vague else .25)
                own_hand = any(np.array_equal(cam[0], x[0]) for x in wrists.values())   # its fingers are always in the way, and it learned to see past them
                if scene.moved and root in self.last and not own_hand:   # where the arm is in the way, the eye guesses: lean on the last look instead
                    at = scene.limbs(root, *self.last[root])
                    w = np.where(scene.behind(np.concatenate([scene.spots(k, *at[k], cam[0]) for k in names]), cam[0]) > ARM_GAP, HIDDEN, 1) * w
                if w.max() > 0:
                    views.append((cam, where[s], w))
            few = FEW if scene.follow and root in self.last else 6
            strong, a = np.array([sum(v[2][k] > firmly for v in views) for k in range(len(s))]), 0
            for k in names:
                n = scene.slices[k].stop - scene.slices[k].start
                good[k], a = bool(strong[a:a + n].sum() >= min(few, 2 * n)), a + n
            guess = self.last.get(root)
            first = guess is None
            if first:
                usual = {k: self.usual[k] for k in names}
                guess = np.array(self.usual[root][0]), Rotation.from_quat(self.usual[root][1], scalar_first=True), \
                    np.array([bend(scene.w.sim()[0], j, usual) for j in joints])
            if strong.sum() >= min(few, 2 * len(s)):
                firm = np.concatenate([np.arange(scene.slices[k].stop - scene.slices[k].start) < len(scene.parts[k][1]) for k in names])
                both = np.flatnonzero((strong >= 2) & firm)
                at = scene.limbs(root, np.zeros(3), Rotation.identity(), guess[2])
                own = np.concatenate([scene.spots(k, *at[k], np.zeros(3) + 9) for k in names])
                if len(both) >= 4 and len(s) > 4:       # start from marks two cameras agree on
                    far = np.array([crossing([(c, w[k], q[k] ** 2) for c, w, q in views if q[k] > firmly]) for k in both])
                    mid, centre = far.mean(0), own[both].mean(0)
                    rot = Rotation.align_vectors(far - mid, own[both] - centre)[0]
                    if np.linalg.norm(rot.apply(own[both] - centre) + mid - far, axis=1).mean() < .03:
                        guess = mid - rot.apply(centre), rot, guess[2]
                near = (STILL, STILL * 10, 1.) if scene.moved and not first else (.1, 1., 1.)
                best, cost = settle(scene, root, views, guess, near)
                if cost > SHAKY and len(s) > 4:             # a poor fit: one camera can mistake front for back, so try other turns
                    for turn in (0,) * scene.follow + (60, 120, 180, 240, 300):
                        turn = Rotation.from_euler('z', turn, degrees=True)
                        mid = guess[0] + guess[1].apply(own.mean(0))
                        other = settle(scene, root, views, (mid + turn.apply(guess[0] - mid), turn * guess[1], guess[2]), (.3, 3., 3.))
                        best, cost = min((best, cost), other, key=lambda f: f[1])
                if scene.moved and cost > LOST:         # the marks do not fit this shape in any pose: do not claim to see it
                    good |= {k: False for k in names}
                else:
                    self.last[root] = guess = best
            for k, (pos, rot) in scene.limbs(root, *guess).items():
                poses[k] = pos, rot
        out, sight = {}, {}
        for b, (home, pos, rot) in scene.fixed.items():
            p0, r0 = poses[scene.names[home]]
            out[scene.names[b]], sight[scene.names[b]] = (p0 + r0.apply(pos), (r0 * rot).as_quat(scalar_first=True)), good[scene.names[home]]
        s, z0 = self.scene.slices['table'], self.usual['table']
        num = den = 0
        for cam, where, wide, sure in seen:
            spot = self.scene.table[1] + self.usual['spot'] + [0, 0, z0]
            (a, deep), b = project(spot, cam), project(spot + [0, 0, .01], cam)[0]
            w = np.where(sure[s] > .3, sure[s], 0) / np.hypot(wide[s], .25)
            slope = (b - a) / .01
            off = (slope * (where[s] - a)).sum(1) / np.maximum((slope ** 2).sum(1), 1e-9)
            # beside or behind the lens a mark's slope explodes: one such misread outweighed all others, for the whole episode
            w = np.where((deep > NEAR) & (np.abs(off) < TABLE_RANGE), w, 0)
            num, den = num + (w[:, None] ** 2 * slope * (where[s] - a)).sum(), den + (w[:, None] ** 2 * slope ** 2).sum()
        if den > 0:
            old = self.last.get('table', (z0, 0.0))
            self.last['table'] = ((old[0] * old[1] + (z0 + num / den) * den) / (old[1] + den), old[1] + den)
        self.wrists = wrists
        return out, sight, float(self.last.get('table', (z0, 0))[0])

    def along(self, root, names, seen, wrists):
        """The last pose, or the last pose carried along by a hand, whichever fits this look best."""
        scene, (pos, rot, bends) = self.scene, self.last[root]
        s, options = np.concatenate([np.arange(scene.n)[scene.slices[k]] for k in names]), [(pos, rot, bends)]
        for c, (p1, a1, _) in wrists.items():
            if c in self.wrists:
                p0, a0, _ = self.wrists[c]
                turn = Rotation.from_matrix(a1 @ a0.T)
                options.append((p1 + turn.apply(pos - p0), turn * rot, bends))

        def misfit(option):
            at, total = scene.limbs(root, *option), 0.
            for cam, where, _, sure in seen:
                off = project(np.concatenate([scene.spots(k, *at[k], cam[0]) for k in names]), cam)[0] - where[s]
                total += (np.where(sure[s] > .3, sure[s], 0) * np.minimum(np.linalg.norm(off, axis=1), 10)).sum()     # one bad mark has a limited say
            return total
        return min(options, key=misfit)


class Finder:
    """Works out where the moved camera stands from the robot's own marks, the table's, and the things that the
    other cameras can place without it, over the looks of one episode."""

    def __init__(self, scene, usual):
        self.scene, self.usual, self.looks, self.v, self.start = scene, usual, deque(maxlen=12), None, None
        m = scene.w.sim()[0]
        self.f = GRID / 2 / np.tan(np.radians(m.cam_fovy[m.camera(scene.moved).id]) / 2)

    def place(self, v, start):
        return start[0] + v[:3], (Rotation.from_rotvec(v[3:6]) * start[1]).as_matrix(), self.f

    def solve(self, start, v, tries):
        points, where, w = (np.concatenate(x) for x in zip(*self.looks))
        flat = np.concatenate([np.arange(len(x[0])) < 9 for x in self.looks])[:, None] * [0, 0, 1.]     # the table's height is unknown too

        def miss(v):
            return np.append(((project(points + flat * v[6], self.place(v, start))[0] - where) * w[:, None]).ravel(), v[6] / .03)
        fit = least_squares(miss, v, loss='soft_l1', max_nfev=tries, x_scale=[.1] * 3 + [.1] * 3 + [.02])
        return fit.x, fit.cost / max(1, (w > 0).sum())

    def __call__(self, where, wide, sure, things={}, good={}):
        s = self.scene
        if len(where) < s.n:                            # an eye that never learned the robot's marks: believe the camera has not moved
            return self.usual_place()
        pick = np.r_[s.slices['table'], s.slices['robot']]
        w = np.where(sure[pick] > .3, sure[pick], 0) / np.hypot(wide[pick], .25)
        table = s.table[1] + self.usual['spot'] + [0, 0, self.usual['table']]
        points, at, w = [table, s.robot()], [where[pick]], [w]
        for k, (b, own) in s.parts.items():
            if good.get(k):
                i, (pos, rot) = np.arange(len(own)) + s.slices[k].start, things[k]
                points.append(pos + Rotation.from_quat(rot, scalar_first=True).apply(own))
                at.append(where[i]), w.append(THINGS * np.where(sure[i] > .3, sure[i], 0) / np.hypot(wide[i], .25))
        points, at, w = map(np.concatenate, (points, at, w))
        self.looks.append((points, at, w))
        if (w > 0).sum() < 6 and self.v is None:
            return None
        cost = np.inf
        if self.v is not None:
            self.v, cost = self.solve(self.start, self.v, 10)
        if cost > LOST:                                 # start again from places the camera stood in during practice
            for pos, quat in self.usual['stands']:
                start = np.array(pos), Rotation.from_quat(quat, scalar_first=True)
                v, c = self.solve(start, np.zeros(7), 30)
                if c < cost:
                    self.start, self.v, cost = start, v, c
        return self.place(self.v, self.start) if cost < LOST else None

    def usual_place(self):
        pos, axes = self.scene.w.unmoved
        return pos, axes, self.f


class PixelEyes:
    """Stands in for Eyes in worlds.DexJoCo. Takes a set of pictures every `every` ticks; poses arrive `late` ticks after."""

    def __init__(self, world, every=6, late=4):
        os.environ.setdefault('XLA_FLAGS', '--xla_cpu_multi_thread_eigen=false intra_op_parallelism_threads=1')
        import jax
        file = np.load(HOME / world.task / os.environ.get('FM_EYE', 'eye-full.npz' if world.full else 'eye.npz'))
        self.net = {k: file[k].astype(np.float32) for k in file.files if k != 'usual'}
        self.usual = json.loads(str(file['usual']))
        self.scene, self.every, self.late = Scene(world), every, late
        self.run = jax.jit(forward)
        self.begin()

    def begin(self):
        self.fit, self.queue, self.shown, self.tick = Fitter(self.scene, self.usual), deque(), None, 0
        self.finder = Finder(self.scene, self.usual) if self.scene.moved else None
        self.rest = Fitter(self.scene, self.usual)      # the same, from the cameras that do not move

    def glance(self):
        cams = self.scene.cams
        x = np.stack([self.scene.shoot(c) for c in cams]).astype(np.float32) / 255 - .5
        heat, gone = map(np.asarray, self.run(self.net, x, np.arange(len(cams))))
        seen = [read(heat[i], gone[i]) for i in range(len(cams))]
        return self.place(seen)

    def place(self, seen):
        """From the marks read in each camera's picture to poses."""
        cams, scene = self.scene.cams, self.scene
        if self.finder:
            k = cams.index(scene.moved)
            things, good, _ = self.rest([(scene.camera(c), *x) for c, x in zip(cams, seen) if c != scene.moved])
            scene.found = self.finder(*seen[k], things, good)
        return self.fit([(scene.known(c), *x) for c, x in zip(cams, seen) if scene.known(c) is not None])

    def __call__(self):
        if self.tick % self.every == 0:
            self.queue.append((self.tick + self.late, self.glance()))
        if self.shown is None:
            self.shown = self.queue[0][1]
        while self.queue and self.queue[0][0] <= self.tick:
            self.shown = self.queue.popleft()[1]
        self.tick += 1
        return self.shown


def bend(m, joint, poses):
    """A hinge or slide reading from the two bodies it joins."""
    b = int(m.jnt_bodyid[joint])
    pos, rot = np.array(poses[m.body(b).name][0]), Rotation.from_quat(poses[m.body(b).name][1], scalar_first=True)
    up = int(m.body_parentid[b])
    if m.body(up).name in poses:
        p0, r0 = np.array(poses[m.body(up).name][0]), Rotation.from_quat(poses[m.body(up).name][1], scalar_first=True)
    else:
        p0, r0 = np.zeros(3), Rotation.identity()
    rel, home = r0.inv() * rot, Rotation.from_quat(m.body_quat[b], scalar_first=True)
    axis = m.jnt_axis[joint]
    if m.jnt_type[joint] == mujoco.mjtJoint.mjJNT_SLIDE:
        return float((r0.inv().apply(pos - p0) - m.body_pos[b]) @ home.apply(axis))
    return float((home.inv() * rel).as_rotvec() @ axis)


# ---- practice: gather pictures, learn, check -------------------------------------------------------------------------
KEPT = {}
FULL = '--full' in sys.argv
TAIL = '-full' if FULL else ''


def practice(job):
    """One practice episode: a picture from a random camera every few ticks, with the marks' true places."""
    task, body, seed, full = job
    from run import Loop, load, plain
    from types import SimpleNamespace
    from worlds import make
    rng = np.random.default_rng(seed)
    kw = {'eyes': 'camera', 'touch': False, 'blur': float(rng.choice([.5, 1, 3, 6])), 'hinges': True, 'full': full}
    if task not in KEPT:                            # loading a model takes seconds and memory: one per process
        KEPT[task] = make(task, **kw)
        KEPT[task].scene = Scene(KEPT[task])
    world, mind, loop = KEPT[task], load(body)(), Loop()
    world.blur, scene = kw['blur'], world.scene
    obs, done, out = world.reset(seed), False, []
    mind.reset(obs, SimpleNamespace(dt=world.dt, limit=world.limit, task=task))
    first = {k: [x.tolist() for x in (world.sim()[1].xpos[b], world.sim()[1].xquat[b])] for k, (b, _) in scene.parts.items()}
    first |= {'table': float(world.sim()[1].site('table_top').xpos[2]), 'spot': (world.sim()[1].site('table_top').xpos * [1, 1, 0]).tolist()}
    if full:
        c = world.sim()[0].camera(scene.moved)
        first['stand'] = [c.pos.tolist(), c.quat.tolist()]
    wait, nudge = int(os.environ.get('FM_AFTER', 0)), np.zeros(3)     # FM_AFTER: start taking pictures at this step, for a stage that few show
    if wait:
        wait += int(rng.integers(0, 60))
    while not done and len(out) < 30:          # spread to about step 700, so that the end of a long task is in the pictures too
        if world.t >= wait:
            often = np.array([2. if c == scene.moved else 1. for c in scene.cams])      # the moved camera needs the most practice
            for c in rng.choice(len(scene.cams), min(2, len(scene.cams)), False, often / often.sum()):
                cam = scene.camera(scene.cams[c])
                where, depth = project(scene.truth(cam[0]), cam)
                where[depth < .02] = -99
                out.append((scene.shoot(scene.cams[c]), int(c), where.astype(np.float32)))
            wait = world.t + int(rng.integers(5, 90))
        try:
            state = plain(mind.sense(obs))      # once a tick, as in run.py: a body may count its senses
            loop.tick(state, mind.propose)
            act = np.asarray(mind.move(obs, loop.pending.get(state.get('subject', '')))).copy()
        except Exception:
            break
        if world.t % 40 == 0:                       # shake the hand now and then, so that not every picture shows a good episode
            nudge, arm = rng.normal(0, .03, 3) * (rng.random() < .3), 23 * int(rng.integers(getattr(world, 'two', False) + 1))
        act[arm:arm + 3] += nudge
        obs, done, _ = world.step(act)
    return out, first


def gather(task, bodies, total=9000):
    from multiprocessing import get_context
    DATA.mkdir(parents=True, exist_ok=True)
    began, n, firsts, pics, cams, spots = time.time(), 0, [], None, [], []
    if (DATA / f'{task}{TAIL}.npz').exists():             # carry on from an earlier, interrupted or smaller, round
        old = np.load(DATA / f'{task}{TAIL}.npz')
        n, firsts, cams, spots = int(old['n']), json.loads(str(old['firsts'])), list(old['cam']), list(old['where'])
        had = np.load(DATA / f'{task}{TAIL}.npy', mmap_mode='r')
        if len(had) < total:
            pics = np.lib.format.open_memmap(DATA / f'{task}{TAIL}.new.npy', 'w+', np.uint8, (total, *had.shape[1:]))
            pics[:n] = had[:n]
            (DATA / f'{task}{TAIL}.new.npy').rename(DATA / f'{task}{TAIL}.npy')
        else:
            pics = np.load(DATA / f'{task}{TAIL}.npy', mmap_mode='r+')
    jobs = [(task, bodies[i % len(bodies)], 100000 + len(firsts) + i, FULL) for i in range(total // 4)]
    with get_context('spawn').Pool(os.cpu_count()) as pool:
        for out, first in pool.imap_unordered(practice, jobs):
            firsts.append(first)
            for img, c, where in out:
                if pics is None:
                    pics = np.lib.format.open_memmap(DATA / f'{task}{TAIL}.npy', 'w+', np.uint8, (total, *img.shape))
                if n < total:
                    pics[n] = img
                    cams.append(c), spots.append(where)
                    n += 1
            if len(firsts) % 20 == 0 or n >= total:
                note(task, n, cams, spots, firsts)
                print(n, 'pictures', len(firsts), 'episodes', round(time.time() - began), 's', flush=True)
            if n >= total:
                pool.terminate()
                break


def note(task, n, cams, spots, firsts):
    usual = {k: [np.mean([f[k][0] for f in firsts], 0).tolist(), np.median([f[k][1] for f in firsts], 0).tolist()]
             for k in firsts[0] if k not in ('table', 'spot', 'stand')}
    for k in usual:
        usual[k][1] = (np.array(usual[k][1]) / np.linalg.norm(usual[k][1])).tolist()
    usual |= {'table': float(np.mean([f['table'] for f in firsts])), 'spot': firsts[0]['spot']}
    if 'stand' in firsts[0]:                        # a dozen places far apart, to start the search from
        stands = np.array([f['stand'][0] for f in firsts])
        usual['stands'] = [firsts[int(np.argmin(np.linalg.norm(stands - p, axis=1)))]['stand'] for p in spread(stands, 12)]
    np.savez(DATA / f'{task}{TAIL}.npz', cam=np.array(cams), where=np.array(spots), usual=json.dumps(usual), firsts=json.dumps(firsts), n=n)


def learn(task, minutes=30, begin=None, batch=8, rate=2e-3):
    import jax
    import jax.numpy as jnp
    import optax
    pics, info = np.load(DATA / f'{task}{TAIL}.npy', mmap_mode='r'), np.load(DATA / f'{task}{TAIL}.npz')
    n, cam, where = int(info['n']), info['cam'], info['where']
    held = min(400, n // 10)                         # the last episodes are kept aside
    net = start(0, where.shape[1], int(cam.max()) + 1)
    def save(p):
        (HOME / task).mkdir(exist_ok=True)
        np.savez_compressed(HOME / task / f'eye{TAIL}.npz', usual=str(info['usual']), **{k: np.asarray(a).astype(np.float16) for k, a in p.items()})
    if begin:                                       # borrow a neighbour's eye; its last layers are for other marks
        old = np.load(begin)
        net |= {k: old[k].astype(np.float32) for k in net if k in old.files and old[k].shape == net[k].shape
                and (Path(begin).resolve().parent.name == task or not k.startswith(('out', 'gone', 'cam')))}
    into = ((where >= 0) & (where < GRID)).all(-1)

    def loss(p, x, c, w, ok):
        heat, gone = forward(p, x, c)
        b, k = heat.shape[0], heat.shape[-1]
        logp = jax.nn.log_softmax(jnp.concatenate([heat.reshape(b, -1, k), gone[:, None]], 1), 1)
        at = jnp.arange(GRID) + .5
        gx = jnp.exp(-(at[None, :, None] - w[:, None, :, 0]) ** 2 / 2)      # (batch, columns, marks)
        gy = jnp.exp(-(at[None, :, None] - w[:, None, :, 1]) ** 2 / 2)
        goal = gy[:, :, None] * gx[:, None]
        goal = goal / (goal.sum((1, 2), keepdims=True) + 1e-6)
        hit = -(goal * logp[:, :-1].reshape(b, GRID, GRID, k)).sum((1, 2))
        return jnp.where(ok, hit, -logp[:, -1]).mean()

    @jax.jit
    def step(p, s, x, c, w, ok, lr):
        v, g = jax.value_and_grad(loss)(p, x, c, w, ok)
        u, s = opt.update(g, s, p)
        return optax.apply_updates(p, jax.tree.map(lambda a: a * lr, u)), s, v
    opt = optax.chain(optax.clip_by_global_norm(1.), optax.adamw(1., weight_decay=1e-4))
    state, rng, slow = opt.init(net), np.random.default_rng(0), {k: np.array(v) for k, v in net.items()}
    quick, began, i, seen = jax.jit(forward), time.time(), 0, []

    def score(p):
        off = [[] for _ in range(int(cam.max()) + 1)]
        for a in range(n - held, n, 16):
            j = np.arange(a, min(n, a + 16))
            heat, gone = map(np.asarray, quick(p, pics[j].astype(np.float32) / 255 - .5, cam[j]))
            for q, h, g in zip(j, heat, gone):
                off[cam[q]].append(np.where(into[q], np.linalg.norm(read(h, g)[0] - where[q], axis=1), np.nan))
        return [round(float(np.nanmedian(o)), 2) for o in off if o], [round(float(np.nanquantile(o, .9)), 2) for o in off if o]
    while (spent := (time.time() - began) / 60 / minutes) < 1:
        j = np.sort(rng.choice(n - held, batch, False))
        x = pics[j].astype(np.float32) / 255
        x = x * rng.uniform(.85, 1.15, (batch, 1, 1, 1)) + rng.uniform(-.05, .05, (batch, 1, 1, 1)) - .5
        lr = rate * min(1, i / 100) * (.5 + .5 * np.cos(np.pi * spent)) + 1e-6
        net, state, v = step(net, state, x.astype(np.float32), cam[j], where[j], into[j], lr)
        i += 1
        if i % 20 == 0:
            slow = {k: s + (1 - .97 ** 2) * (np.asarray(net[k]) - s) for k, s in slow.items()} if i > 200 else {k: np.array(a) for k, a in net.items()}
        seen.append(float(v))
        if i % 200 == 0:
            print(i, f'{(time.time() - began) / 60:.1f} min', 'loss', round(np.mean(seen[-200:]), 3), flush=True)
        if i % 1000 == 0:
            print('   kept-aside error in cells (1 cell = 4 px of 640), median and p90 per camera:', *score(slow), flush=True)
            save(slow)
    print('final', i, 'steps', *score(slow))
    save(slow)


def compare(job):
    task, body, seed, full = job
    from run import Loop, load, plain
    from types import SimpleNamespace
    from worlds import make
    gc.collect()
    world, mind, loop = make(task, eyes='pixels', full=full), load(body)(), Loop()
    obs, done, rows = world.reset(seed), False, []
    mind.reset(obs, SimpleNamespace(dt=world.dt, limit=world.limit, task=task))
    eyes, d = world.eyes, world.sim()[1]
    while not done:
        if eyes.queue and eyes.queue[-1][0] == eyes.tick - 1 + eyes.late:      # a set of pictures was taken at this very state
            poses, good, table = eyes.queue[-1][1]
            for k, (b, _) in eyes.scene.parts.items():
                turn = Rotation.from_quat(poses[k][1], scalar_first=True).inv() * Rotation.from_quat(d.xquat[b], scalar_first=True)
                rows.append((k, good[k], 1000 * np.linalg.norm(poses[k][0] - d.xpos[b]), np.degrees(turn.magnitude())))
            if eyes.scene.moved:
                (p0, a0, _), found = eyes.scene.camera(eyes.scene.moved), eyes.scene.found
                rows.append(('moved camera', found is not None, 1000 * np.linalg.norm(found[0] - p0) if found else np.nan,
                             np.degrees(np.arccos(np.clip((np.trace(found[1].T @ a0) - 1) / 2, -1, 1))) if found else np.nan))
            rows.append(('table', True, 1000 * abs(table - d.site('table_top').xpos[2]), 0))
        state = plain(mind.sense(obs))
        loop.tick(state, mind.propose)
        obs, done, win = world.step(mind.move(obs, loop.pending.get(state.get('subject', ''))))
    return seed, win, world.t, rows


def check(task, body, episodes=12):
    from multiprocessing import get_context
    with get_context('spawn').Pool(os.cpu_count()) as pool:
        runs = pool.map(compare, [(task, body, 90000 + i, FULL) for i in range(episodes)])
    rows = [r for *_, x in runs for r in x]
    print('won', sum(r[1] for r in runs), 'of', episodes, 'steps', [r[2] for r in runs])
    for k in dict.fromkeys(r[0] for r in rows):
        mm, deg = np.array([r[2:] for r in rows if r[0] == k and r[1]] or [[np.nan] * 2]).T
        ok = np.mean([r[1] for r in rows if r[0] == k])
        print(f'{k:24} seen {ok:4.0%}   mm: median {np.median(mm):5.1f}  p95 {np.quantile(mm, .95):6.1f}   deg: median {np.median(deg):5.1f}  p95 {np.quantile(deg, .95):6.1f}')


if __name__ == '__main__':
    for v in ('OPENBLAS_NUM_THREADS', 'OMP_NUM_THREADS'):
        os.environ[v] = '1'
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    what, task, *rest = [x for x in sys.argv[1:] if x != '--full']
    if what == 'gather':
        gather(task, rest, int(os.environ.get('FM_PICTURES', 12000 if FULL else 9000)))
    elif what == 'learn':
        learn(task, *([float(rest[0])] + rest[1:2] if rest else []))
    else:
        check(task, rest[0], *(int(x) for x in rest[1:]))
