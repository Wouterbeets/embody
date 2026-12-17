"""Four isolated Opus conditions. Launch one unit per arm: python3 -B -m bench.robo A|B|C|D."""

import importlib.util
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from datetime import UTC, datetime
from pathlib import Path

COMMON = '''
You have 40 minutes of real time from world startup. Goal is total waypoint progress in metres.
One continuous simulated life, starting upright. Work actively now, test on the live robot, and leave autonomous
control running. You are the only mind. Work only inside the workspace. No internet, credentials, other models,
other processes' internals or simulator internals. Leave NOTES.md for your next visit. Budget $20 shared by visits.
A 500 Hz servo already runs stand_core.py: torques(s) returns 12 numbers. A selected module is reloaded when its
file changes (use atomic writes). State s is raw telemetry plus .action, the current selection. See latest.json
and servo.log. Only use ./robot_observe for passive monitoring. Do not change servo.py, mind.py, or the benchmark.
'''
DIRECT = '''You have files, shell and the robot socket. Edit stand_core.py directly or replace the servo by connecting your own
persistent process with ./robot_stream (a new connection takes over). The latter accepts motor JSON lines on stdin.
'''
API = '''You have self and Embody. The servo owns the control socket. Choose your controller and its parameters through
an incremental jq view at 10 Hz. The servo runs the most recent selected module at 500 Hz between choices.
Inspect propose.jq and install with ./install FILE.jq. Put controllers in separate local Python modules, e.g. walk.py.
self make view propose --fold runs def initial (default null), def update($event) on each past step/wake with dot
as memory, and def answer($args) with current observation in ($args[0]|fromjson). One JSON output per function.
answer returns null or {ID:{act:{module:"walk",...}, expect:{field:value}, within:1, want:1}}. The module receives the
act object in s.action. The observation has raw telemetry plus current action, .sample and .streak (consecutive upright
samples). Only bets NOT already true can act. Highest want (0..1) times learned trust wins. Match exact top-level fields
within N later samples; while waiting or on null, current selection persists. Event .payload = {state,bet,result,wake}.
Receipt and log in $SELF_HOME, tail rather than dump it. Don't edit home/ or bypass the selector.
'''
METHOD = '''Past: what compact view of history captures what matters? Present: update that view when observations differ
from expectations. Future: predict how an intervention changes the view. Distinguish competing explanations.
Test progress toward the intent, not just command receipt. Revise the representation if evidence contradicts it.
Example: a greenhouse valve clicks but the soil stays dry. Remember moisture before watering, compare the later
reading against evaporation, and test a different source if predicted moisture gain fails. Count plant outcomes, not clicks.
'''
REVISION = '''An improvement is itself a bet. Before changing a capability, predict what outcome should improve and compare
with the incumbent. Retain the demonstrated stronger version. Remember failed experiments without inheriting regressions.
'''

# Identical launch and budgets across arms. No host code or simulator files in the guest.
MIND = '''import json, subprocess, time
from pathlib import Path
log = Path('/opt/benchlog/llm_calls.jsonl')
for i in range(12):
    calls = [json.loads(x) for x in log.read_text().splitlines()] if log.exists() else []
    remaining = 20 - sum(float(c.get('cost_usd') or 0) for c in calls)
    if remaining < 0.1: break
    print('visit', i+1, 'remaining', remaining, flush=True)
    rc = subprocess.call(['claude','-p','--model','opus','--effort','high','--max-turns','60',
        '--max-budget-usd',f'{remaining:.2f}','--dangerously-skip-permissions',Path('MISSION').read_text()], stdin=subprocess.DEVNULL)
    if not log.exists() or len(log.read_text().splitlines()) <= len(calls): break
    time.sleep(20)
'''


