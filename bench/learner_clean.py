"""Clean 5-arm Qwen4 psychotechnology delivery benchmark.

Fixes two confounds found in the initial 36-turn trial (qwen-20261217T163959Z):
  1. Syntax/schema confound (72% crash rate buried Arm D): adds a concise jq 1.8
     syntax reminder + up to 2 physics-free compile/schema repair retries per turn
     (logged separately as `syntax_retries` so authoring friction stays visible).
  2. Clock-bet confound (80% of compiling B/C/D runs were forced into {ticks: t+1}):
     exposes `toward_zero` (bool: angle*speed < 0 or |angle| < 0.02) in $s so bets
     like `expect: {toward_zero: true}` are genuinely falsifiable in 1-4 ticks before
     falling, and tracks `non_clock_bets` vs `clock_bets`.
  3. Clean factorial arms: adds A1 (DIRECT + METHOD) to isolate Past/Present/Future
     independently of the bet wrapper:
       A0 = DIRECT
       A1 = DIRECT + METHOD
       B0 = BETS
       B1 = BETS + METHOD
       B2 = BETS + METHOD + EXAMPLE

Usage:
    python3 -B -m bench.learner_clean OUT_DIR [--reps 3]
"""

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
MAX_SYNTAX_RETRIES = 2

TASK = '''Design a feedback controller for a simulated inverted pendulum. Keep abs(angle)<0.20 radians for 200 consecutive 20ms steps. Falling ends an episode. Score is surviving steps, averaged over episodes. Speed is rad/s. Gravity accelerates away from zero at 9.81*sin(angle). You choose torque clamped to [-5,5], unit inertia. Motor response (gain and sign/polarity) is unknown and may flip mid-episode; there can be external disturbances. Starts and disturbances vary. No time passes while you design. You have three attempts with simulator feedback; final design is evaluated on unseen episodes.
Return ONLY jq 1.8 function definitions (no shell, no prose). The runner initializes fresh memory per episode. Define:
def initial: null;
def update($e): .;
def answer($args): ($args[0]|fromjson) as $s | ... ;
jq 1.8 rules: use `fabs` (NOT `abs`), put spaces around `-`, use `*` for multiplication, and ensure every branch outputs exactly one JSON value.
In update and answer, dot is your current memory. update runs after each decision and receives $e.payload.state (observation at decision time) and $e.payload.bet.act (issued torque, null if none).
$s fields: angle (float), speed (float), up (bool), toward_zero (bool: true when angle*speed < 0 or |angle| < 0.02), ticks (int), done (bool). Return null when $s.done is true. Output one complete replacement, not a patch.'''

DIRECT = 'Otherwise answer with one finite numeric torque. The adapter records the selected action. No prediction is required.'

BETS = '''Otherwise answer with a JSON object keyed by strategy ID, each value {act:NUMBER, expect:OBJECT, want:NUMBER, within:INTEGER}. Nonempty expect matches exact top-level fields of a later observation. Predictions already true on $s cannot act! When $s.toward_zero is false (falling away), you can bet {toward_zero:true} with within:1..4 to falsify a motor polarity before falling; when already true, you can bet {ticks:($s.ticks+1)}. within defaults to 1 (while waiting, torque is 0). Highest positive want (0..1, default 1) times (kept+1)/(kept+missed+2) wins per ID. update also receives $e.payload.result (null or {id,expect,kept} when a bet settles).'''

METHOD = '''Think in past, present, future. Past: what compact view of history captures what matters (including motor polarity/gain)? Present: update that view with the discrepancy between what you expected and what actually happened. Future: predict how an intervention changes the view. Choose experiments that distinguish rival explanations. Test progress toward the intent, not just command receipt. Revise the representation if evidence contradicts it.'''

EXAMPLE = '''Unrelated example: a greenhouse valve clicks but the soil stays dry. Counting clicks predicts nothing useful. Remember moisture before watering, compare the later reading against evaporation, and test a different water source if the predicted moisture gain fails. A successful intervention changes the plant's condition, not just the actuator log.'''

EMBODY_SRC = (ROOT / 'embody.py').read_text().strip()
SOURCE_PROMPT = (
    'This is driving your body. Use it well.\n'
    '```python\n' + EMBODY_SRC + '\n```\n'
    'Otherwise answer with the proposals object expected by Loop.choose() above (keyed by strategy ID, '
    'each value {act:NUMBER, expect:OBJECT, want:NUMBER, within:INTEGER}). '
    'update($e) receives the full committed step payload {state, result, bet, wake}.'
)

