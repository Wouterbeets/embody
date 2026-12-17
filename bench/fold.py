"""Run the unchanged loop with a fold proposer: python3 -B -m bench.fold."""

import json
import os
import subprocess
import sys
from pathlib import Path

from embody import Loop


def follow(verb, *args):
    return subprocess.Popen(['self', verb, '--follow', *args], text=True,
                            stdin=subprocess.PIPE, stdout=subprocess.PIPE)


def ask(proc, value):
    print(json.dumps(value), file=proc.stdin, flush=True)
    reply = proc.stdout.readline()
    if not reply:
        raise RuntimeError(f'{proc.args} closed without replying')
    return reply.strip()


def run(states):
    loop = Loop()
    with (Path(os.environ['SELF_HOME']) / 'events.jsonl').open() as events:
        loop.replay(events)
    with follow('view', 'propose') as view, follow('hear') as writer:
        def propose(state):
            return json.loads(ask(view, [json.dumps(state)]))

        for state in states:
            step = loop.tick(state, propose)
            name = 'embody.wake' if step['wake'] else 'embody.step'
            receipt = ask(writer, {'name': name, 'payload': step})
            if len(receipt) != 32 or not all(c in '0123456789abcdef' for c in receipt):
                raise RuntimeError('invalid event receipt')
            yield step['bet']['act'] if step['bet'] else None


if __name__ == '__main__':
    for action in run(map(json.loads, sys.stdin)):
        print(json.dumps(action), flush=True)
