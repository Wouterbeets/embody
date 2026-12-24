#!/usr/bin/env python3
"""One observation in, at most one action out. The log is the checkpoint."""

import json
import os
import subprocess
import sys
from collections import defaultdict
from pathlib import Path

_MISSING = object()


def holds(state, expect):
    for k, v in expect.items():
        sv = state.get(k, _MISSING)
        if sv is _MISSING or type(sv) is not type(v) or sv != v:
            return False
    return True


class Loop:
    def __init__(self):
        self.pending = {}
        self.score = defaultdict(lambda: [1, 1])  # kept, missed

    def observe(self, subject, state):
        bet = self.pending.get(subject)
        if bet is None:
            return None
        within = bet['within'] - 1
        bet['within'] = within
        expect = bet['expect']
        kept = holds(state, expect)
        if not kept and within:
            return None
        del self.pending[subject]
        bet_id = bet['id']
        sc = self.score[bet_id]
        sc[0 if kept else 1] += 1
        return {'id': bet_id, 'expect': expect, 'kept': kept}

    def choose(self, state, proposals):
        best = 0
        best_key = None
        best_p = None
        best_within = 0
        score = self.score
        for key, p in proposals.items():
            expect = p['expect']
            if type(expect) is not dict or not expect or p['act'] is None:
                raise ValueError(f'{key}: need an action and a nonempty expectation')
            within = p.get('within', 1)
            want = p.get('want', 1)
            if type(within) is not int or within < 1 or not 0 <= want <= 1:
                raise ValueError(f'{key}: invalid within or want')
            kept, missed = score[key]
            value = want * kept / (kept + missed)
            if value > best and not holds(state, expect):
                best = value
                best_key = key
                best_p = p
                best_within = within
        if best_p is None:
            return None
        winner = dict(best_p)
        winner['id'] = best_key
        winner['within'] = best_within
        return winner

    def tick(self, state, propose):
        subject = state.get('subject', '')
        result = self.observe(subject, state)
        wake = 'miss' if result is not None and not result['kept'] else None
        bet = None
        if subject not in self.pending:
            proposals = propose(state)
            if proposals is not None:  # null means the job is done
                bet = self.choose(state, proposals)
                if bet is not None:
                    self.pending[subject] = bet.copy()
                elif wake is None:
                    wake = 'empty'
        return {'state': state, 'result': result, 'bet': bet, 'wake': wake}

    def replay(self, events):
        for line in events:
            event = json.loads(line)
            if event['name'] not in ('embody.step', 'embody.wake'):
                continue
            step = event['payload']
            subject = step['state'].get('subject', '')
            self.observe(subject, step['state'])
            if step['bet']:
                self.pending[subject] = step['bet']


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
