#!/usr/bin/env python3
"""Observation-action loop with adaptive EWMA trust and pipelined multi-bet tracking.

The append-only event log remains the sole checkpoint. Supports both single-bet
and concurrent pipelined bets per subject (deduplicated by expectation) and
adapts proposal trust online via discounted-Beta scoring with O(1) drift resets.

Optional per-proposal fields recognized by :meth:`Loop.choose`:
- ``within`` (int >= 1, default 1): ticks before expectation expires.
- ``want`` (0..1, default 1): priority weight multiplied by online trust.
- ``pipeline`` (bool): allow overlapping with other distinct pending bets on
  the same subject (defaults to ``Loop.allow_pipeline``).
- ``exclusive`` (bool): disallow overlapping with pending bets on this subject.
- ``allow_duplicate`` (bool): allow duplicate ``expect`` dicts in flight.
- ``trust_group`` (hashable): share online trust estimates across multiple
  subjects (defaults to ``subject`` when omitted).
"""

import json
import os
import subprocess
import sys
from pathlib import Path

from tools import EWMATrustTracker, PendingBetTracker, _holds_exact as holds


class Loop:
    def __init__(
        self,
        *,
        decay=0.80,
        drift_misses=2,
        min_wins_for_drift=1.5,
        drift_penalty=0.5,
        max_pending=64,
        allow_pipeline=True,
    ):
        self._tracker = PendingBetTracker(max_pending=max_pending)
        self.pending = self._tracker.pending
        self.trust = EWMATrustTracker(
            decay=decay,
            prior_kept=1.0,
            prior_missed=1.0,
            drift_misses=drift_misses,
            min_wins_for_drift=min_wins_for_drift,
            drift_penalty=drift_penalty,
        )
        self.allow_pipeline = bool(allow_pipeline)

    def observe_all(self, subject, state):
        pending = self._tracker.pending
        bets = pending.get(subject)
        if not bets:
            return []
        update = self.trust.update
        if len(bets) == 1:
            bet = bets[0]
            bet['within'] -= 1
            expect = bet['expect']
            kept = holds(state, expect)
            if not kept and bet['within'] > 0:
                return []
            del pending[subject]
            bet_id = bet['id']
            group = bet.get('trust_group')
            if group is None:
                group = subject
            update(bet_id, kept, group)
            return [{'id': bet_id, 'expect': expect, 'kept': kept}]
        resolved = []
        still = []
        for bet in bets:
            bet['within'] -= 1
            expect = bet['expect']
            kept = holds(state, expect)
            if not kept and bet['within'] > 0:
                still.append(bet)
            else:
                bet_id = bet['id']
                group = bet['trust_group'] if 'trust_group' in bet else subject
                update(bet_id, kept, group)
                resolved.append({'id': bet_id, 'expect': expect, 'kept': kept})
        if still:
            pending[subject] = still
        else:
            del pending[subject]
        return resolved

    def observe(self, subject, state):
        resolved = self.observe_all(subject, state)
        if not resolved:
            return None
        for res in resolved:
            if not res['kept']:
                return res
        return resolved[0]

    def _choose(self, state, proposals, subject, has_pending):
        best, winner = 0.0, None
        trust_fn = self.trust.trust
        tracker = self._tracker
        default_pipeline = self.allow_pipeline
        _dict = dict
        _int = int
        _type = type
        if not has_pending and len(proposals) == 1:
            key, p = next(iter(proposals.items()))
            expect = p.get('expect')
            act = p.get('act')
            if _type(expect) is not _dict or not expect or act is None:
                raise ValueError(f'{key}: need an action and a nonempty expectation')
            within = p.get('within', 1)
            want = p.get('want', 1)
            if _type(within) is not _int or within < 1 or not 0 <= want <= 1:
                raise ValueError(f'{key}: invalid within or want')
            group = p.get('trust_group')
            if group is None:
                group = subject
            value = want * trust_fn(key, group)
            if value > 0.0 and not holds(state, expect):
                winner = p.copy()
                winner['id'] = key
                winner['within'] = within
            return winner
        for key, p in proposals.items():
            expect = p.get('expect')
            act = p.get('act')
            if _type(expect) is not _dict or not expect or act is None:
                raise ValueError(f'{key}: need an action and a nonempty expectation')
            within = p.get('within', 1)
            want = p.get('want', 1)
            if _type(within) is not _int or within < 1 or not 0 <= want <= 1:
                raise ValueError(f'{key}: invalid within or want')
            if has_pending:
                pipe = p.get('pipeline', default_pipeline) and not p.get('exclusive', False)
                if not tracker.can_add(
                    subject,
                    expect,
                    pipeline=pipe,
                    allow_duplicate=bool(p.get('allow_duplicate', False)),
                ):
                    continue
            group = p.get('trust_group')
            if group is None:
                group = subject
            value = want * trust_fn(key, group)
            if value > best and not holds(state, expect):
                best = value
                winner = p.copy()
                winner['id'] = key
                winner['within'] = within
        return winner

    def choose(self, state, proposals, subject=''):
        return self._choose(state, proposals, subject, self._tracker.has_pending(subject))

    def tick(self, state, propose):
        subject = state.get('subject', '')
        pending = self._tracker.pending
        bets = pending.get(subject)
        result = None
        wake = None
        resolved = None
        if bets:
            if len(bets) == 1:
                b = bets[0]
                b['within'] -= 1
                expect = b['expect']
                kept = holds(state, expect)
                if kept or b['within'] <= 0:
                    del pending[subject]
                    bet_id = b['id']
                    group = b.get('trust_group')
                    if group is None:
                        group = subject
                    self.trust.update(bet_id, kept, group)
                    result = {'id': bet_id, 'expect': expect, 'kept': kept}
                    if not kept:
                        wake = 'miss'
                    has_pending = False
                else:
                    has_pending = True
            else:
                resolved = self.observe_all(subject, state)
                if resolved:
                    result = resolved[0]
                    for r in resolved:
                        if not r['kept']:
                            result = r
                            wake = 'miss'
                            break
                has_pending = bool(pending.get(subject))
        else:
            has_pending = False

        bet = None
        if self.allow_pipeline or not has_pending:
            proposals = propose(state)
            if proposals is not None:  # null means the job is done
                bet = self._choose(state, proposals, subject, has_pending)
                if bet is not None:
                    bcopy = bet.copy()
                    if has_pending:
                        pending[subject].append(bcopy)
                    else:
                        pending[subject] = [bcopy]
                elif not wake and not has_pending:
                    wake = 'empty'

        step = {'state': state, 'result': result, 'bet': bet, 'wake': wake}
        if resolved is not None and len(resolved) > 1:
            step['results'] = resolved
        return step

    def replay(self, events):
        for line in events:
            event = json.loads(line)
            if event['name'] not in ('embody.step', 'embody.wake'):
                continue
            step = event['payload']
            subject = step['state'].get('subject', '')
            self.observe_all(subject, step['state'])
            if step['bet']:
                self._tracker.add(subject, step['bet'])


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
