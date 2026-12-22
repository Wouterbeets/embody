"""Thin adapter around verbatim 95-line embody.py (master@0aa0c59) with until+void.

Modeled directly on Fable's 40-life ablation winner (/inherit/fable/lean.py):
- Keeps embody.py untouched (95 lines of arbitration).
- Adds dot-path & continuous range/delta predicates for 500 Hz robotics observations.
- Separates the 500 Hz 'body' motor channel from async/disjoint-slot monitors.
- Signals `until: {'end': True}` when a `maintain` invariant breaks (immediate exit).
- Signals `void: {'void': True}` on preemption so preempted skills never poison trust.
"""
from collections import defaultdict

import embody

MARGIN = 0.08


def get_field(state, key):
    """Resolve flat key or dot-separated path (supporting dict keys & list indices)."""
    if key in state:
        return True, state[key]
    if '.' not in key:
        return False, None
    cur = state
    for part in key.split('.'):
        if isinstance(cur, dict):
            if part not in cur:
                return False, None
            cur = cur[part]
        elif isinstance(cur, (list, tuple)):
            try:
                cur = cur[int(part)]
            except (ValueError, IndexError):
                return False, None
        else:
            return False, None
    return True, cur


def _eval_pred(val, spec, base_val=None):
    if isinstance(spec, dict):
        for op, target in spec.items():
            if op == '>=':
                if not (isinstance(val, (int, float)) and not isinstance(val, bool) and val >= target):
                    return False
            elif op == '>':
                if not (isinstance(val, (int, float)) and not isinstance(val, bool) and val > target):
                    return False
            elif op == '<=':
                if not (isinstance(val, (int, float)) and not isinstance(val, bool) and val <= target):
                    return False
            elif op == '<':
                if not (isinstance(val, (int, float)) and not isinstance(val, bool) and val < target):
                    return False
            elif op == '==':
                if val != target:
                    return False
            elif op == '!=':
                if val == target:
                    return False
            elif op == 'approx':
                tol = spec.get('tol', 1e-3)
                if not (isinstance(val, (int, float)) and not isinstance(val, bool) and abs(val - target) <= tol):
                    return False
            elif op == 'tol':
                continue
            elif op == 'delta_ge':
                if base_val is None or not isinstance(val, (int, float)) or (val - base_val) < target:
                    return False
            elif op == 'delta_le':
                if base_val is None or not isinstance(val, (int, float)) or (val - base_val) > target:
                    return False
            elif op == 'in':
                if val not in target:
                    return False
            else:
                return False
        return True
    if isinstance(spec, bool) or isinstance(val, bool):
        return type(val) is type(spec) and val == spec
    if isinstance(spec, (int, float)) and isinstance(val, (int, float)):
        return val == spec
    return type(val) is type(spec) and val == spec


def holds(state, expect, base=None):
    for k, v in expect.items():
        ok, val = get_field(state, k)
        if not ok:
            return False
        if not _eval_pred(val, v, base.get(k) if base else None):
            return False
    return True


def _capture_base(state, expect):
    base = None
    for k, v in expect.items():
        if isinstance(v, dict) and ('delta_ge' in v or 'delta_le' in v):
            ok, val = get_field(state, k)
            if ok and isinstance(val, (int, float)) and not isinstance(val, bool):
                if base is None:
                    base = {}
                base[k] = val
    return base


