"""python3 -B -m bench [world]. Keep the driver outside the body."""
import argparse
import json
import os
import shlex
import socket
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from embody import Loop

from .worlds import WORLDS

HERE = Path(__file__).resolve().parent


class Body:
    def __init__(self, home, goal, door=None):
        home.mkdir(mode=0o700)
        self.home, self.door = home, door
        self.env = dict(os.environ, SELF_HOME=str(home), SELF_CALLER='bench')
        self.child = None
        self.ms = []
        self.command('make', 'view', 'experience', 'Bets, trust and recent outcomes [tail length]',
                     '--brief', '--consumes', 'script.installed,embody.step,embody.wake,bench.result',
                     text=(HERE / 'experience.py').read_text())
        self.record('intent.declared', name=home.name, summary=goal, description=goal)

    def command(self, *args, text='', caller='bench'):
        result = subprocess.run(['self', *args], input=text, env=dict(self.env, SELF_CALLER=caller),
                                text=True, capture_output=True, check=False)
        if result.returncode:
            raise RuntimeError(result.stderr or result.stdout)
        return result.stdout

    def record(self, event, **payload):
        self.command('hear', text=json.dumps({'name': event, 'payload': payload}) + '\n')

    def install(self, expression, caller='bench', history=False):
        # $s is the current observation. Only a history-aware view reads events from stdin.
        flags = 'cs' if history else 'cn'
        program = expression if history else '$s | ' + expression
        script = f'#!/bin/sh\nexec jq -{flags} --argjson s "$1" {shlex.quote(program)}\n'
        consumes = ['--consumes', 'embody.wake'] if history else []
        self.command('make', 'view', 'propose', self.home.name + ' policy', *consumes,
                     text=script, caller=caller)

    def tick(self, **state):
        cold = self.child is None
        if cold:
            # Keep failure evidence even when a bad view kills the loop before it can log a turn.
            with (self.home / 'stderr.log').open('a') as errors:
                self.child = subprocess.Popen([sys.executable, '-B', HERE.parent / 'embody.py'],
                                              env=self.env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                              stderr=errors, text=True)
        p = self.child
        start = time.perf_counter_ns()
        p.stdin.write(json.dumps(state) + '\n')
        p.stdin.flush()
        line = p.stdout.readline()
        if not line:
            self.stop()
            raise ChildProcessError((self.home / 'stderr.log').read_text()[-1024:])
        if not cold:
            self.ms.append((time.perf_counter_ns() - start) / 1e6)
        return json.loads(line)

    def stop(self):
        if self.child is not None:
            self.child.communicate(timeout=5)
            self.child = None

    def visit(self, replacement):
        if not self.door:
            self.install(replacement, caller='second-visitor')
            return
        # Optional external visitor gets a nudge, not authority to send actions over the socket.
        wake = self.command('watch', '--after', 'empty', '--timeout', '2s', 'embody.wake')
        with socket.socket(socket.AF_UNIX) as sock:
            sock.settimeout(120)
            sock.connect(self.door)
            note = {'home': str(self.home), 'wake': json.loads(wake.splitlines()[0])}
            sock.sendall((json.dumps(note) + '\n').encode())
            with sock.makefile('rb') as reply:
                if reply.readline(32) != b'resume\n':
                    raise ValueError('visitor must reply resume followed by a newline')


def run(root, name, wins=1000, door=None):
    world = WORLDS[name]
    body = Body(root / name, world.__doc__, door)
    try:
        summary = world(body, wins) if name in ('flip', 'adapt') else world(body)
    finally:
        body.stop()
    body.record('bench.result', summary=summary)
    return body, summary


def core_cost(n=10000):
    loop = Loop()

    def propose(state):
        return {'advance': {'act': 1, 'expect': {'x': state['x'] + 1}}}

    start = time.perf_counter_ns()
    for x in range(n):
        loop.tick({'x': x}, propose)
    return (time.perf_counter_ns() - start) / n / 1000


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('world', nargs='?', choices=['all', *WORLDS], default='all')
    parser.add_argument('--out', type=Path, help='new directory to keep the bodies in')
    parser.add_argument('--wins', type=int, default=1000, help='successful ticks before reversal')
    parser.add_argument('--socket', help='handoff only: nudge a local visitor instead of the scripted one')
    args = parser.parse_args()
    if args.wins < 1 or (args.socket and args.world != 'handoff'):
        parser.error('use positive --wins and only pass --socket with handoff')
    if args.out:
        root = args.out.resolve()
        root.mkdir(mode=0o700, parents=True)
    else:
        root = Path(tempfile.mkdtemp(prefix='embody-bench-'))
    print(f'Homes: {root}\nLoop.tick in memory, one proposal: {core_cost():.2f} us/turn (mean)')
    for name in WORLDS if args.world == 'all' else [args.world]:
        print(f'{name:10}', end=' ', flush=True)
        body, summary = run(root, name, args.wins, args.socket)
        p95 = statistics.quantiles(body.ms, n=100, method='inclusive')[94] if len(body.ms) > 1 else body.ms[0]
        print(f'{summary}  [warm ms: median {statistics.median(body.ms):.2f}, p95 {p95:.2f}]')
    example = root / 'handoff' if args.world == 'all' else body.home
    print(f'\nInspect: SELF_HOME={shlex.quote(str(example))} self')


if __name__ == '__main__':
    main()
