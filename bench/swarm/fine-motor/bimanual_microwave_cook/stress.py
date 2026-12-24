"""How much worse can the eyes get before the body fails? Scales the camera tier's error (bias, jitter and delay).

  python stress.py body.py 4 --touch --seeds 100:120
"""
import argparse
import json
import sys
from multiprocessing import get_context
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'kit'))
import run  # noqa: E402
import worlds  # noqa: E402


def episode(job):
    scale, rest = job[0], job[1:]
    plain_noisy, plain_init = worlds.Eyes.noisy, worlds.Eyes.__init__

    def init(self, tier, dt, seed):
        plain_init(self, tier, dt, seed)
        self.late = round(self.late * scale)

    def noisy(self, name, pose):
        """Error of the camera tier, multiplied. Rotation error scales by applying the same turn repeatedly."""
        pos, quat = plain_noisy(self, name, pose)
        R = worlds.Rotation
        true = R.from_quat(pose[1], scalar_first=True)
        turn = (R.from_quat(quat, scalar_first=True) * true.inv()).as_rotvec() * scale
        return pose[0] + (pos - pose[0]) * scale, (R.from_rotvec(turn) * true).as_quat(scalar_first=True)
    worlds.Eyes.__init__, worlds.Eyes.noisy = init, noisy
    try:
        return run.episode(rest)
    finally:
        worlds.Eyes.__init__, worlds.Eyes.noisy = plain_init, plain_noisy


def main():
    a = argparse.ArgumentParser()
    a.add_argument('body')
    a.add_argument('scale', type=float)
    a.add_argument('--touch', action='store_true')
    a.add_argument('--dynamics', action='store_true')
    a.add_argument('--seeds', default='100:120')
    a.add_argument('--jobs', type=int, default=4)
    a.add_argument('--out')
    a = a.parse_args()
    lo, hi = map(int, a.seeds.split(':'))
    kw = {'eyes': 'camera', 'touch': a.touch, 'dynamics': a.dynamics}
    with get_context('spawn').Pool(a.jobs) as pool:
        rows = pool.map(episode, [(a.scale, a.body, 'bimanual_microwave_cook', kw, s, None) for s in range(lo, hi)], 1)
    bets = {}
    for r in rows:
        for k, n in r['bets'].items():
            bets[k] = bets.get(k, 0) + n
    report = {'scale': a.scale, 'sensors': kw, 'seeds': a.seeds, 'episodes': len(rows),
              'success_pct': 100 * sum(r['success'] for r in rows) / len(rows), 'errors': sum(bool(r['error']) for r in rows),
              'median_steps_when_won': sorted([r['steps'] for r in rows if r['success']] or [0])[sum(r['success'] for r in rows) // 2],
              'bets': bets, 'failed': [r['seed'] for r in rows if not r['success']]}
    print(json.dumps(report))
    if a.out:
        Path(a.out).write_text(json.dumps(report | {'rows': rows}, indent=1))


if __name__ == '__main__':
    main()
