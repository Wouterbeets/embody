"""Read-only check: did the world receive the K2 timing or just the old trajectory?"""
import argparse
import json
import math
import re
from pathlib import Path

SELECT = re.compile(r'^K2 select (\d+) baseline_ms (\d+) selected_ms (\d+)')


def error(samples, duration):
    # r034 direct launch: 500 Hz smoothstep from K1 to K2 left knee targets.
    def expected(delta):
        t = 2 * delta / duration
        return .34 + (2.72 - .34) * t * t * (3 - 2 * t)
    return math.sqrt(sum((q - expected(dt))**2 for dt, q in samples) / len(samples))


def receipt(states, start, baseline, selected):
    if baseline == selected:
        return 'unchanged'
    samples = []
    last = -1
    for s in states:
        dt = s['tick'] - start
        if not 0 < dt * 2 < min(baseline, selected):
            continue
        a = s['applied']
        if not (s['body']['valid'] and a['active'] and a['cmd_seq'] > last):
            return 'inconclusive'
        last = a['cmd_seq']
        samples.append((dt, a['q'][3]))
    if len(samples) < 6:
        return 'inconclusive'
    old, new = error(samples, baseline), error(samples, selected)
    if new < .01 and new < old / 3:
        return 'matched'
    return 'inconclusive'


def audit(run, revision):
    if not re.fullmatch(r'r\d+', revision):
        raise ValueError('expected a revision like r040')
    picks = []
    with (run / 'view' / f'{revision}.stderr').open() as log:
        for line in log:
            if line.startswith('K2 '):
                print(line.rstrip())
            match = SELECT.match(line)
            if match:
                picks.append(tuple(map(int, match.groups())))
    if not picks:
        return
    states = []
    with (run / 'history' / f'{revision}.jsonl').open() as history:
        for line in history:
            if not line.endswith('\n'):
                break
            s = json.loads(line)['s']
            if any(0 < s['tick'] - t <= 170 for t, _, _ in picks):
                states.append(s)
    for start, old, new in picks:
        print('applied knee samples:', start, receipt(states, start, old, new))


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('run', type=Path)
    p.add_argument('revision')
    args = p.parse_args()
    audit(args.run, args.revision)
