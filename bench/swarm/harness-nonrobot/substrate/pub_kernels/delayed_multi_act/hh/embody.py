#!/usr/bin/env python3
"""One observation in, at most one action out. The log is the checkpoint."""

import json
import os
import subprocess
import sys
from collections import defaultdict
from pathlib import Path


def holds(state, expect):
    for k, v in expect.items():
        if k not in state:
            return False
        sv = state[k]
        if type(sv) is not type(v) or sv != v:
            return False
    return True


class Loop:
    def __init__(self):
        self.pending = {}
        self.score = defaultdict(lambda: [1, 1])  # kept, missed

    def observe(self, subject, state):
        bets = self.pending.get(subject)
        if not bets:
            return None
        remaining = []
        first_resolved = None
        first_miss = None
        for bet in bets:
            bet['within'] -= 1
            kept = holds(state, bet['expect'])
            if kept or bet['within'] <= 0:
                self.score[bet['id']][0 if kept else 1] += 1
                res = {'id': bet['id'], 'expect': bet['expect'], 'kept': kept}
                if first_resolved is None:
                    first_resolved = res
                if not kept and first_miss is None:
                    first_miss = res
            else:
                remaining.append(bet)
        if remaining:
            self.pending[subject] = remaining
        else:
            del self.pending[subject]
        return first_miss if first_miss is not None else first_resolved

    def choose(self, state, proposals):
        best, winner = 0, None
        for key, p in proposals.items():
            if not isinstance(p['expect'], dict) or not p['expect'] or p['act'] is None:
                raise ValueError(f'{key}: need an action and a nonempty expectation')
            within, want = p.get('within', 1), p.get('want', 1)
            if type(within) is not int or within < 1 or not 0 <= want <= 1:
                raise ValueError(f'{key}: invalid within or want')
            kept, missed = self.score[key]
            value = want * kept / (kept + missed)
            if value > best and not holds(state, p['expect']):
                best = value
                winner = dict(p, id=key, within=within)
        return winner

    def tick(self, state, propose):
        subject = state.get('subject', '')
        result = self.observe(subject, state)
        wake = 'miss' if result and not result['kept'] else None
        bet = None
        proposals = propose(state)
        if proposals is not None:  # null means the job is done
            bet = self.choose(state, proposals)
            if bet:
                self.pending.setdefault(subject, []).append(bet.copy())
            elif not wake:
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
                self.pending.setdefault(subject, []).append(step['bet'].copy())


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