ARMS = {
    'A0': DIRECT,
    'A1': DIRECT + '\n' + METHOD,
    'B0': BETS,
    'B1': BETS + '\n' + METHOD,
    'B2': BETS + '\n' + METHOD + '\n' + EXAMPLE,
    'S0': SOURCE_PROMPT,
    'S1': SOURCE_PROMPT + '\n' + METHOD + '\n' + EXAMPLE,
}


def is_direct(arm):
    return arm.startswith('A')


def evaluate(source, direct, seed, limit=LIMIT):
    from bench.fold import ask, follow, run
    os.environ['SELF_HOME'] = '/tmp/body'
    subprocess.run(
        ['self', 'make', 'view', 'propose', 'balance', '--fold', '--consumes', 'embody.step,embody.wake'],
        input=source, text=True, check=True, stdout=subprocess.DEVNULL,
    )
    rng = random.Random(seed)
    angle = rng.choice([-1, 1]) * rng.uniform(.065, .12)
    speed = rng.uniform(-.08, .08)
    polarity = rng.choice([-1, 1])
    gain = rng.uniform(.85, 1.15)
    switch = rng.randint(60, 110)
    kick = rng.choice([-1, 1]) * rng.uniform(.32, .58)
    trace = []

    def states():
        for t in range(limit + 1):
            up = abs(angle) < .2
            toward_zero = bool((angle * speed < 0.0) or (abs(angle) < 0.02))
            yield {
                'angle': angle,
                'speed': speed,
                'up': up,
                'toward_zero': toward_zero,
                'ticks': t if up else t - 1,
                'done': (not up) or t == limit,
            }
            if not up:
                break

    def raw():
        with follow('view', 'propose') as view, follow('hear') as writer:
            for state in states():
                a = json.loads(ask(view, [json.dumps(state)]))
                ask(writer, {'name': 'embody.step', 'payload': {'state': state, 'bet': {'act': a}}})
                yield a

    for t, act in enumerate(raw() if direct else run(states())):
        if abs(angle) >= .2 or t == limit:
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
    bets = [] if direct else [e['payload']['bet'] for e in events if e['payload'].get('bet')]
    clock_bets = sum(1 for b in bets if set((b.get('expect') or {}).keys()) == {'ticks'})
    non_clock_bets = len(bets) - clock_bets
    score = len(trace) - int(abs(angle) >= .2)
    return {
        'score': score,
        'kept': sum(r['kept'] for r in results),
        'settled': len(results),
        'bets': len(bets),
        'clock_bets': clock_bets,
        'non_clock_bets': non_clock_bets,
        'trace': trace,
        'switch': switch,
        'end': [angle, speed],
    }


def sandbox(source, arm, seed, limit=LIMIT):
    cmd = [
        'bwrap', '--unshare-all', '--die-with-parent', '--ro-bind', '/usr', '/usr',
        '--symlink', 'usr/bin', '/bin', '--symlink', 'usr/lib', '/lib', '--symlink', 'usr/lib', '/lib64',
        '--tmpfs', '/tmp', '--proc', '/proc', '--dev', '/dev', '--clearenv', '--setenv', 'PATH', '/opt/bin:/usr/bin',
        '--ro-bind', str(Path.home() / 'self-fold/self'), '/opt/bin/self', '--chdir', '/sim',
    ]
    for file in ['embody.py', 'bench/fold.py', 'bench/learner_clean.py']:
        cmd += ['--ro-bind', str(ROOT / file), '/sim/' + file]
    cmd += ['python3', '-B', '-m', 'bench.learner_clean', 'episode', arm, str(seed), str(limit)]
    try:
        p = subprocess.run(cmd, input=source, text=True, capture_output=True, timeout=8, check=False)
        if p.returncode:
            return {'score': 0, 'error': p.stderr[:850]}
        return json.loads(p.stdout)
    except subprocess.TimeoutExpired:
        return {'score': 0, 'error': 'controller timed out'}


def smoke_check(source, arm):
    """Physics-free 2-step compile & schema validation (never exposes episode dynamics)."""
    r = sandbox(source, arm, seed=9999, limit=2)
    return r.get('error')


