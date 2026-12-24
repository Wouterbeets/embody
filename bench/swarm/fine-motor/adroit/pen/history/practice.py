"""Practice for the pen: find, for every wanted direction, a string of finger postures that brings the pen there and keeps it.

The pen always starts in the same place and only the wanted direction changes. So practice can work like a climber:
return to a hold it already reached, try one short move from there, and keep the place if it is new or calmer. (The idea is
Go-Explore.) Goals are a 21 x 21 grid. No benchmark seed is ever drawn here. Practice does put the simulator back to
saved states, the way a training run resets. The finished body never does: it only plays the postures.

  python practice.py SECONDS [JOBS]     continues from holds-*.pkl if they are there, then writes moves.npz
"""
import os
import pickle
import sys
import time
from multiprocessing import get_context
from pathlib import Path

for v in ('OPENBLAS_NUM_THREADS', 'OMP_NUM_THREADS'):
    os.environ.setdefault(v, '1')
import numpy as np

HERE = Path(__file__).resolve().parent
G, LAST, QPOS = 21, 185, 1            # QPOS: a saved state is the clock, then the joint angles
A, B = (g.ravel() for g in np.meshgrid(np.linspace(-1, 1, G), np.linspace(-1, 1, G), indexing='ij'))
CENTRE = np.array([0, -.2, .25])


def goals():
    """Unit vectors the benchmark would ask for at each grid point, by its own euler2quat."""
    from gymnasium_robotics.utils.rotations import euler2quat
    from scipy.spatial.transform import Rotation
    return np.array([Rotation.from_quat(euler2quat(np.array([a, b, 0.])), scalar_first=True).as_matrix()[:, 2] for a, b in zip(A, B)])


def sphere(n=500):
    """Directions spread evenly over the whole sphere: the pen may have to go the long way round."""
    z = 1 - 2 * (np.arange(n) + .5) / n
    turn = np.pi * (1 + 5 ** .5) * np.arange(n)
    return np.c_[np.sqrt(1 - z * z) * np.cos(turn), np.sqrt(1 - z * z) * np.sin(turn), z]


class Table:
    """The benchmark's own pen world, with a bookmark."""

    def __init__(self):
        import gymnasium
        import gymnasium_robotics
        import mujoco
        gymnasium.register_envs(gymnasium_robotics)
        self.mj, self.env, self.goals = mujoco, gymnasium.make('AdroitHandPenSparse-v2').unwrapped, goals()
        self.m, self.d = self.env.model, self.env.data
        self.rest = (-self.env.act_mean / self.env.act_rng).astype(np.float32)
        self.spec = mujoco.mjtState.mjSTATE_INTEGRATION
        self.size = mujoco.mj_stateSize(self.m, self.spec)
        self.env.reset(seed=0)

    def save(self):
        x = np.zeros(self.size)
        self.mj.mj_getState(self.m, self.d, x, self.spec)
        return x

    def load(self, x):
        self.mj.mj_setState(self.m, self.d, x, self.spec)
        self.mj.mj_forward(self.m, self.d)

    def play(self, start, posture, ticks, score):
        """Straight line from one posture to the next. score adds up, per goal, the ticks spent there with some margin."""
        e = self.env
        for i in range(1, ticks + 1):
            a = np.clip(np.float32(start + (posture - start) * i / ticks), -1, 1)
            e.do_simulation(e.act_mean + a * e.act_rng, e.frame_skip)
            p = self.d.xpos[e.obj_body_id]
            if p[2] < .17 or np.linalg.norm(p - CENTRE) > .1:
                return None
            axis = self.d.site_xpos[e.obj_t_site_id] - self.d.site_xpos[e.obj_b_site_id]
            axis = axis / np.linalg.norm(axis)
            dot = self.goals @ axis
            if np.linalg.norm(p - CENTRE) < .07:
                score += np.clip((dot - .95) / .02, 0, 1)
        return axis, dot, p.copy(), float(np.linalg.norm(self.d.qvel[-3:]) * .1 + np.linalg.norm(self.d.qvel[-6:-3]))


