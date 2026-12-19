#!/usr/bin/env python3
"""A portable brief for a visitor. Reads just the events on stdin."""
import json
import sys
from collections import Counter, deque

kept, missed, wakes = Counter(), Counter(), Counter()
pending = {}
turns = 0
recent = deque(maxlen=int(sys.argv[1]) if len(sys.argv) > 1 else 12)
for line in sys.stdin:
    event = json.loads(line)
    name, p = event['name'], event['payload']
    if name == 'script.installed' and p['name'] == 'propose':
        recent.append(f"  #{event['seq']}  {p['by']} installed propose")
    elif name == 'bench.result':
        recent.append(f"  #{event['seq']}  world: {p['summary']}")
    elif name in ('embody.step', 'embody.wake'):
        turns += 1
        subject = p['state'].get('subject', '')
        result, bet = p['result'], p['bet']
        if result:
            (kept if result['kept'] else missed)[result['id']] += 1
            pending.pop(subject, None)
        if bet:
            pending[subject] = bet['id']
        if p['wake']:
            wakes[p['wake']] += 1
        verdict = '' if not result else result['id'] + (' kept -> ' if result['kept'] else ' missed -> ')
        choice = bet['id'] if bet else ('wait' if subject in pending else 'rest')
        if p['wake'] == 'empty':
            choice = 'no eligible bet'
        recent.append(f"  #{event['seq']}  {subject or '-'}  {verdict}{choice}")

print(f'{turns} observations | wakes: {wakes["miss"]} miss, {wakes["empty"]} empty | {len(pending)} pending')
for key in sorted(set(kept) | set(missed) | set(pending.values())):
    k, m = kept[key], missed[key]
    print(f'  {key:16} {k:5} kept  {m:5} missed  trust {(k+1)/(k+m+2):.3f}')
for subject, key in pending.items():
    print(f'  waiting on {subject or "-"}: {key}')
print(*recent, sep='\n')
