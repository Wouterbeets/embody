"""Serial local Qwen trial. python3 -B -m bench.learner OUT; no inference inside the physics loop."""

import json
import math
import os
import random
import re
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MODEL = 'qwen4-35b-a3b-abliterated'
LIMIT = 200
TASK = '''Design a feedback controller for a simulated inverted pendulum. Keep abs(angle)<0.20 radians for 200 consecutive 20ms steps. Falling ends an episode. Score is surviving steps, averaged over episodes. Speed is rad/s. Gravity accelerates away from zero at 9.81*sin(angle). You choose torque clamped to [-5,5], unit inertia. Motor response is unknown and may change within an episode; there can be external disturbances. Starts and disturbances vary. No time passes while you design. You have three attempts with simulator feedback; final design is evaluated on unseen episodes.
Return only jq 1.8 function definitions, no shell. The runner initializes fresh memory per episode. Define these functions:
def initial: null;
def update($e): .;
def answer($args): ($args[0]|fromjson) as $s | ... ;
You choose memory starting value, update and answer. In update and answer, dot is your current memory. update runs after each decision, receives $e.payload.state (observation at decision time), $e.payload.bet.act (issued torque, null if none). answer runs on the current observation. Both must output exactly one JSON value. $s fields: angle, speed, up (bool), ticks (successful steps so far), done (bool). Return null when done. Use valid jq math (spaces around subtraction, * for multiplication). Output one complete replacement, not a patch.'''
DIRECT = 'Otherwise answer with one numeric torque. The adapter records the selected action. No prediction is required.'
BETS = '''Otherwise answer with an object keyed by strategy ID, each value {act:NUMBER,expect:OBJECT,want:NUMBER,within:INTEGER}. Nonempty expect matches exact top-level fields of a later observation. Predictions already true cannot act! within defaults to 1, counts later observations; while waiting no new action is chosen. No action means zero torque. Highest positive want (0..1, default 1) times (kept+1)/(kept+missed+2) wins, per ID. update also gets $e.payload.result (null or {id,expect,kept} for a previous prediction settled on this state).'''
METHOD = '''Think in past, present, future. Past: what compact view of history captures what matters? Present: update that view with the discrepancy between what you expected and what actually happened. Future: predict how an intervention changes the view. Choose experiments that distinguish rival explanations. Test progress toward the intent, not just command receipt. Revise the representation if evidence contradicts it.'''
EXAMPLE = '''Unrelated example: a greenhouse valve clicks but the soil stays dry. Counting clicks predicts nothing useful. Remember moisture before watering, compare the later reading against evaporation, and test a different water source if the predicted moisture gain fails. A successful intervention changes the plant's condition, not just the actuator log.'''
ARMS = {'A': DIRECT, 'B': BETS, 'C': BETS+'\n'+METHOD, 'D': BETS+'\n'+METHOD+'\n'+EXAMPLE}


def evaluate(source, direct, seed):
    from bench.fold import ask, follow, run
    os.environ['SELF_HOME'] = '/tmp/body'
    subprocess.run(['self', 'make', 'view', 'propose', 'balance', '--fold', '--consumes',
                    'embody.step,embody.wake'], input=source, text=True, check=True, stdout=subprocess.DEVNULL)
    rng = random.Random(seed)
    angle = rng.choice([-1, 1]) * rng.uniform(.065, .12)
    speed = rng.uniform(-.08, .08)
    polarity = rng.choice([-1, 1])
    gain = rng.uniform(.85, 1.15)
    switch = rng.randint(60, 110)
    kick = rng.choice([-1, 1]) * rng.uniform(.32, .58)
    trace = []

    def states():
        for t in range(LIMIT + 1):
            up = abs(angle) < .2
            yield {'angle':angle, 'speed':speed, 'up':up, 'ticks':t if up else t-1, 'done':not up or t == LIMIT}
            if not up:
                break

    def raw():
        with follow('view', 'propose') as view, follow('hear') as writer:
            for state in states():
                a = json.loads(ask(view, [json.dumps(state)]))
                ask(writer, {'name': 'embody.step', 'payload': {'state': state, 'bet': {'act': a}}})
                yield a

    for t, act in enumerate(raw() if direct else run(states())):
        if abs(angle) >= .2 or t == LIMIT:
            break
        if act is not None and (type(act) not in (float, int) or not math.isfinite(act)):
            raise ValueError('torque must be a finite number')
        torque = min(5, max(-5, act or 0))
        trace.append([t, round(angle, 5), round(speed, 5), round(torque, 4)])
        if t == switch:
            polarity *= -1
            speed += kick
        speed += .02 * (9.81 * math.sin(angle) + polarity * gain * torque)
        angle += .02 * speed
    events = [json.loads(x) for x in Path('/tmp/body/events.jsonl').read_text().splitlines()]
    results = [e['payload']['result'] for e in events if e['payload'].get('result')]
    score = len(trace) - int(abs(angle) >= .2)
    return {'score':score, 'kept':sum(r['kept'] for r in results), 'settled':len(results),
            'trace':trace, 'switch':switch, 'end':[angle, speed]}