def climb(job):
    """One climber for a while. nodes: (state, posture, tick, score, moves, speed); best: per goal (ticks held, moves)."""
    file, others, limit, seed = job
    table, rng, began = Table(), np.random.default_rng(seed), time.time()
    cells, best, tries = {}, {}, 0
    for f in [file, *others]:
        if Path(f).exists():
            c, b, n = pickle.loads(Path(f).read_bytes())
            for k, v in c.items():
                cells[k] = sorted(cells.get(k, []) + v, key=lambda x: x[-1])[:1]
            for k, v in b.items():
                if v[0] > best.get(k, (0,))[0]:
                    best[k] = v
            tries += n if f == file else 0
    if not cells:
        cells[(int(np.argmax(ALL @ [1, 0, 0])), 0, -8, 10, 'quick')] = [(table.save(), table.rest, 0, np.zeros(len(A), np.float32), [], 0.)]
    while time.time() - began < limit:
        have = np.array([best.get(k, (0,))[0] for k in range(len(A))])
        poor = np.exp(-have / 15)
        names, spread = list(cells), rng.choice([.03, .1, .25])
        pointing = ALL[[c[0] for c in names]]
        cost = np.array([cells[c][0][-1] for c in names]) * rng.choice([.03, .1, .3])      # calm and early places first
        for _ in range(100):
            want = rng.choice(len(A), p=poor / poor.sum())
            if rng.random() < .15:
                cell = names[rng.integers(len(names))]
            else:                                       # work near a goal that is badly served
                near = pointing @ table.goals[want]
                cell = names[int(np.argmax(near - cost + rng.gumbel(0, spread, len(names))))]
            node = cells[cell][rng.integers(len(cells[cell]))]
            state, start, t, score, moves, _ = node
            if t > LAST - 8:
                continue
            posture = start.copy()
            how = rng.random()
            if how < .25:                               # borrow part of a posture that worked in a place like the goal
                other = cells[names[int(np.argmax(pointing @ table.goals[want] + rng.gumbel(0, .06, len(names))))]][0][1]
                who = rng.random(24) < rng.choice([.3, .6, 1.])
                posture[who] = other[who]
            elif how < .33:                             # freeze: ask for the joint angles the hand has right now
                angle = np.zeros(24) + state[QPOS:QPOS + 24]
                posture = np.clip((angle - table.env.act_mean) / table.env.act_rng, -1, 1).astype(np.float32)
            if how > .4 or how < .12:                   # and change a few joints
                who = rng.random(24) < rng.choice([.08, .2, .5])
                posture[who] += rng.normal(0, rng.choice([.1, .3, .7]), who.sum())
                posture = np.clip(posture, -1, 1)
            ticks = min(int(rng.integers(3, 22)), LAST - t)
            table.load(state)
            score = score.copy()
            tries += 1
            end = table.play(start, posture, ticks, score)
            if end is None:
                continue
            axis, dot, place, speed = end
            line = moves + [(posture, ticks)]
            for k in np.flatnonzero(score > have + .5):
                best[int(k)], have[k] = (float(score[k]), line), score[k]
            k = int(np.argmax(dot))
            name = (int(np.argmax(ALL @ axis)), *(int(v) for v in np.floor(place / .025)))         # where the pen is and points
            # two memories per place: the calmest way to be there, and the quickest. The clock is what runs out first
            node = (table.save(), posture, t + ticks, score, line)
            calm = speed + .002 * (t + ticks) - .01 * min(score[k], 30) * (dot[k] > .95)
            for slot, rank in ((name + ('calm',), calm), (name + ('quick',), .01 * (t + ticks) + .3 * speed)):
                if slot not in cells or rank < cells[slot][0][-1]:
                    cells[slot] = [(*node, rank)]
    tmp = str(file) + '.tmp'
    Path(tmp).write_bytes(pickle.dumps((cells, best, tries)))
    os.replace(tmp, file)
    return tries


ALL, TABLE = sphere(), None


def export(files):
    """The best string of postures per goal, replayed from the start with small random pushes, to know how sure it is."""
    best = {}
    for f in files:
        for k, v in pickle.loads(Path(f).read_bytes())[1].items():
            if v[0] > best.get(k, (0,))[0]:
                best[k] = v
    return best


def replay(job):
    """Play a whole move from the start. Returns the pen's direction at each of the 200 ticks, zero where it is out of place."""
    global TABLE
    if TABLE is None:
        TABLE = Table()
    e, d, path = TABLE.env, TABLE.d, np.zeros((200, 3))
    e.reset(seed=0)
    line = [(TABLE.rest.astype(float), 0)] + [(k.astype(float), n) for k, n in zip(*job) if n]
    script = [a + (b - a) * i / n for (a, _), (b, n) in zip(line, line[1:]) for i in range(1, n + 1)]
    for t in range(200):
        a = np.clip(np.float32(script[min(t, len(script) - 1)]), -1, 1)
        e.do_simulation(e.act_mean + a * e.act_rng, e.frame_skip)
        axis = d.site_xpos[e.obj_t_site_id] - d.site_xpos[e.obj_b_site_id]
        if np.linalg.norm(d.xpos[e.obj_body_id] - CENTRE) < .072:
            path[t] = axis / np.linalg.norm(axis)
    return path


def main():
    limit, jobs = float(sys.argv[1]), int(sys.argv[2]) if len(sys.argv) > 2 else 4
    files, began = [str(HERE / f'holds-{i}.pkl') for i in range(jobs)], time.time()
    with get_context('spawn').Pool(jobs) as pool:
        while time.time() - began < limit:
            tries = pool.map(climb, [(f, [g for g in files if g != f], 40, int(time.time()) + i) for i, f in enumerate(files)], chunksize=1)
            best = export(files)
            held = np.array([best.get(k, (0,))[0] for k in range(len(A))])
            places = len(set().union(*(pickle.loads(Path(f).read_bytes())[0] for f in files)))
            print(f'{time.time() - began:5.0f}s places {places} tries {sum(tries)} goals held >25 {np.mean(held > 25):.2f} any {np.mean(held > 1):.2f} mean {held.mean():.0f}', flush=True)
    best = export(files)
    held = np.array([best.get(k, (0,))[0] for k in range(len(A))])
    longest = max(len(v[1]) for v in best.values())
    keys, ticks = np.zeros((len(A), longest, 24), np.float32), np.zeros((len(A), longest), np.int16)
    for k, (_, line) in best.items():
        for i, (posture, n) in enumerate(line):
            keys[k, i], ticks[k, i] = posture, n
    with get_context('spawn').Pool(jobs) as pool:                 # what the pen did, tick by tick, from the very start
        path = np.array(pool.map(replay, [(keys[k], ticks[k]) for k in range(len(A))]))
    np.savez_compressed(HERE / 'moves.npz', keys=keys, ticks=ticks, path=path.astype(np.float16), rest=Table().rest)
    print(np.array2string(held.reshape(G, G).astype(int), max_line_width=200))


if __name__ == '__main__':
    main()