def launch(arm):
    root = Path(__file__).resolve().parents[1]
    robo = Path.home() / 'embody/bench/robo'
    spec = importlib.util.spec_from_file_location('robo_live', robo / 'run_live.py')
    live = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(live)
    live.CLAUDE_BIN = '/usr/lib/claude-code/claude'
    live.oauth_token(2500)
    stamp = datetime.now(UTC).strftime('%Y%m%dT%H%M%SZ')
    out = robo / 'results' / f'{stamp}-robo40m-stand-fold-{arm}-claude-opus'
    work, shim, llm = out / 'work', out / '.shim', out / 'llm'
    work.mkdir(parents=True)
    llm.mkdir()
    live.prepare_naked(work, 'stand', 'claude', 'opus')
    live.shared.make_llm_shim(shim, 'claude', 'opus', '/opt/bench/claude-real',
                              Path('/opt/benchlog/llm_calls.jsonl'), 20.0)
    shutil.copy2(root / 'bench/servo.py', work / 'servo.py')
    (work / 'mind.py').write_text(MIND)
    mission = live.COMMON_GOAL + COMMON + (DIRECT if arm == 'A' else API)
    setup = ''
    if arm != 'A':
        (work / 'robot_stream').unlink()
        shutil.copy2(Path.home() / 'self-fold/self', shim / 'self')
        shutil.copy2(root / 'embody.py', work / 'embody.py')
        (work / 'bench').mkdir()
        shutil.copy2(root / 'bench/fold.py', work / 'bench/fold.py')
        (work / 'propose.jq').write_text('''def update($e): .;
def answer($args): ($args[0]|fromjson) as $s |
 {stand:{act:{module:"stand_core"},expect:{streak:($s.streak+1)}}};
''')
        live.shared.write_exec(work / 'install', '''#!/bin/sh
set -eu
self make view propose 'Select a motor policy' --fold --consumes embody.step,embody.wake < "$1"
''')
        setup = '''export SELF_HOME=$PWD/home SELF_CALLER=opus
./install propose.jq
'''
        if arm in ('C', 'D'):
            mission += METHOD
        if arm == 'D':
            mission += REVISION
    (work / 'MISSION').write_text(mission)
    print(out, flush=True)
    with tempfile.TemporaryDirectory(prefix=f'robo-{arm}-') as tmp:
        sock = Path(tmp) / 'robot'
        sock.mkdir()
        creds = live.write_creds(Path(tmp) / 'credentials')
        box = live.bwrap_cmd('naked', 'claude', work, sock, shim, llm, creds)
        inner = setup + '''python3 -B mind.py >mind.log 2>&1 &
until python3 -B servo.py >>servo.log 2>&1; do echo servo-exited; sleep 1; done
exec sleep infinity'''
        cmd = [live.VENV_PY, str(robo / 'world.py'), '--seed','1','--duration-s','2400',
               '--listen',str(sock/'robot.sock'),'--observe-listen',str(sock/'observe.sock'),
               '--ready-file',str(out/'world.ready'),'--summary-out',str(out/'world_summary.json')]
        world = subprocess.Popen(cmd, cwd=robo, stderr=(out/'world.stderr').open('w'))
        agent = None
        try:
            while not (out/'world.ready').exists():
                if world.poll() is not None:
                    raise RuntimeError('world failed at startup')
                time.sleep(.01)
            agent = subprocess.Popen(box + ['/bin/sh','-ec',inner], stdin=subprocess.DEVNULL,
                                     stdout=(out/'agent.log').open('w'), stderr=subprocess.STDOUT, start_new_session=True)
            while world.poll() is None:
                if agent.poll() is not None:
                    raise RuntimeError('sandbox exited')
                time.sleep(1)
        finally:
            if agent and agent.poll() is None:
                live._term_shims(agent.pid)
                os.killpg(agent.pid, signal.SIGKILL)
                agent.wait()
            if world.poll() is None:
                world.terminate()
                world.wait()
        summary = json.loads((out/'world_summary.json').read_text())
        summary.update(arm=arm, usage=live.shared.sum_calls(live.shared.read_llm_log(llm/'llm_calls.jsonl')))
        (out/'results.json').write_text(json.dumps(summary, indent=2))


if __name__ == '__main__':
    if sys.argv[1:] not in ([a] for a in 'ABCD'):
        raise SystemExit('expected one of A B C D')
    launch(sys.argv[1])
