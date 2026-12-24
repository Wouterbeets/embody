"""Where does it break? The frozen body with the camera tier's fixed bias multiplied. python stress.py 3 5 8"""
import sys
from collections import Counter
from multiprocessing import get_context
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / 'kit'), str(HERE)]
import run  # noqa: E402
import worlds  # noqa: E402

plain_noise = worlds.Eyes.noisy


def go(job):
    scale, touch, seed = job

    def noisy(self, name, pose):
        fresh = name not in self.bias
        out = plain_noise(self, name, pose)
        if fresh:
            self.bias[name] = tuple(scale * b for b in self.bias[name])
            out = plain_noise(self, name, pose)
        return out
    worlds.Eyes.noisy = noisy
    r = run.episode((str(HERE / 'body.py'), 'bimanual_unlock_ipad', {'eyes': 'camera', 'touch': touch}, seed, None))
    return scale, touch, r['success'], r['error'] or r['info'].get('failure_reason')


if __name__ == '__main__':
    jobs = [(float(s), t, seed) for s in sys.argv[1:] for t in (True, False) for seed in range(20)]
    won, why = Counter(), Counter()
    with get_context('spawn').Pool(4) as pool:
        for s, t, ok, reason in pool.imap(go, jobs):
            won[s, t] += ok
            why[s, t, reason] += not ok
    for s, t in dict.fromkeys(j[:2] for j in jobs):
        lost = {k[2]: n for k, n in why.items() if k[:2] == (s, t) and n}
        print(f'bias x{s:g} ({3 * s:g} mm, {2 * s:g} deg) touch={t}: {won[s, t]}/20', lost)
