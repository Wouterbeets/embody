#!/usr/bin/env python3
"""One observation in, at most one control action out.

Upgraded for 500 Hz continuous motor control:
- Dot-path & continuous range/delta expectations in holds()
- Both 'achieve' (default) and 'maintain' (keep holding) expectations
- Concurrent channels so multi-tick expectations do not block 500 Hz motor bets
- Adaptive EWMA trust scoring alongside exact [kept, missed] counts
- Fast snapshot/restore and legacy-safe replay
"""

import json
import os
import subprocess
import sys
from collections import defaultdict
from pathlib import Path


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
                idx = int(part)
                cur = cur[idx]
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
                if base_val is None or not isinstance(val, (int, float)):
                    return False
                if (val - base_val) < target:
                    return False
            elif op == 'delta_le':
                if base_val is None or not isinstance(val, (int, float)):
                    return False
                if (val - base_val) > target:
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
        bval = base.get(k) if base else None
        if not _eval_pred(val, v, bval):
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


class Loop:
    EWMA_DECAY = 0.995

    def __init__(self):
        self.pending = {}
        self.score = defaultdict(lambda: [1, 1])      # exact [kept, missed]
        self.ewma = defaultdict(lambda: [1.0, 1.0])   # adaptive [kept, missed]
        self.stats = {'ticks': 0, 'bets': 0, 'kept': 0, 'missed': 0, 'wakes': 0}

    def _record_outcome(self, bet_id, kept):
        sc = self.score[bet_id]
        sc[0 if kept else 1] += 1
        ew = self.ewma[bet_id]
        d = self.EWMA_DECAY
        ew[0] = ew[0] * d + (1.0 if kept else 0.0)
        ew[1] = ew[1] * d + (0.0 if kept else 1.0)
        self.stats['kept' if kept else 'missed'] += 1

    def trust(self, key):
        ew = self.ewma[key]
        denom = ew[0] + ew[1]
        return ew[0] / denom if denom > 0.0 else 0.5

    def observe(self, subject, state):
        if not self.pending:
            return None
        prefix = subject + ':'
        matched_keys = [
            k for k in self.pending
            if k == subject or k.startswith(prefix)
        ]
        if not matched_keys:
            return None
        results = []
        for pkey in matched_keys:
            bet = self.pending[pkey]
            bet['within'] -= 1
            kept = holds(state, bet['expect'], bet.get('base'))
            maintain = bool(bet.get('maintain', False))
            if maintain:
                # Maintain bet fails immediately if violated; succeeds when within hits 0 while holding.
                if kept and bet['within'] > 0:
                    continue
            else:
                # Achieve bet succeeds immediately if held; fails when within hits 0 without holding.
                if not kept and bet['within'] > 0:
                    continue
            del self.pending[pkey]
            self._record_outcome(bet['id'], kept)
            results.append({
                'id': bet['id'],
                'channel': bet.get('channel', ''),
                'expect': bet['expect'],
                'kept': kept,
                'within_init': bet.get('within_init', 1),
            })
        if not results:
            return None
        return results[0] if len(results) == 1 else results

    def choose(self, state, proposals):
        best, winner = 0.0, None
        for key, p in proposals.items():
            expect = p.get('expect')
            if not isinstance(expect, dict) or not expect or p.get('act') is None:
                raise ValueError(f'{key}: need an action and a nonempty expectation')
            within, want = p.get('within', 1), p.get('want', 1.0)
            if type(within) is not int or within < 1 or not 0 <= want <= 1:
                raise ValueError(f'{key}: invalid within or want')
            maintain = bool(p.get('maintain', False))
            value = want * self.trust(key)
            if value > best and (maintain or not holds(state, expect)):
                best = value
                winner = dict(p, id=key, within=within, within_init=within, maintain=maintain)
                base = _capture_base(state, expect)
                if base is not None:
                    winner['base'] = base
        return winner

    def add_monitor(self, subject, channel, bet_id, expect, within, maintain=False, state=None):
        """Register a non-blocking multi-tick expectation on a named channel."""
        pkey = f'{subject}:{channel}' if channel else subject
        entry = {
            'id': bet_id,
            'channel': channel,
            'expect': expect,
            'within': int(within),
            'within_init': int(within),
            'maintain': bool(maintain),
        }
        if state is not None:
            base = _capture_base(state, expect)
            if base is not None:
                entry['base'] = base
        self.pending[pkey] = entry

    def tick(self, state, propose):
        self.stats['ticks'] += 1
        subject = state.get('subject', '')
        result = self.observe(subject, state)
        wake = None
        if isinstance(result, list):
            if any(not r['kept'] for r in result):
                wake = 'miss'
        elif result and not result['kept']:
            wake = 'miss'

        bet = None
        if subject not in self.pending:
            proposals = propose(state)
            if proposals is not None:
                bet = self.choose(state, proposals)
                if bet:
                    self.stats['bets'] += 1
                    ch = bet.get('channel', '')
                    pkey = f'{subject}:{ch}' if ch else subject
                    stored = {
                        'id': bet['id'],
                        'channel': ch,
                        'expect': bet['expect'],
                        'within': bet['within'],
                        'within_init': bet['within_init'],
                        'maintain': bet['maintain'],
                    }
                    if 'base' in bet:
                        stored['base'] = bet['base']
                    self.pending[pkey] = stored
                elif not wake:
                    wake = 'empty'
        if wake:
            self.stats['wakes'] += 1
        return {'result': result, 'bet': bet, 'wake': wake}

    def snapshot(self):
        return {
            'pending': self.pending,
            'score': {k: [int(v[0]), int(v[1])] for k, v in self.score.items()},
            'ewma': {k: [round(float(v[0]), 6), round(float(v[1]), 6)] for k, v in self.ewma.items()},
            'stats': dict(self.stats),
        }

    def restore(self, snap):
        if not isinstance(snap, dict):
            return
        self.pending = dict(snap.get('pending', {}))
        self.score = defaultdict(lambda: [1, 1])
        for k, v in snap.get('score', {}).items():
            self.score[k] = [int(v[0]), int(v[1])]
        self.ewma = defaultdict(lambda: [1.0, 1.0])
        for k, v in snap.get('ewma', {}).items():
            self.ewma[k] = [float(v[0]), float(v[1])]
        st = snap.get('stats', {})
        for k in self.stats:
            if k in st:
                self.stats[k] = int(st[k])

    def apply_event(self, event):
        name = event.get('name', '')
        payload = event.get('payload')
        if not isinstance(payload, dict):
            return
        if name in ('embody.step', 'embody.wake'):
            if 'state' in payload:
                subject = payload['state'].get('subject', '')
                self.observe(subject, payload['state'])
                if payload.get('bet'):
                    b = payload['bet']
                    ch = b.get('channel', '')
                    pkey = f'{subject}:{ch}' if ch else subject
                    self.pending[pkey] = dict(b)
            else:
                res = payload.get('result')
                if isinstance(res, dict) and 'id' in res and 'kept' in res:
                    self._record_outcome(res['id'], bool(res['kept']))
                elif isinstance(res, list):
                    for r in res:
                        if isinstance(r, dict) and 'id' in r and 'kept' in r:
                            self._record_outcome(r['id'], bool(r['kept']))
        elif name == 'embody.result':
            res = payload.get('result')
            if isinstance(res, dict) and 'id' in res and 'kept' in res:
                self._record_outcome(res['id'], bool(res['kept']))
            elif isinstance(res, list):
                for r in res:
                    if isinstance(r, dict) and 'id' in r and 'kept' in r:
                        self._record_outcome(r['id'], bool(r['kept']))
            elif 'id' in payload and 'kept' in payload:
                self._record_outcome(payload['id'], bool(payload['kept']))
        elif name == 'embody.checkpoint':
            if 'loop' in payload:
                self.restore(payload['loop'])

    def replay(self, events):
        for line in events:
            if isinstance(line, str):
                # Fast-skip starter r000 raw no-op tick dumps without JSON parse
                if '"name":"embody.step"' in line and '"bet":null' in line and '"result":null' in line and '"wake":null' in line:
                    self.stats['ticks'] += 1
                    continue
                line = line.strip()
                if not line:
                    continue
                event = json.loads(line)
            else:
                event = line
            self.apply_event(event)


def propose(state):
    return json.loads(subprocess.check_output(['self', 'view', 'propose', json.dumps(state)]))


if __name__ == '__main__':
    loop = Loop()
    with (Path(os.environ['SELF_HOME']) / 'events.jsonl').open() as events:
        loop.replay(events)
    for line in sys.stdin:
        step = loop.tick(json.loads(line), propose)
        name = 'embody.wake' if step['wake'] else 'embody.step'
        event = json.dumps({'name': name, 'payload': step})
        subprocess.run(['self', 'hear'], input=event + '\n', text=True,
                       stdout=subprocess.DEVNULL, check=True)
        print(json.dumps(step['bet']['act'] if step['bet'] else None), flush=True)
