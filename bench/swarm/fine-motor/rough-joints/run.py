"""Is touch worth more when joints read imperfectly? Same wander as ../../when-senses-matter/real_bench.py, for a body file given by hand.

    python run.py BODY.py TASK WANDER_RAD FIRST_SEED EPISODES OUT.json       plays rough joints, without and with touch
"""
import json
import os
import sys
from multiprocessing import get_context
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent.parent / 'when-senses-matter'))
import real_bench  # noqa: E402  (also puts ../kit on the path)
import run as kit  # noqa: E402


def play(job):
    body, task, size, touch, seed = job
    os.environ['ROUGH'] = str(size)
    real_bench.roughen(size)
    r = kit.episode((body, task, {'eyes': 'camera', 'touch': touch}, seed, None))
    return dict(seed=seed, rough=size, touch=touch, success=r['success'], error=r['error'], steps=r['steps'])


if __name__ == '__main__':
    body, task, size, first, n, out = str(Path(sys.argv[1]).resolve()), sys.argv[2], float(sys.argv[3]), *map(int, sys.argv[4:6]), sys.argv[6]
    with get_context('spawn').Pool(os.cpu_count(), maxtasksperchild=1) as pool:
        rows = pool.map(play, [(body, task, size, t, s) for s in range(first, first + n) for t in (False, True)], chunksize=1)
    Path(out).write_text(json.dumps(rows, indent=0))
    for t in (False, True):
        print(task, size, 'touch' if t else 'no touch', sum(r['success'] for r in rows if r['touch'] == t), 'of', n)
    print('errors', sum(bool(r['error']) for r in rows))
