"""Mine actual floor impasses. This is a one-way import; no live controller access."""
import argparse
import collections
import json
import math
from pathlib import Path

import numpy as np
import trials
from physics import Rig, mj


def restore(r, s):
    """Only at the beginning of an independent simulation, never between attempts."""
    r.reset()
    b, d = s['body'], r.data
    quat = np.asarray(b['pelvis_quat'])
    d.qpos[r.bq:r.bq+3] = b['pelvis_pos']
    d.qpos[r.bq+3:r.bq+7] = quat / np.linalg.norm(quat)
    d.qpos[r.qa], d.qvel[r.va] = s['motors']['q'], s['motors']['dq']
    d.qvel[r.bv:r.bv+3], d.qvel[r.bv+3:r.bv+6] = b['pelvis_vel'], b['pelvis_angvel']
    mj.mj_forward(r.model, d)


def observed_contacts(path, ticks, names):
    out = {}
    with path.open('rb') as f:
        for line in f:
            if not line.endswith(b'\n'):
                break
            a = line.split()
            t = int(a[0])
            if t not in ticks or a[1] != b'1' or a[-1] == b'-':
                continue
            pairs = [tuple(map(int, pair.split(':'))) for pair in a[-1].decode().split(',')]
            fixtures = [(g, h) for g, h in pairs if 'floor' not in names[h][1]]
            if fixtures:
                out[t] = fixtures
    return out


def candidates(history, task, limit):
    """Separate falls only after a second of valid upright observations."""
    prev = None
    upright = 0
    fall = None
    windows = {}
    for path in sorted(history.glob('r*.jsonl')):
        with path.open('rb') as f:
            for line in f:
                if not line.endswith(b'\n'):
                    break
                row = json.loads(line)
                s = row['s']
                t = s['tick']
                if t > limit:
                    return windows
                if s['task']['name'] != task or t % 10:
                    continue
                b = s['body']
                if not prev or t != prev[0]['tick'] + 10:
                    upright = 0
                ok = s['valid'] and b['pelvis_pos'][2] >= .60 and b['upright'] > .78
                upright = upright + 1 if ok else 0
                if fall is None and b['pelvis_pos'][2] < .35:
                    fall = t
                if fall and upright == 50:
                    fall = None
                if (fall and t - fall >= 1000 and prev and t - prev[0]['tick'] == 10
                        and prev[0]['ep'] == s['ep'] and s['valid'] and prev[0]['valid']):
                    before, rev = prev
                    first = before['body']
                    speed = math.dist(first['pelvis_vel'], [0]*3) + .2 * math.dist(first['pelvis_angvel'], [0]*3)
                    if (first['pelvis_pos'][2] < .36 and speed < 1.4 and before['applied']['active']
                            and s['applied']['cmd_seq'] > before['applied']['cmd_seq']):
                        windows[before['tick']] = (fall, rev, before, s, speed)
                prev = s, path.stem
    return windows


def validate(r, before, after, pairs):
    restore(r, before)
    if not trials.valid(r):
        return None
    b = before['body']
    measured, _ = r.observe()
    fk = max(math.dist(b[k], measured[k]) for k in ('l_foot', 'r_foot', 'l_hand', 'r_hand'))
    if fk > .025:
        return None
    # Missing: exact fixture positions, solver state, and intervening 500 Hz motor targets.
    # Reject incompatible contact geometry rather than snapping a trapped limb free.
    bodies = r.model.geom_bodyid
    def contact():
        return {(int(bodies[c.geom1]), int(bodies[c.geom2])) for c in r.data.contact}
    seen = contact()
    act = before['applied']
    for _ in range(10):
        r.step(act['q'], act['kp'], act['kd'])
        if not trials.valid(r):
            return None
        seen.update(contact())
    matched = [h for g, h in pairs if (bodies[g], bodies[h]) in seen or (bodies[h], bodies[g]) in seen]
    if not matched:
        return None
    error = math.dist(after['body']['pelvis_pos'], r.data.qpos[r.bq:r.bq+3])
    max_joint = float(max(abs(r.data.qpos[r.qa] - after['motors']['q'])))
    if error > .012 or max_joint > .25:
        return None
    return matched, {'fk_m': fk, 'position_20ms_m': error, 'joint_20ms_rad': max_joint}


def mine(root, run, limit):
    meta = json.loads((root / 'rig/sources.json').read_text())
    names = json.loads((root / 'rig/geometry.json').read_text())
    if not any([x[:2] for x in json.loads(f.read_text()).values()] == names
               for f in (run / 'private').glob('geoms-*.json')):
        raise ValueError('no matching geometry map')
    r = Rig(root / 'rig')
    windows = candidates(run / 'history', meta['task'], limit)
    contacts = observed_contacts(run / 'private/contacts.tsv', windows, names)
    bins = collections.defaultdict(list)
    for t in contacts:
        fall, _, _, _, speed = windows[t]
        bins[fall, (t-fall)//1000].append((speed, t))
    cases = []
    tested = 0
    for key in sorted(bins):
        for speed, t in sorted(bins[key])[:8]:
            fall, rev, s, nxt, _ = windows[t]
            tested += 1
            check = validate(r, s, nxt, contacts[t])
            if check:
                ids, err = check
                cases.append({'fall': fall, 'tick': t, 'revision': rev, 'error': err,
                              'fixtures': sorted({names[i][1] for i in ids}),
                              'state': {k: s[k] for k in ('body', 'motors', 'applied', 'spatial')}})
                break
    counts = collections.Counter(c['fall'] for c in cases)
    if len(counts) < 5:
        raise RuntimeError(f'only {counts} distinct reproducible falls')
    # Assign by whole incident, never by frame. Keep the longest impasse for practice.
    for c in cases:
        i = sorted(counts, key=counts.get, reverse=True).index(c['fall'])
        c['split'] = ('train', 'audit', 'gate', 'train', 'train')[i % 5]
    meta.update(limit=limit, source=run.name, candidate_ticks=len(windows), fixture_ticks=len(contacts),
                bins=len(bins), probes=tested, incidents=dict(counts))
    with (root / 'traps.json').open('x') as f:
        json.dump({'meta': meta, 'cases': cases}, f, allow_nan=False)
    print('accepted', len(cases), 'of', len(bins), 'windows;', len(counts), 'falls; probes', tested)
    for split in ('train', 'gate', 'audit'):
        part = [c for c in cases if c['split'] == split]
        print(split, len(part), collections.Counter(c['fall'] for c in part),
              collections.Counter(k.split('_')[0] for c in part for k in c['fixtures']))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root', type=Path)
    parser.add_argument('run', type=Path)
    parser.add_argument('--through', type=int, required=True)
    args = parser.parse_args()
    mine(args.root, args.run, args.through)