class LeanLoop:
    def __init__(self):
        self.k = embody.Loop()
        self.open = {}
        self.stats = {
            'ticks': 0, 'bets': 0, 'kept': 0, 'missed': 0,
            'void': 0, 'wakes': 0, 'orphan': 0,
        }

    def _decay_score(self, key, cap=20):
        """Keep score counts bounded to a recent window so repaired skills never stay permanently starved."""
        v = self.k.score[key]
        tot = v[0] + v[1]
        if tot > cap:
            k_new = max(1, int(round(v[0] * cap / tot)))
            m_new = max(1, cap - k_new)
            v[0], v[1] = k_new, m_new

    def trust(self, key):
        kept, missed = self.k.score[key]
        return kept / (kept + missed)

    def trust_summary(self):
        return {
            k: {'trust': round(self.trust(k), 3), 'kept': v[0] - 1, 'missed': v[1] - 1}
            for k, v in sorted(self.k.score.items())
        }

    def held(self, state, p):
        if p.get('maintain'):
            return False
        exp = p['expect']
        if exp == {'valid': True} or exp == {'body.valid': True}:
            return True
        return holds(state, exp)

    def preempted(self, o, group, state):
        cur = o['id']
        if cur not in group:
            return True
        for key, p in group.items():
            if key == cur or self.held(state, p):
                continue
            want = float(p.get('want', 1.0))
            value = want * self.trust(key)
            if o['maintain']:
                if value > o['want'] * self.trust(cur):
                    return True
            elif want >= o['want'] + MARGIN and value > o['want']:
                return True
        return False

    def tick(self, state, propose):
        self.stats['ticks'] += 1
        t = self.stats['ticks']
        groups = {'body': {}}
        gated = set()
        for key, p in (propose(state) or {}).items():
            owns = p.get('owns')
            aux = bool(p.get('async')) or (owns is not None and 'body' not in owns)
            subject = (p.get('channel') or key) if aux else 'body'
            every = int(p.get('every', 1) or 1)
            o = self.open.get(subject)
            if every > 1 and (t % every):
                if o and o['id'] == key:
                    groups.setdefault(subject, {})[key] = p
                    gated.add(key)
                continue
            groups.setdefault(subject, {})[key] = p
        for subject in list(self.open):
            groups.setdefault(subject, {})

        results, body_bet, wake = [], None, None
        for subject, group in groups.items():
            obs = {'subject': subject}
            o = self.open.get(subject)
            for key, p in group.items():
                obs['ok.' + key] = self.held(state, p)
            if o:
                o['age'] += 1
                now = holds(state, o['expect'], o['base'])
                ended = False
                if o['maintain']:
                    o['broke'] = o['broke'] or not now
                    now = (not o['broke']) and (o['age'] >= o['within'])
                    ended = o['broke']
                elif o.get('fail') and holds(state, o['fail']):
                    ended = True  # falsifier: the bet's own stated failure (e.g. a fall mid-strategy) resolves it NOW as a miss
                obs['ok.' + o['id']] = now
                pre = self.preempted(o, group, state)
                if ended:
                    obs['end'] = True
                elif pre:
                    obs['void'] = True
                    self.stats['void'] += 1
                    del self.open[subject]

            def offer(obs, group=group):
                out = {}
                for key, p in group.items():
                    if key in gated:
                        continue
                    obs['ok.' + key] = self.held(state, p)
                    within = max(1, int(p.get('within', 1) or 1))
                    want = max(0.0, min(1.0, float(p.get('want', 1.0))))
                    out[key] = {
                        'act': key,
                        'expect': {'ok.' + key: True},
                        'within': within,
                        'want': want,
                        'until': {'end': True},
                        'void': {'void': True},
                    }
                return out

            step = self.k.tick(obs, offer if group else (lambda _: None))
            r = step['result']
            if r:
                key = r['id']
                kept = bool(r['kept'])
                self.stats['kept' if kept else 'missed'] += 1
                prev_open = self.open.pop(subject, None)
                self._decay_score(key)
                results.append({
                    'id': key,
                    'kept': kept,
                    'channel': subject,
                    'within_init': prev_open['within'] if prev_open else 1,
                    'trust': round(self.trust(key), 3),
                })
            if step['bet']:
                key = step['bet']['id']
                p = group[key]
                within = max(1, int(p.get('within', 1) or 1))
                want = max(0.0, min(1.0, float(p.get('want', 1.0))))
                self.stats['bets'] += 1
                self.open[subject] = {
                    'id': key,
                    'expect': p['expect'],
                    'base': _capture_base(state, p['expect']),
                    'maintain': bool(p.get('maintain')),
                    'fail': p.get('fail'),
                    'within': within,
                    'want': want,
                    'age': 0,
                    'broke': False,
                }
            if step['wake'] == 'miss':
                wake = 'miss'
            if subject != 'body':
                continue

            o = self.open.get('body')
            if o and o['id'] in group:
                body_bet = dict(group[o['id']], id=o['id'])
            else:
                if o:
                    self.stats['orphan'] += 1
                rest = [(float(p.get('want', 1.0)), key) for key, p in group.items() if p.get('allow_unbet')]
                if rest:
                    key = max(rest)[1]
                    body_bet = dict(group[key], id=key, unbet=True)
                elif not wake:
                    wake = 'empty'

        if wake:
            self.stats['wakes'] += 1
        result = None if not results else results[0] if len(results) == 1 else results
        return {'result': result, 'bet': body_bet, 'wake': wake}

    def snapshot(self):
        return {
            'score': {k: [int(v[0]), int(v[1])] for k, v in self.k.score.items()},
            'stats': dict(self.stats),
        }

    def restore(self, snap):
        if not isinstance(snap, dict):
            return
        self.k.score = defaultdict(lambda: [1, 1])
        for k, v in snap.get('score', {}).items():
            if isinstance(v, list) and len(v) == 2:
                self.k.score[k] = [max(1, int(v[0])), max(1, int(v[1]))]
                self._decay_score(k)
        st = snap.get('stats', {})
        for k in self.stats:
            if k in st:
                self.stats[k] = int(st[k])

    def apply_event(self, event):
        name = event.get('name', '')
        payload = event.get('payload')
        if not isinstance(payload, dict):
            return
        if name in ('embody.result', 'embody.wake'):
            res = payload.get('result')
            items = res if isinstance(res, list) else ([res] if isinstance(res, dict) else [])
            for r in items:
                if isinstance(r, dict) and 'id' in r and 'kept' in r and not r.get('unbet'):
                    self.k.score[r['id']][0 if r['kept'] else 1] += 1
                    self._decay_score(r['id'])
        elif name in ('embody.checkpoint', 'checkpoint.compacted'):
            if 'loop' in payload:
                self.restore(payload['loop'])
