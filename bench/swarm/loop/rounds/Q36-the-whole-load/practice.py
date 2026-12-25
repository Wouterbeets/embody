"""Practice for one motion at a time, each from the state that the motion before really leaves.

    opening(motion, seed)     a world in which the rack was pulled, everything that comes earlier is gone, and (for a put) the thing was really taken
"""
import copy
import functools
import pickle

import mujoco
import numpy as np

import body
import load
import moves
import senses

FULL = mujoco.mjtState.mjSTATE_INTEGRATION
PRACTICE = range(100_000, 100_200)
KEEP, HELD = load.HERE / "openings.pkl", load.HERE / "held.pkl"


@functools.lru_cache(6)
def world(seed, doubt):
    return load.Load(seed, doubt)


def freeze(w):
    s = np.empty(mujoco.mj_stateSize(w.m, FULL))
    mujoco.mj_getState(w.m, w.d, s, FULL)
    return s, w.t


def thaw(seed, doubt, state):
    w = copy.copy(world(seed, doubt))
    w.d.warning.number[:] = 0
    mujoco.mj_setState(w.m, w.d, state[0], FULL)
    mujoco.mj_forward(w.m, w.d)
    w.t, w.ticks, w.fell, w.broke, w.why = state[1], state[1] + 8000, False, False, ""
    return w


def pulled(job):
    seed, side, doubt = job
    w = load.Load(seed, doubt)
    s, p = w.observe(side), moves.HAND["pull"]
    end, sent = body.play(w, body.Path(moves.pull(p, s), s, p["knee"], None, shut=(0, 60, 100, -20, 0, -20, 0)))
    return job, (freeze(w), end, sent, w.out())


_open = _held = None


