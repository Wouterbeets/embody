"""A visitor's CLI and a single-runner Self. Use a private, trusted experiment home."""
import argparse
import fcntl
import hashlib
import json
import os
import re
import sys
import uuid
from pathlib import Path

PROPOSE = '''
import json

def update(priority, event):
    if event['name'] == 'practice.focus':
        return event['payload']['pose']
    return priority

def answer(priority, args):
    state = json.loads(args[0])
    return {kind + '/' + pose: {
        'act': {'job': job, 'pose': pose, 'focus': priority == pose},
        'expect': {'verified': True}, 'want': 1.0 if priority == pose else .55
    } for job, kind, pose in state['ready']}
'''

BRIEF = '''
def initial():
    return {'focus': None, 'active': None, 'completed': 0, 'latest': {}, 'wakes': [], 'notes': []}

def update(b, e):
    n, p = e['name'], e['payload']
    if n == 'practice.focus': b['focus'] = p['pose']
    if n in ('embody.step', 'embody.wake'):
        b['active'] = p['bet']['act'] if p.get('bet') else None
        if n == 'embody.wake':
            b['wakes'] = (b['wakes'] + [p['state']])[-6:]
    if n == 'practice.receipt':
        b['completed'] += 1
        b['latest'][p['pose']] = p
    if n in ('visitor.note', 'practice.done', 'practice.error'):
        b['notes'] = (b['notes'] + [p])[-5:]
    return b
'''


def event(name, payload):
    return {'name': name, 'payload': payload}


class Journal:
    def __init__(self, home):
        home.mkdir(exist_ok=True)
        self.path = home / 'events.jsonl'
        self.events = []
        self.offset = 0
        if self.path.exists():
            with self.path.open() as f:
                fcntl.flock(f, fcntl.LOCK_SH)
                lines = f.read().splitlines()
                self.offset = f.tell()
            for n, line in enumerate(lines, 1):
                e = json.loads(line)
                if e.get('seq') != n:
                    raise ValueError(f'non-contiguous journal at {n}')
                self.events.append(e)

    def __iter__(self):
        return iter(self.events)

    def append(self, batch):
        rows = [dict(e, seq=i) for i, e in enumerate(batch, len(self.events)+1)]
        with self.path.open('a') as f:
            fcntl.flock(f, fcntl.LOCK_EX)
            if os.fstat(f.fileno()).st_size != self.offset:
                raise RuntimeError('stale visitor: reload this home')
            f.write(''.join(json.dumps(e, allow_nan=False) + '\n' for e in rows))
            f.flush()
            os.fsync(f.fileno())
            self.offset = f.tell()
        self.events.extend(rows)
        return rows


def load(root):
    if str(root / 'kernel') not in sys.path:
        sys.path.insert(0, str(root / 'kernel'))
    from local import LocalRuntime
    from self import Self

    from embody import Loop
    home = root / 'home'
    history = Journal(home)
    me = Self(history, LocalRuntime(home), by='practice')
    loop = Loop()
    loop.replay(map(json.dumps, history))
    # choose() materialises the neutral prior of EVERY contender. Loop.replay
    # only visits winners. Recover those exact keys from the recorded slates.
    for e in history:
        if e['name'] in ('embody.step', 'embody.wake'):
            for _, kind, pose in e['payload']['state'].get('ready', []):
                loop.score.setdefault(kind + '/' + pose, [1, 1])
    return me, loop


