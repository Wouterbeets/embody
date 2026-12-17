"""RoboCasa's live world and sandbox, with the fold loop instead of legacy Embody."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

MISSION = '''You are the sole visiting mind of a simulated Unitree G1 on the kitchen floor.
Get up from supine, sustain valid unsupported standing, and work toward the official tasks in task.lang.
No resets; one continuous life. Start moving with a small controlled experiment now, then iterate on measured results.
Use the shell inside this disposable workspace only, no network or credential access. Never connect to the control socket,
modify the runtime, fabricate evidence, or touch the simulator. The ONLY way to act is installing the propose view.
At each visit inspect latest.json, tail -n 3 control.log, your notes and your last jq code. Don't dump the event log.
Read /run/robot/spec.json for all 43 joints, limits, initial values and PD gains. ./snap.py -o snap.jpg for cameras.
50Hz observations: latest.json is the exact state; .body contains upright, pelvis_pos, fallen, valid etc. .motors.q and dq.
.rx = world applied command sequence number, .streak = consecutive valid standing observations. Measure physical progress,
not just commands accepted. No act means the simulator retains prior targets. PD q is 43 radians in spec order, may include
kp,kd,dq,tau (43 each); u alternative is 43 normalized torques. Avoid instability. No magic support or teleportation.
Write jq definitions to YOUR OWN file (use Python to generate coefficients if helpful), then run ./install your.jq.
The signed incremental view receives only embody.step and embody.wake events with .payload = {state,bet,result,wake}.
. is memory initialized once; update receives each past event in order. answer gets current state as JSON string args[0].
Define jq functions initial, update($e), answer($args). In answer, ($args[0]|fromjson) is the current observation.
Return an object keyed by stable strategy ID, each value {act: MOTOR_OBJECT, expect: NONEMPTY_OBJECT, within: INTEGER, want: NUMBER}.
Return null to rest. Only positive want (0..1 default 1) x learned trust winner acts. expect matches exact top-level fields
and must NOT already hold. No new choice until matched or within observations expire. For timed trajectories use
$s.tick minus a chosen start tick (50Hz), NOT
memory incremented on replay; installs replay the history and can take seconds. Use tail -n 3 home/events.jsonl for evidence.
No legacy embody CLI. Do not edit home/ directly. Your working directory is a temporary scratchpad wiped when this visit ends; anything you want to survive across visits — control views (./install), helper views (self make view), or notes (self hear) — put it in self (check self brief). Keep working on
physical improvement within this visit; finish with measured best progress and next move. Do not just wait or plan.'''


def prepare(work, *args, **kwargs):
    agent = work / 'agent'
    (agent / 'bench').mkdir(parents=True)
    root = Path(__file__).resolve().parents[1]
    for name in ('embody.py', 'bench/fold.py', 'bench/kitchen.py'):
        shutil.copy2(root / name, agent / name)
    for name in ('agent_world.py', 'snap.py', 'retina.h'):
        shutil.copy2(casa / name, agent / name)
    from bench.robo import METHOD
    mission = MISSION + '\n' + METHOD + '\nYou have 120 minutes from simulator start. See latest.json t for elapsed seconds.\n'
    (agent / 'MISSION').write_text(mission)
    installer = agent / 'install'
    installer.write_text('''#!/bin/sh
set -eu
stage=$(mktemp -d)
trap 'rm -rf "$stage"' EXIT
make_view() { self make view propose 'G1 kitchen control' --fold --consumes embody.step,embody.wake < "$1"; }
SELF_HOME="$stage" make_view "$1" >/dev/null
SELF_HOME="$stage" self view propose "$(cat latest.json)" | jq -c 'if type=="object" or .==null then . else error("not proposals") end' > "$stage/check"
test -s "$stage/check"
make_view "$1"
''')
    installer.chmod(0o755)
    return mission


def mind():
    agent = Path.cwd()
    mission = (agent / 'MISSION').read_text()
    log = Path('/opt/benchlog/llm_calls.jsonl')
    for visit in range(1, 25):
        calls = [json.loads(line) for line in log.read_text().splitlines()] if log.exists() else []
        remaining = 20 - sum(float(c.get('cost_usd') or 0) for c in calls)
        if remaining < 0.25:
            break
        print('Opus visit', visit, 'remaining', remaining, flush=True)
        with tempfile.TemporaryDirectory(prefix='visit-') as scratch:
            sdir = Path(scratch)
            for name in ('latest.json', 'control.log', 'install', 'snap.py', 'home'):
                src = agent / name
                if src.exists():
                    (sdir / name).symlink_to(src)
            rc = subprocess.call(
                ['claude', '-p', '--model', 'opus', '--effort', 'high',
                 '--max-budget-usd', f'{remaining:.2f}', '--max-turns', '60',
                 '--dangerously-skip-permissions', mission],
                cwd=sdir, stdin=subprocess.DEVNULL,
            )
        print('visit ended', rc, flush=True)
        # A turn limit also exits nonzero. A metered visit can hand off normally.
        if not log.exists() or len(log.read_text().splitlines()) <= len(calls):
            break
        time.sleep(20)


def control():
    from bench.fold import run
    bridge = subprocess.Popen([sys.executable, 'agent_world.py'], stdin=subprocess.PIPE,
                              stdout=subprocess.PIPE, text=True)
    def states():
        streak = 0
        for line in bridge.stdout:
            state = json.loads(line)
            body = state['body']
            streak = streak + 1 if body['valid'] and not body['fallen'] else 0
            state.update(rx=state['applied']['cmd_seq'], streak=streak, valid=body['valid'])
            if state['tick'] % 10 == 0 or not Path('latest.json').exists():
                Path('latest.tmp').write_text(json.dumps(state))
                os.replace('latest.tmp', 'latest.json')
            if state['tick'] % 50 == 0:
                print(state['tick'], 'rx', state['rx'], 'z', body['pelvis_pos'][2], 'up', body['upright'],
                      'valid', state['valid'], 'streak', streak, 'score', state['task']['score'], flush=True)
            # Keep events.jsonl compact over multi-hour runs (rx already records applied.cmd_seq;
            # full applied/retina stay in latest.json)
            state.pop('applied', None)
            state.pop('retina', None)
            if isinstance(state.get('motors'), dict):
                state['motors'].pop('tau', None)
            yield state
    with bridge:
        for act in run(states()):
            print(json.dumps({'acts': [act] if act else []}, allow_nan=False), file=bridge.stdin, flush=True)


if __name__ == '__main__':
    if sys.argv[1:] == ['mind']:
        mind()
    elif sys.argv[1:] == ['control']:
        control()
    else:
        casa = Path.home() / 'embody/bench/robocasa'
        import importlib.util
        os.environ.update(ROBO_TAG='fold', ROBOCASA_TAG='fold-C', ROBO_CLAUDE_BIN='/usr/lib/claude-code/claude',
                          ROBO_SELF_BIN=str(Path.home() / 'self-fold/self'),
                          ROBO_EMBODY_BIN=str(Path(__file__).resolve().parents[1] / 'embody.py'))
        os.environ.pop('ROBO_MIND_CMD', None)
        spec = importlib.util.spec_from_file_location('kitchen_runner', casa / 'run_live.py')
        run_live = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(run_live)
        run_live.prepare_embody = prepare
        os.environ['ROBO_AGENT_CMD'] = '''set -eu
cd /home/agent/work/agent
export SELF_HOME=$PWD/home SELF_CALLER=opus
printf '%s\\n' '{"name":"intent.declared","payload":{"name":"kitchen","summary":"Get up and solve the RoboCasa kitchen tasks","description":"Count only physically valid unsupported standing and official task completions."}}' | self hear
printf '%s\\n' 'def update($e): .; def answer($args): null;' | self make view propose 'Rest until first visit' --fold --consumes embody.wake
python3 -B -m bench.kitchen mind > mind.log 2>&1 &
while :; do python3 -B -m bench.kitchen control >>control.log 2>&1 || echo 'controller stopped' >&2; sleep 2; done'''
        sys.argv = ['kitchen', '--harness', 'claude', '--model', 'opus', '--allow-internet', '--no-bedrock',
                    '--duration-min', '120', '--seed', '42', '--llm-budget-usd', '20']
        run_live.main()