def after_pull(seed, i, doubt):
    """Just before thing `i` is taken; the things of its side that go first are already gone."""
    global _open
    _open = _open or pickle.loads(KEEP.read_bytes())
    state, end, sent, _ = _open[seed, i // 3, doubt]
    w = thaw(seed, doubt, state)
    line = load.order(w.trial, i // 3)
    for k in line[:line.index(i)]:
        a = w.m.joint(f"thing{k}").qposadr[0]
        w.d.qpos[a:a + 3] = -2 - k, 0, .2
    mujoco.mj_forward(w.m, w.d)
    return w, copy.deepcopy(end), sent


def after_take(seed, kind, doubt=0.):
    """Just before the put: the thing is in the hand, taken by the best motion known (`takes.json`). None if that take failed."""
    global _held
    _held = _held or pickle.loads(HELD.read_bytes())
    if (seed, kind, doubt) not in _held:
        return None
    state, i, taken, end, sent = _held[seed, kind, doubt]
    return thaw(seed, doubt, state), i, taken, copy.deepcopy(end), sent


def pick(kind, seed):
    """Which thing of this kind a practice trial uses, or None."""
    n = [i for i, t in enumerate(load.draw(seed)["things"]) if t["kind"] == kind]
    return n[seed % len(n)] if n else None


def take(w, i, p, end, look=None, reflexes=(), hurry=False):
    t = w.trial["things"][i]
    s = w.observe(t["side"])
    o, c = moves.hand(t["kind"], p)
    z0, racked, best = w.d.xpos[w.things[i]][2], [k for k in range(6) if k != i and w.where(k) == "rack"], [0.]
    seen = [0]

    def watch(w):
        if w.t % 100 == 0 and w.touching(w.things[i], w.links[t["side"]]):
            best[0] = max(best[0], min(1., (w.d.xpos[w.things[i]][2] - z0) / .45))
            seen[0] = w.t
        if look:
            look(w)
        return hurry and path.leg >= 5 and w.t - seen[0] > 200      # a search needn't watch an empty hand stand up
    path = body.Path(moves.take(t, p, s["things"][i], s), s, p["knee"], end, o, c, reflexes)
    end, sent = body.play(w, path, watch)
    held, spoilt = w.where(i) == "held" and w.d.xpos[w.things[i]][2] > .85, [k for k in racked if w.where(k) != "rack"]
    skew = w.upright(i) if t["kind"] == "cup" else 0.               # a glass must hang straight, or it can't be stood on the counter
    good = held and not spoilt and w.standing() and not w.broke and skew < 15
    score = 0. if w.fell or w.broke else .3 * best[0] + .4 * held * max(0., 1 - skew / 60) + .3 * good
    return {"score": score, "success": good, "skew": skew, "fell": w.fell, "broke": w.broke, "spoilt": len(spoilt)}, end, sent


def place(trial, i):
    """The free place on the counter for each of a side's three things: the middle, y toward the working side."""
    return moves.PLACE[i % 3]


def put(w, i, p, taken, spot, end, look=None, reflexes=()):
    t = w.trial["things"][i]
    s, (o, c) = w.observe(t["side"]), moves.hand(t["kind"], taken)
    b, start, near = w.things[i], None, [9.]
    goal = np.array([w.x0 + spot[0], (1, -1)[t["side"]] * spot[1], load.COUNTER_TOP])
    others = {k: w.where(k) for k in range(6) if k != i}

    def watch(w):
        if w.t % 100 == 0:
            near[0] = min(near[0], float(np.linalg.norm(w.d.xpos[b] - goal)))
        if look:
            look(w)
    start = float(np.linalg.norm(w.d.xpos[b] - goal))
    end, sent = body.play(w, body.Path(moves.put(t, p, taken, spot, s), s, p["knee"], end, o, c, reflexes), watch)
    there, spoilt = w.where(i) == "counter", [k for k, v in others.items() if v != w.where(k)]
    good = there and not spoilt and w.standing() and not w.broke
    on = w.d.xpos[b][2] > load.COUNTER_TOP - .01
    score = 0. if w.fell or w.broke else .2 * max(0., 1 - near[0] / start) + .3 * on * (1 - w.upright(i) / 180) + .2 * there + .3 * good
    return {"score": score, "success": good, "fell": w.fell, "broke": w.broke, "spoilt": len(spoilt), "miss": (w.d.xpos[b] - goal)[:2].round(3).tolist()}, end, sent


def play(motion, p, seed, doubt=0., sense=False):
    """One practice trial: the result."""
    what, kind = motion.split("_")
    i = pick(kind, seed)
    w, end, _ = after_pull(seed, i, doubt)
    feel, lower = senses.for_take(sense, w.trial["things"][i]), senses.for_put(sense, w.trial["things"][i])
    if what == "move":                                              # both halves together: a grip is only as good as what can be done with it
        taken = {**moves.HAND[f"take_{kind}"], **{k: v for k, v in p.items() if not k.startswith("put_")}}
        a, end, _ = take(w, i, taken, end, None, feel, hurry=True)
        if w.where(i) != "held" or w.fell or w.broke:
            return {**a, "score": .5 * a["score"], "success": False}
        b = put(w, i, {**moves.HAND[f"put_{kind}"], **{k[4:]: v for k, v in p.items() if k.startswith("put_")}}, taken, place(w.trial, i), end, None, lower)[0]
        return {**b, "score": .5 * a["score"] + .5 * b["score"]}
    if what == "take":
        return take(w, i, {**moves.HAND[motion], **p}, end, None, feel, hurry=True)[0]
    w, i, taken, end, _ = after_take(seed, kind)
    return put(w, i, {**moves.HAND[motion], **p}, taken, place(w.trial, i), end)[0]


if __name__ == "__main__":
    import sys
    from multiprocessing import Pool
    doubt = float(sys.argv[1]) if len(sys.argv) > 1 else 0.
    with Pool(int(sys.argv[2]) if len(sys.argv) > 2 else 4) as pool:
        got = dict(pool.imap_unordered(pulled, [(s, side, doubt) for s in PRACTICE[:120] for side in (0, 1)], 4))
    print(len(got), "openings;", sum(g[3] < .19 for g in got.values()), "racks not out")
    old = pickle.loads(KEEP.read_bytes()) if KEEP.exists() else {}
    KEEP.write_bytes(pickle.dumps({**old, **got}))