class Workshop:
    def __init__(self, root, plan, archive):
        self.root = root
        self.me, self.loop = load(root)
        self.receipts = {}
        self.order = []
        for e in self.me.history:
            if e['name'] == 'practice.receipt':
                p = e['payload']
                self.receipts[p['job']] = p
                self.order.append(p['job'])
        if 'propose' not in self.me.views:
            self.me.make('view', 'propose', 'Pick the next drill from eligible work and visitor focus', PROPOSE)
        if 'practice' not in self.me.views:
            self.me.make('view', 'practice', 'What happened while the visitor slept', BRIEF, brief=True)
        if not any(e['name'] == 'account.received' for e in self.me.history):
            self.me.learn(archive)
        if 'mission' not in self.me.intents and not self.receipts:
            self.me.want('mission', 'Recover, walk to the line, go out and return without resetting', plan)
            self.me.want('review', 'Inspect the frozen audit and decide what to change; never auto-deploy')

    def inbox(self):
        seen = {e['payload']['id'] for e in self.me.history if e['name'] == 'visitor.note'}
        for path in sorted((self.root / 'inbox').glob('*.json')):
            note = json.loads(path.read_text())
            if path.stem in seen:
                continue
            if note['focus']:
                self.me.hear(event('practice.focus', {'pose': note['focus']}))
            self.me.want('visitor/' + path.stem, note['text'])
            self.me.hear(event('visitor.note', {'id': path.stem, **note}))

    def choose(self, ready):
        self.inbox()
        current = self.loop.pending.get('lab')
        if current:
            if current['act']['job'] not in (x[0] for x in ready):
                raise RuntimeError('unresolved job outside current plan')
            return current['act']
        state = {'subject': 'lab', 'ready': ready}
        step = self.loop.tick(state, lambda s: self.me.view('propose', json.dumps(s)))
        self.me.hear(event('embody.step', step))
        return step['bet']['act']

    def settle(self, act, verified, summary):
        payload = {**act, 'verified': bool(verified), **summary}
        step = self.loop.tick({'subject': 'lab', **payload}, lambda _: None)
        if not step['result'] or step['result']['kept'] != bool(verified):
            raise ValueError('unmatched lab bet')
        events = [event('embody.wake' if step['wake'] else 'embody.step', step), event('practice.receipt', payload)]
        if step['wake']:
            events.append(event('intent.declared', {'name': 'inspect/' + act['pose'],
                          'summary': 'Diagnose ' + act['job'] + ' before the next campaign', 'detail': summary}))
        self.me.hear(*events)
        self.receipts[act['job']] = payload
        self.order.append(act['job'])
        self.verify()

    def verify(self):
        me, loop = load(self.root)
        for key, cold, warm in (('pending', loop.pending, self.loop.pending),
                                ('scores', loop.score, self.loop.score), ('intents', me.intents, self.me.intents),
                                ('brief', me.view('practice'), self.me.view('practice'))):
            if cold != warm:
                raise RuntimeError('cold replay diverged: ' + key)


def evidence(root, me, job):
    """Resolve a wake to an immutable batch, checking every physical receipt."""
    receipt = next((e['payload'] for e in me.history if e['name'] == 'practice.receipt'
                    and e['payload']['job'] == job), None)
    if receipt is None or not re.fullmatch('[a-z0-9-]+', job):
        raise ValueError('need a completed job from the brief')
    folder = root / 'trials' / job
    raw = (folder / 'plan.json').read_bytes()
    digest = hashlib.sha256(raw)
    plan = json.loads(raw)
    samples, worst = 0, None
    for seed, _ in plan['starts']:
        for name in plan['options']:
            if not re.fullmatch('[a-z0-9-]+', name):
                raise ValueError('invalid arm')
            path = folder / f'{seed}-{name}.json'
            raw = path.read_bytes()
            digest.update(raw)
            samples += 1
            r = json.loads(raw)
            if not r['success'] and (worst is None or r['attempts'] > worst['attempts']):
                worst = {'path': str(path.relative_to(root)), 'seed': seed, 'source_tick': r['trap'],
                         'reason': r['reason'], 'attempts': r['attempts'], 'seconds': r['seconds'],
                         'last': [e for e in r['events'] if e['event'] != 'body'][-4:]}
    if digest.hexdigest() != receipt['sha256']:
        raise ValueError('batch no longer matches the event log')
    return {'receipt': receipt, 'verified_records': samples, 'most_retries_on_failure': worst}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root', type=Path)
    p.add_argument('action', choices=('brief', 'ask', 'give', 'case'), nargs='?', default='brief')
    p.add_argument('--job')
    p.add_argument('--focus', choices=('trap', 'left', 'right', 'prone', 'back', 'folded'))
    p.add_argument('--note')
    args = p.parse_args()
    root = args.root.resolve(strict=True)
    if not (root / 'kernel/self.py').is_file():
        p.error('pass the dedicated experiment root')
    if args.action == 'ask':
        if not args.note or not re.fullmatch(r'[^\x00-\x1f]{1,600}', args.note):
            p.error('need --note with 1..600 printable characters')
        inbox = root / 'inbox'
        inbox.mkdir(exist_ok=True)
        path = inbox / (uuid.uuid4().hex + '.json')
        tmp = path.with_suffix('.tmp')
        tmp.write_text(json.dumps({'text': args.note, 'focus': args.focus}))
        os.replace(tmp, path)
        print('Queued for next decision:', path.stem)
        return
    me, loop = load(root)
    if args.action == 'case':
        print(json.dumps(evidence(root, me, args.job), indent=2))
    elif args.action == 'give':
        print(json.dumps(me.give('practice', lambda e: e['name'] in ('practice.receipt', 'practice.done'))))
    else:
        print(json.dumps({'intents': me.intents, 'practice': me.view('practice'), 'score': loop.score}, indent=2))


if __name__ == '__main__':
    main()
