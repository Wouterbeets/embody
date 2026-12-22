#!/usr/bin/env python3
"""One observation in, at most one control action out.

500 Hz Pantheon Embody Kernel:
- Dot-path & continuous range/delta expectations in holds()
- Both 'achieve' (default) and 'maintain' (keep holding) expectations
- Concurrent channels so multi-tick expectations do not block 500 Hz motor bets
- Tier 1 mechanisms (6/6):
  1. ALREADY_HELD -> unbet (no score/EWMA inflation on already-held or trivial bets)
  2. Named continuous attempts (attempt_id + skill + explicit void on preemption)
  3. Withdrawal + exponential cooldown + single-probe re-arm circuit breaker
  4. Multi-timescale slots (`owns` resource arbitration, `every` cadence, `async` monitors)
  5. Structured wake `case` packet (then/now expectations, top deltas, last-20 K/M/V)
  6. Pre-sleep consolidation & workspace hygiene (`consolidate_work.py`)
- Fast snapshot/restore and lossless cold/warm replay
"""

import json
import os
import subprocess
import sys
from collections import defaultdict, deque
from pathlib import Path

BASE_COOLDOWN_TICKS = 1000   # 2.0 s @ 500 Hz
MAX_COOLDOWN_TICKS = 8000    # 16.0 s cap (never permanently brick long-lived L1 skills)
WITHDRAW_MISSES = 2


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


def _norm_owns(p):
    owns = p.get('owns')
    if owns is None:
        return ('body',)
    if isinstance(owns, str):
        return (owns,) if owns else ()
    return tuple(sorted(str(x) for x in owns if x))


def _is_already_held(state, expect, maintain):
    if expect == {'valid': True} or expect == {'body.valid': True}:
        return True
    if maintain:
        return False
    return holds(state, expect)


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


def _compact_nums(state):
    """Fast flat numeric snapshot (~4 us) for structured wake case deltas."""
    out = {}
    d = state.get('derived')
    if isinstance(d, dict):
        for k, v in d.items():
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                out[f'derived.{k}'] = float(v)
    sp = state.get('spatial')
    if isinstance(sp, dict) and isinstance(sp.get('min_m'), (int, float)):
        out['spatial.min_m'] = float(sp['min_m'])
    tk = state.get('task')
    if isinstance(tk, dict) and isinstance(tk.get('idx'), (int, float)):
        out['task.idx'] = float(tk['idx'])
    return out


def build_wake_case(bet, state_now, recent_kmv):
    then_nums = bet.get('then_nums') or {}
    now_nums = _compact_nums(state_now)
    then_fields = {k: bet.get('then_exp', {}).get(k) for k in bet['expect']}
    now_fields = {k: get_field(state_now, k)[1] for k in bet['expect']}
    deltas = sorted(
        ((abs(now_nums[k] - then_nums[k]), k, round(then_nums[k], 4), round(now_nums[k], 4))
         for k in then_nums.keys() & now_nums.keys() if now_nums[k] != then_nums[k]),
        reverse=True,
    )[:8]
    return {
        'id': bet['id'],
        'skill': bet.get('skill', bet['id']),
        'attempt_id': bet.get('attempt_id'),
        'expect': bet['expect'],
        'then': then_fields,
        'now': now_fields,
        'top_deltas': [{'k': k, 'then': a, 'now': b} for _, k, a, b in deltas],
        'last_20': list(recent_kmv)[-20:],
    }


