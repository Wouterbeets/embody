"""python3 -B -m bench.fold_check with the fold build of self on PATH."""

import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from embody import Loop

# Check the full stream against an independent count on every turn.
COUNTER = '''
def initial: 0;
def update($e): . + 1;
def answer($args): ($args[0] | fromjson) as $s |
    if . != $s.turn then error("missed or duplicated an observation")
    else {walk:{act:"step",expect:{x:($s.x+1)}}} end;
'''

# Remember only the last failed direction. Never read the world's hidden switch.
ADAPT = '''
def update($e): $e.payload.result.id;
def answer($args): (. // "") as $failed | ($args[0] | fromjson) |
    {right:{act:1,expect:{x:(.x+1)}}, left:{act:-1,expect:{x:(.x+1)},want:0.8}}
    | del(.[$failed]);
'''


def install(source, consumes):
    subprocess.run(['self', 'make', 'view', 'propose', 'walk', '--fold', '--consumes', consumes],
                   input=source, text=True, check=True, stdout=subprocess.DEVNULL)


def start():
    return subprocess.Popen([sys.executable, '-B', '-m', 'bench.fold'], text=True,
                            stdin=subprocess.PIPE, stdout=subprocess.PIPE)


def tick(proc, turn, x):
    print(json.dumps({'turn': turn, 'x': x}), file=proc.stdin, flush=True)
    return json.loads(proc.stdout.readline())


def measure():
    consumes = 'embody.step,embody.wake'
    install(COUNTER, consumes)
    times = []
    with start() as proc:
        for i in range(10100):
            before = time.perf_counter_ns()
            action = tick(proc, i, i)
            times.append((time.perf_counter_ns() - before) / 1000)
            assert action == 'step'
    warm = sorted(times[100:])
    print('warm us p50/p99/max:', warm[4999], warm[9899], warm[-1],
          'over 2 ms:', sum(t > 2000 for t in warm), '/', len(warm))
    with start() as proc:
        for i, action in enumerate(('step', 'glide'), 10100):
            if action == 'glide':
                install(COUNTER.replace('"step"', '"glide"'), consumes)
            before = time.perf_counter_ns()
            actual = tick(proc, i, i)
            print(action, 'first reply ms:', (time.perf_counter_ns() - before) / 1e6)
            assert actual == action
    loop = Loop()
    with (Path(os.environ['SELF_HOME']) / 'events.jsonl').open() as events:
        loop.replay(events)
    assert loop.score['walk'] == [10102, 1] and loop.pending['']['act'] == 'glide'


def reversal():
    install(ADAPT, 'embody.wake')
    with start() as proc:
        x = 0
        for i in range(1010):
            act = tick(proc, i, x)
            assert act == (1 if i < 1002 else -1)
            x += act if i < 1000 else -act
    print('reversal: 1000 wins, 2 wrong moves, 8 recovered')


if __name__ == '__main__':
    for experiment in (measure, reversal):
        with tempfile.TemporaryDirectory(dir=Path.home()) as home:
            os.environ['SELF_HOME'] = home
            experiment()