def sandbox(source, arm, seed):
    cmd = ['bwrap', '--unshare-all', '--die-with-parent', '--ro-bind', '/usr', '/usr',
           '--symlink', 'usr/bin', '/bin', '--symlink', 'usr/lib', '/lib', '--symlink', 'usr/lib', '/lib64',
           '--tmpfs', '/tmp', '--proc', '/proc', '--dev', '/dev', '--clearenv', '--setenv', 'PATH', '/opt/bin:/usr/bin',
           '--ro-bind', str(Path.home()/'self-fold/self'), '/opt/bin/self', '--chdir', '/sim']
    for file in ['embody.py', 'bench/fold.py', 'bench/learner.py']:
        cmd += ['--ro-bind', str(ROOT/file), '/sim/'+file]
    cmd += ['python3', '-B', '-m', 'bench.learner', 'episode', arm, str(seed)]
    try:
        p = subprocess.run(cmd, input=source, text=True, capture_output=True, timeout=8, check=False)
        if p.returncode:
            return {'score': 0, 'error': p.stderr[:850]}
        return json.loads(p.stdout)
    except subprocess.TimeoutExpired:
        return {'score': 0, 'error': 'controller timed out'}


def generate(messages, seed):
    payload = {'model':MODEL, 'messages':messages, 'temperature':.55, 'seed':seed, 'max_tokens':8192,
               'reasoning_effort':'high', 'stream':False}
    req = urllib.request.Request('http://127.0.0.1:8080/v1/chat/completions',
                                 data=json.dumps(payload).encode(), headers={'Content-Type':'application/json'})
    with urllib.request.urlopen(req, timeout=1200) as reply:
        result = json.load(reply)
    choice = result['choices'][0]
    text = choice['message'].get('content') or ''
    blocks = re.findall(r'```[^\n]*\n(.*?)```', text, re.DOTALL)
    return (blocks[-1] if blocks else text).strip(), result.get('usage'), choice['finish_reason']


def feedback(rows):
    if any('error' in r for r in rows):
        return next(r['error'] for r in rows if 'error' in r)
    def sample(r):
        tr = r['trace']
        return {'score':r['score'], 'samples':tr[:5]+tr[5::20]+tr[-5:], 'end':r['end']}
    return 'Simulator results; samples = [t,angle,speed,torque], end = [angle,speed]: '+json.dumps([sample(r) for r in rows])


def trial(out):
    out.mkdir(parents=True, exist_ok=False)
    for rep in range(3):
        order = list(ARMS)
        random.Random(71+rep).shuffle(order)
        for arm in order:
            messages = [{'role':'user', 'content':TASK+'\n'+ARMS[arm]}]
            for turn in range(3):
                prefix = out/f'{rep}-{arm}-{turn}'
                print('request', prefix.name, flush=True)
                start = time.monotonic()
                source, usage, finish = generate(messages, 1000+10*rep+turn)
                seconds = round(time.monotonic()-start, 2)
                prefix.with_suffix('.jq').write_text(source)
                train = [sandbox(source, arm, 10*rep+i) for i in range(4)]
                test = [sandbox(source, arm, 100+i) for i in range(8)] if turn == 2 else []
                record = {'rep':rep, 'arm':arm, 'turn':turn, 'seconds':seconds, 'usage':usage, 'finish':finish,
                          'train':[r['score'] for r in train], 'test':[r['score'] for r in test],
                          'errors':sum('error' in r for r in train+test)}
                prefix.with_suffix('.json').write_text(json.dumps(dict(record, episodes=train+test)))
                with (out/'scores.jsonl').open('a') as f:
                    print(json.dumps(record), file=f)
                print(json.dumps(record), flush=True)
                messages.extend([{'role':'assistant','content':source or '(empty)'},
                                 {'role':'user','content':feedback(train)+'\nImprove or retain your controller. Return only complete jq definitions.'}])


if __name__ == '__main__':
    if sys.argv[1] == 'episode':
        print(json.dumps(evaluate(sys.stdin.read(), sys.argv[2]=='A', int(sys.argv[3]))))
    else:
        trial(Path(sys.argv[1]))
