#!/usr/bin/env python3
"""Minimal reference runtime (history + execute + CLI) for self.py."""

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from self import EVENT_NAME, Self, project


def parse_event_line(line):
    try:
        obj = json.loads(line)
    except json.JSONDecodeError:
        return None
    name = obj.get('name') if isinstance(obj, dict) else None
    if isinstance(name, str) and EVENT_NAME.match(name) and 'payload' in obj:
        return {'name': name, 'payload': obj['payload']}


class MemoryLog:
    def __init__(self):
        self._events = []

    def __iter__(self):
        return (json.loads(json.dumps(e)) for e in self._events)

    def append(self, batch):
        committed = []
        for event in batch:
            record = {'seq': len(self._events) + 1, **event}
            self._events.append(record)
            committed.append(json.loads(json.dumps(record)))
        return committed


class FileLog:
    def __init__(self, home):
        self.home = Path(home)
        self.path = self.home / 'events.jsonl'

    def __iter__(self):
        if not self.path.exists():
            return iter(())
        return (json.loads(line) for line in self.path.read_text().splitlines() if line.strip())

    def append(self, batch):
        self.home.mkdir(parents=True, exist_ok=True)
        seq = sum(1 for _ in self)
        committed = []
        with self.path.open('a') as f:
            for event in batch:
                seq += 1
                record = {'seq': seq, **event}
                f.write(json.dumps(record) + '\n')
                committed.append(json.loads(json.dumps(record)))
        return committed


class LocalRuntime:
    def __init__(self, home=None, timeout=5, max_bytes=65536):
        self.home = Path(home) if home is not None else None
        self.timeout = timeout
        self.max_bytes = max_bytes

    def _scrubbed_env(self):
        env = {'PATH': '/usr/bin:/bin', 'TZ': 'UTC', 'LC_ALL': 'C', 'PYTHONHASHSEED': '0'}
        env.update({k: v for k, v in os.environ.items() if k.startswith('SELF_') and k != 'SELF_HOME'})
        return env

    def _exec_script(self, script, history, args, env, cwd=None, timeout=None):
        raw = ''.join(json.dumps(e) + '\n' for e in history)
        with tempfile.TemporaryDirectory() as tmp:
            exe = Path(tmp, 'run')
            exe.write_text(script)
            exe.chmod(0o700)
            out = subprocess.check_output(
                [str(exe), *args], input=raw, text=True, env=env, cwd=cwd or tmp, timeout=timeout)
        return out

    def read(self, spec, history, args):
        source = spec['source']
        if isinstance(source, str) and source.startswith('#!'):
            out = self._exec_script(source, history, args, self._scrubbed_env(), timeout=self.timeout)
            return out[:self.max_bytes]
        ns = {}
        exec(source, ns)
        return project(
            history,
            ns.get('initial', lambda: None),
            ns['update'],
            ns.get('answer', lambda knowledge, _=(): knowledge),
            args,
        )

    def act(self, spec, history, args):
        source = spec['source']
        if isinstance(source, str) and source.startswith('#!'):
            env = dict(os.environ, **({'SELF_HOME': str(self.home)} if self.home else {}))
            out = self._exec_script(source, history, args, env, cwd=os.getcwd())
            lines = [(parse_event_line(line), line) for line in out.splitlines()]
            events = [e for e, _ in lines if e]
            shown = ''.join(f'{line}\n' for e, line in lines if not e)
            return shown, events
        ns = {}
        exec(source, ns)
        return ns['act'](list(history), args)


def format_brief(card, home):
    if 'events' not in card:
        return json.dumps(card, indent=2) + '\n'
    out = [f'# self · {home} · {card["events"]} events']
    for title in ('commands', 'views', 'intents'):
        if card[title]:
            out += [f'\n## {title}'] + [f'- {k}: {v}' for k, v in card[title].items()]
    for name, body in card['projected'].items():
        text = body.rstrip() if isinstance(body, str) else json.dumps(body)
        out += [f'\n## view/{name}', text]
    return '\n'.join(out) + '\n'


def main(argv=None):
    home = os.environ.get('SELF_HOME') or ('.' if Path('events.jsonl').exists() else Path.home() / '.self')
    by = os.environ.get('SELF_CALLER', 'mind')
    me = Self(FileLog(home), LocalRuntime(home), by=by)
    cmd, *rest = (argv if argv is not None else sys.argv[1:]) or ['brief']
    if cmd == 'brief':
        print(format_brief(me.brief(*rest), home), end='')
    elif cmd == 'hear':
        me.hear(*(e for line in sys.stdin if (e := parse_event_line(line))))
    elif cmd == 'view':
        result = me.view(rest[0], *rest[1:])
        if rest[0] == 'log' and 'log' not in me.views:
            print(''.join(json.dumps(e) + '\n' for e in result), end='')
        else:
            print(result if isinstance(result, str) else json.dumps(result) + '\n', end='')
    elif cmd == 'run':
        result = me.run(rest[0], *rest[1:])
        print(result if isinstance(result, str) else json.dumps(result) + '\n', end='')
    elif cmd == 'make':
        kind, name, *summary = [a for a in rest if a != '--brief']
        me.make(kind, name, ' '.join(summary), sys.stdin.read(), '--brief' in rest)
    elif cmd == 'retire':
        me.retire(rest[0], rest[1])
    elif cmd == 'want':
        me.want(rest[0], rest[1], ' '.join(rest[2:]))
    elif cmd == 'close':
        me.close(rest[0], rest[1], ' '.join(rest[2:]))
    elif cmd == 'give':
        print(json.dumps(me.give(' '.join(rest))))
    elif cmd == 'learn':
        me.learn(json.load(sys.stdin))
    else:
        raise SystemExit(f'unknown command: {cmd}')


if __name__ == '__main__':
    main()
