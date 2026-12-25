"""Was the tablet really in the hand while each digit was typed? The benchmark's success rule does not ask.

  python held.py [exact|camera|pixels] [touch] [full] [a:b ...]      uses simulator contacts to judge, never to control
"""
import gc
import sys
from multiprocessing import get_context
from pathlib import Path
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / 'kit'), str(HERE)]
from run import CONFIRM, load, plain  # noqa: E402
from embody import Loop  # noqa: E402
from worlds import make  # noqa: E402


def episode(job):
    seed, eyes, touch, full = job
    gc.collect()                            # the last episode's model and pictures sit in a reference cycle
    world = make('bimanual_unlock_ipad', eyes=eyes, touch=touch, full=full)
    model, data = world.sim()
    pad = {model.geom(i).id for i in range(model.ngeom) if model.geom_bodyid[i] in world.things
           and 'stand' not in model.body(model.geom_bodyid[i]).name}
    obs, body, loop, done, win, typed, held = world.reset(seed), load(HERE / 'body.py')(), Loop(), False, False, 0, []
    body.reset(obs, SimpleNamespace(dt=world.dt, limit=world.limit, task=world.task))
    while not done:
        state = plain(body.sense(obs))
        loop.tick(state, body.propose)
        obs, done, win = world.step(body.move(obs, loop.pending.get('hands')))
        if world.info['unlock_index'] > typed:
            typed = world.info['unlock_index']
            left, other = set(), False
            for c in data.contact[:data.ncon]:
                if (c.geom1 in pad) == (c.geom2 in pad):
                    continue
                body_id = model.geom_bodyid[c.geom2 if c.geom1 in pad else c.geom1]
                if body_id in world.robot:
                    left |= {world.feel[body_id]} if world.feel.get(body_id, 'R')[0] == 'L' else set()
                else:
                    other = True
            held.append('Lth' in left and len(left) >= 3 and not other)
    return seed, win, held


if __name__ == '__main__':
    eyes = next((e for e in ('camera', 'pixels') if e in sys.argv), 'exact')
    spans = [a.split(':') for a in sys.argv[1:] if ':' in a]
    seeds = [s for a, b in spans for s in range(int(a), int(b))] or [b + i for b in CONFIRM for i in range(50)]
    with get_context('spawn').Pool(4) as pool:
        rows = pool.map(episode, [(s, eyes, 'touch' in sys.argv, 'full' in sys.argv) for s in seeds], chunksize=1)
    good = sum(w and len(h) == 3 and all(h) for _, w, h in rows)
    print(f'{eyes} touch={"touch" in sys.argv}: unlocked {sum(w for _, w, _ in rows)}/{len(rows)}; '
          f'held off the stand and table by thumb and 2+ fingers at all three digits {good}/{len(rows)}')
    print('exceptions', [r for r in rows if not (r[1] and len(r[2]) == 3 and all(r[2]))])