class Loop:
    EWMA_DECAY = 0.995

    def __init__(self):
        self.pending = {}
        self.score = defaultdict(lambda: [1, 1])      # exact [kept, missed]
        self.ewma = defaultdict(lambda: [1.0, 1.0])   # adaptive [kept, missed]
        self.skill_scores = {}                        # skill -> {kept, missed, void, unbet}
        self.breakers = {}                            # id -> {strikes, miss_streak, withdrawn_until, on_trial}
        self.recent_outcomes = defaultdict(lambda: deque(maxlen=20))
        self.finished_attempt = {}                    # id -> last settled attempt_id
        self.stats = {'ticks': 0, 'bets': 0, 'kept': 0, 'missed': 0, 'wakes': 0, 'unbet': 0, 'void': 0}

    def _skill_rec(self, sk):
        return self.skill_scores.setdefault(sk, {'kept': 0, 'missed': 0, 'void': 0, 'unbet': 0})

    def _eligible(self, key, tick):
        st = self.breakers.get(key)
        if not st:
            return True
        if tick < st['withdrawn_until']:
            return False
        if st['withdrawn_until'] > 0 and not st['on_trial']:
            st['on_trial'] = True
        return True

    def _update_breaker(self, key, kept, tick, maintain=False):
        if maintain:
            return None
        st = self.breakers.setdefault(key, {'strikes': 0, 'miss_streak': 0, 'withdrawn_until': 0, 'on_trial': False})
        if kept:
            st['miss_streak'] = 0
            if st['on_trial']:
                st['on_trial'] = False
                st['withdrawn_until'] = 0
                st['strikes'] = max(0, st['strikes'] - 1)
            return None
        st['miss_streak'] += 1
        if st['on_trial'] or st['miss_streak'] >= WITHDRAW_MISSES:
            st['on_trial'] = False
            st['miss_streak'] = 0
            st['strikes'] = min(st['strikes'] + 1, 6)
            cd = min(MAX_COOLDOWN_TICKS, BASE_COOLDOWN_TICKS * (1 << (st['strikes'] - 1)))
            st['withdrawn_until'] = tick + cd
            return 'withdrawn'
        return None

    def _void_attempt(self, bet, reason='preempted'):
        sk = bet.get('skill') or bet['id']
        self._skill_rec(sk)['void'] += 1
        self.recent_outcomes[bet['id']].append('V')
        self.stats['void'] += 1

    def _record_outcome(self, bet_id, kept, within_init=1, maintain=False, skill=None):
        sc = self.score[bet_id]
        sc[0 if kept else 1] += 1
        ew = self.ewma[bet_id]
        d = 0.96 if maintain else (0.65 if within_init >= 50 else (0.88 if within_init >= 5 else self.EWMA_DECAY))
        ew[0] = ew[0] * d + (1.0 if kept else 0.0)
        ew[1] = ew[1] * d + (0.0 if kept else 1.0)
        self.stats['kept' if kept else 'missed'] += 1
        self._skill_rec(skill or bet_id)['kept' if kept else 'missed'] += 1
        self.recent_outcomes[bet_id].append('K' if kept else 'M')

    def _relax_idle_trust(self):
        active_ids = {b['id'] for b in self.pending.values()}
        for k, ew in self.ewma.items():
            if k not in active_ids:
                ew[0] += 0.03 * (1.0 - ew[0])
                ew[1] += 0.03 * (1.0 - ew[1])

    def trust_summary(self):
        out = {}
        for k in sorted(self.score):
            br = self.breakers.get(k)
            rec = {
                'trust': round(self.trust(k), 3),
                'kept': int(self.score[k][0] - 1),
                'missed': int(self.score[k][1] - 1),
            }
            if br and br.get('strikes', 0) > 0:
                rec['strikes'] = int(br['strikes'])
            out[k] = rec
        return out

    def trust(self, key):
        ew = self.ewma[key]
        denom = ew[0] + ew[1]
        return ew[0] / denom if denom > 0.0 else 0.5

    def observe(self, subject, state):
        if not self.pending:
            return None
        prefix = subject + ':'
        matched_keys = [k for k in self.pending if k == subject or k.startswith(prefix)]
        if not matched_keys:
            return None
        tick = self.stats['ticks']
        results = []
        for pkey in matched_keys:
            bet = self.pending[pkey]
            bet['within'] -= 1
            kept = holds(state, bet['expect'], bet.get('base'))
            maintain = bool(bet.get('maintain', False))
            if maintain:
                if kept and bet['within'] > 0:
                    continue
            else:
                if not kept and bet['within'] > 0:
                    continue
            del self.pending[pkey]
            w_init = bet.get('within_init', 1)
            aid = bet.get('attempt_id')
            if aid:
                self.finished_attempt[bet['id']] = aid
            sk = bet.get('skill') or bet['id']
            if bet.get('already_held') and kept:
                self.stats['unbet'] += 1
                self._skill_rec(sk)['unbet'] += 1
                results.append({
                    'id': bet['id'], 'channel': bet.get('channel', ''), 'expect': bet['expect'],
                    'kept': True, 'unbet': True, 'within_init': w_init, 'maintain': maintain,
                    'trust': round(self.trust(bet['id']), 4),
                })
                continue
            self._record_outcome(bet['id'], kept, w_init, maintain, skill=sk)
            br_ev = self._update_breaker(bet['id'], kept, tick, maintain=maintain)
            entry = {
                'id': bet['id'], 'channel': bet.get('channel', ''), 'expect': bet['expect'],
                'kept': kept, 'within_init': w_init, 'maintain': maintain,
                'trust': round(self.trust(bet['id']), 4),
            }
            if br_ev:
                entry['breaker'] = br_ev
            if not kept:
                entry['case'] = build_wake_case(bet, state, self.recent_outcomes[bet['id']])
            results.append(entry)
        if not results:
            return None
        return results[0] if len(results) == 1 else results

    def choose(self, state, proposals, subject=''):
        tick = self.stats['ticks']
        best, winner = 0.0, None
        withdrawn_cands = []
        for key, p in proposals.items():
            expect = p.get('expect')
            if not isinstance(expect, dict) or not expect or p.get('act') is None:
                raise ValueError(f'{key}: need an action and a nonempty expectation')
            within, want = p.get('within', 1), p.get('want', 1.0)
            if type(within) is not int or within < 1 or not 0 <= want <= 1:
                raise ValueError(f'{key}: invalid within or want')
            maintain = bool(p.get('maintain', False))
            ch = p.get('channel', '')
            pkey = f'{subject}:{ch}' if ch else subject
            cur = self.pending.get(pkey)
            # Circuit-breaker withdrawal check (never block an already-active ongoing bet)
            if not (cur is not None and cur.get('id') == key) and not self._eligible(key, tick):
                if want > 0.15 and (maintain or not _is_already_held(state, expect, maintain)):
                    st = self.breakers.get(key) or {}
                    withdrawn_cands.append((st.get('withdrawn_until', 0), -want, key, p))
                continue
            # Peer-commitment rule: protect active non-maintain achieve trajectories from peer hijack
            if cur is not None and not cur.get('maintain', False) and cur.get('id') in proposals:
                if cur.get('id') != key and want < cur.get('want', 0.0) + 0.08:
                    continue
            already_held = _is_already_held(state, expect, maintain)
            if already_held and not (cur is not None and cur.get('id') == key) and not p.get('allow_unbet', False):
                continue
            value = want * self.trust(key)
            if cur is not None and not cur.get('maintain', False) and cur.get('id') == key:
                value = max(value, want)
            if value > best:
                best = value
                winner = dict(p, id=key, within=within, within_init=within, maintain=maintain, already_held=already_held)
                base = _capture_base(state, expect)
                if base is not None:
                    winner['base'] = base
        # Impasse escape: if ONLY safe_hold (want<=0.10) is left while real skills are withdrawn,
        # re-arm the earliest-expiring withdrawn skill for a probe instead of freezing!
        if (winner is None or winner.get('want', 1.0) <= 0.10) and withdrawn_cands:
            withdrawn_cands.sort(key=lambda t: (t[0], t[1]))
            _, _, key, p = withdrawn_cands[0]
            st = self.breakers.get(key)
            if st:
                st['withdrawn_until'] = tick
                st['on_trial'] = True
            within = p.get('within', 1)
            maintain = bool(p.get('maintain', False))
            winner = dict(p, id=key, within=within, within_init=within, maintain=maintain, already_held=False)
            base = _capture_base(state, p['expect'])
            if base is not None:
                winner['base'] = base
        return winner

    def _store_pending(self, pkey, bet, state, ch, aid):
        existing = self.pending.get(pkey)
        same_open = (
            existing is not None
            and ((ch and existing.get('id') == bet['id'])
                 or (aid and existing.get('attempt_id') == aid))
        )
        if not same_open:
            if existing is not None and existing.get('attempt_id') and existing.get('id') != bet['id']:
                self._void_attempt(existing, reason=f"preempted_by:{bet['id']}")
            stored = {
                'id': bet['id'], 'channel': ch, 'expect': bet['expect'],
                'within': bet['within'], 'within_init': bet['within_init'],
                'maintain': bet['maintain'], 'want': float(bet.get('want', 1.0)),
                'already_held': bool(bet.get('already_held', False)),
                'skill': bet.get('skill', bet['id']),
                'attempt_id': aid,
                'owns': list(_norm_owns(bet)),
                'async': bool(bet.get('async', False)),
            }
            if not bet['maintain'] and bet['within'] >= 50:
                stored['then_nums'] = _compact_nums(state)
                stored['then_exp'] = {k: get_field(state, k)[1] for k in bet['expect']}
            if 'base' in bet:
                stored['base'] = bet['base']
            self.pending[pkey] = stored

    def _choose_aux(self, state, group, subject, slot_ch):
        tick = self.stats['ticks']
        pkey = f'{subject}:{slot_ch}'
        cur = self.pending.get(pkey)
        best, winner = 0.0, None
        for key, p in group.items():
            expect = p.get('expect')
            if not isinstance(expect, dict) or not expect or p.get('act') is None:
                continue
            within, want = p.get('within', 1), p.get('want', 1.0)
            maintain = bool(p.get('maintain', False))
            if not (cur is not None and cur.get('id') == key) and not self._eligible(key, tick):
                continue
            already_held = _is_already_held(state, expect, maintain)
            if already_held and not (cur is not None and cur.get('id') == key) and not p.get('allow_unbet', False):
                continue
            value = want * self.trust(key)
            if cur is not None and not cur.get('maintain', False) and cur.get('id') == key:
                value = max(value, want)
            if value > best:
                best = value
                winner = dict(p, id=key, within=within, within_init=within, maintain=maintain, already_held=already_held)
                base = _capture_base(state, expect)
                if base is not None:
                    winner['base'] = base
        return winner

    def tick(self, state, propose):
        self.stats['ticks'] += 1
        tick = self.stats['ticks']
        if (tick % 250) == 0:
            self._relax_idle_trust()
        subject = state.get('subject', '')
        result = self.observe(subject, state)
        wake = None
        if isinstance(result, list):
            if any(not r['kept'] for r in result):
                wake = 'miss'
        elif result and not result['kept']:
            wake = 'miss'

        bet = None
        aux_bets = []
        if subject not in self.pending:
            proposals = propose(state)
            if proposals is not None:
                motor_props = {}
                aux_groups = {}
                for k, p in proposals.items():
                    every = int(p.get('every', 1) or 1)
                    is_async = bool(p.get('async', False))
                    owns = _norm_owns(p)
                    is_motor = ('body' in owns) and not is_async
                    if is_motor:
                        ch = p.get('channel', '')
                        pkey = f'{subject}:{ch}' if ch else subject
                        if every > 1 and (tick % every) != 0 and not (pkey in self.pending and self.pending[pkey].get('id') == k):
                            continue
                        motor_props[k] = p
                    else:
                        ch = p.get('channel') or ('+'.join(owns) if owns else k)
                        slot_ch = f'async:{ch}' if is_async else f'slot:{ch}'
                        pkey = f'{subject}:{slot_ch}'
                        if every > 1 and (tick % every) != 0 and not (pkey in self.pending and self.pending[pkey].get('id') == k):
                            continue
                        aux_groups.setdefault(slot_ch, {})[k] = p

                if motor_props:
                    bet = self.choose(state, motor_props, subject=subject)
                    if bet:
                        self.stats['bets'] += 1
                        ch = bet.get('channel', '')
                        pkey = f'{subject}:{ch}' if ch else subject
                        aid = bet.get('attempt_id')
                        if aid and self.finished_attempt.get(bet['id']) == aid:
                            bet['attempt_id'] = aid = None
                        self._store_pending(pkey, bet, state, ch, aid)
                    elif not wake:
                        wake = 'empty'

                for slot_ch, grp in aux_groups.items():
                    ab = self._choose_aux(state, grp, subject, slot_ch)
                    if ab:
                        self.stats['bets'] += 1
                        pkey = f'{subject}:{slot_ch}'
                        aid = ab.get('attempt_id')
                        if aid and self.finished_attempt.get(ab['id']) == aid:
                            ab['attempt_id'] = aid = None
                        self._store_pending(pkey, ab, state, slot_ch, aid)
                        aux_bets.append(ab)
        if wake:
            self.stats['wakes'] += 1
        out = {'result': result, 'bet': bet, 'wake': wake}
        if aux_bets:
            out['aux_bets'] = aux_bets
        return out

    def snapshot(self):
        return {
            'pending': self.pending,
            'score': {k: [int(v[0]), int(v[1])] for k, v in self.score.items()},
            'ewma': {k: [round(float(v[0]), 6), round(float(v[1]), 6)] for k, v in self.ewma.items()},
            'skill_scores': self.skill_scores,
            'breakers': self.breakers,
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
        if isinstance(snap.get('skill_scores'), dict):
            self.skill_scores = dict(snap['skill_scores'])
        if isinstance(snap.get('breakers'), dict):
            self.breakers = dict(snap['breakers'])
        st = snap.get('stats', {})
        for k in self.stats:
            if k in st:
                self.stats[k] = int(st[k])

    def apply_event(self, event):
        name = event.get('name', '')
        payload = event.get('payload')
        if not isinstance(payload, dict):
            return
        if name in ('embody.step', 'embody.wake', 'embody.result'):
            if 'state' in payload:
                subject = payload['state'].get('subject', '')
                self.observe(subject, payload['state'])
                if payload.get('bet'):
                    b = payload['bet']
                    ch = b.get('channel', '')
                    self.pending[f'{subject}:{ch}' if ch else subject] = dict(b)
            else:
                res = payload.get('result')
                items = res if isinstance(res, list) else ([res] if isinstance(res, dict) else [payload])
                for r in items:
                    if isinstance(r, dict) and 'id' in r and 'kept' in r and not r.get('unbet'):
                        self._record_outcome(r['id'], bool(r['kept']), int(r.get('within_init', 1)), bool(r.get('maintain', False)))
        elif name in ('embody.checkpoint', 'checkpoint.compacted'):
            if 'loop' in payload:
                self.restore(payload['loop'])

    def replay(self, events):
        for line in events:
            if isinstance(line, str):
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
        subprocess.run(['self', 'hear'], input=event + '\n', text=True, stdout=subprocess.DEVNULL, check=True)
        print(json.dumps(step['bet']['act'] if step['bet'] else None), flush=True)