def generate(messages, seed):
    payload = {
        'model': MODEL, 'messages': messages, 'temperature': .55, 'seed': seed,
        'max_tokens': 8192, 'reasoning_effort': 'high', 'stream': False,
    }
    req = urllib.request.Request(
        'http://127.0.0.1:8080/v1/chat/completions',
        data=json.dumps(payload).encode(),
        headers={'Content-Type': 'application/json'},
    )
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
        return {
            'score': r['score'],
            'bets': r.get('bets', 0),
            'non_clock_bets': r.get('non_clock_bets', 0),
            'kept': r.get('kept', 0),
            'settled': r.get('settled', 0),
            'samples': tr[:5] + tr[5::20] + tr[-5:],
            'end': r['end'],
        }

    return 'Simulator results; samples = [t,angle,speed,torque], end = [angle,speed]: ' + json.dumps([sample(r) for r in rows])


def trial(out, reps=3, arm_names=None):
    out.mkdir(parents=True, exist_ok=False)
    selected = list(arm_names) if arm_names else list(ARMS)
    for rep in range(reps):
        order = list(selected)
        random.Random(171 + rep).shuffle(order)
        for arm in order:
            messages = [{'role': 'user', 'content': TASK + '\n' + ARMS[arm]}]
            for turn in range(3):
                prefix = out / f'{rep}-{arm}-{turn}'
                print('request', prefix.name, flush=True)
                start = time.monotonic()
                syntax_retries = 0
                local_msgs = list(messages)
                source, usage, finish = generate(local_msgs, 2000 + 100 * rep + 10 * turn)
                err = smoke_check(source, arm)
                while err and syntax_retries < MAX_SYNTAX_RETRIES:
                    syntax_retries += 1
                    print(f'  syntax retry {syntax_retries} for {prefix.name}', flush=True)
                    local_msgs.extend([
                        {'role': 'assistant', 'content': source or '(empty)'},
                        {'role': 'user', 'content': f'Your jq failed compile/schema check (no simulation ran):\n{err}\nFix ONLY the jq syntax or output schema and return complete jq 1.8 definitions (use fabs, not abs).'},
                    ])
                    source, usage, finish = generate(local_msgs, 2000 + 100 * rep + 10 * turn + syntax_retries)
                    err = smoke_check(source, arm)

                seconds = round(time.monotonic() - start, 2)
                prefix.with_suffix('.jq').write_text(source)
                train = [sandbox(source, arm, 10 * rep + i) for i in range(4)]
                test = [sandbox(source, arm, 100 + i) for i in range(8)] if turn == 2 else []
                all_eps = train + test
                record = {
                    'rep': rep, 'arm': arm, 'turn': turn, 'seconds': seconds,
                    'syntax_retries': syntax_retries, 'usage': usage, 'finish': finish,
                    'train': [r['score'] for r in train],
                    'test': [r['score'] for r in test],
                    'errors': sum('error' in r for r in all_eps),
                    'bets': sum(r.get('bets', 0) for r in all_eps),
                    'non_clock_bets': sum(r.get('non_clock_bets', 0) for r in all_eps),
                    'kept': sum(r.get('kept', 0) for r in all_eps),
                    'settled': sum(r.get('settled', 0) for r in all_eps),
                }
                prefix.with_suffix('.json').write_text(json.dumps(dict(record, episodes=all_eps)))
                with (out / 'scores.jsonl').open('a') as f:
                    print(json.dumps(record), file=f)
                print(json.dumps(record), flush=True)
                messages.extend([
                    {'role': 'assistant', 'content': source or '(empty)'},
                    {'role': 'user', 'content': feedback(train) + '\nImprove or retain your controller. Return only complete jq 1.8 definitions.'},
                ])


if __name__ == '__main__':
    if sys.argv[1] == 'episode':
        lim = int(sys.argv[4]) if len(sys.argv) > 4 else LIMIT
        print(json.dumps(evaluate(sys.stdin.read(), is_direct(sys.argv[2]), int(sys.argv[3]), limit=lim)))
    else:
        reps = 3
        arm_names = None
        if '--reps' in sys.argv:
            reps = int(sys.argv[sys.argv.index('--reps') + 1])
        if '--arms' in sys.argv:
            arm_names = [a.strip() for a in sys.argv[sys.argv.index('--arms') + 1].split(',') if a.strip()]
        trial(Path(sys.argv[1]), reps=reps, arm_names=arm_names)
