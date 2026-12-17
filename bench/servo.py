"""Guest adapter: keep the 500 Hz servo independent of view reconstruction."""

import json
import math
import os
import runpy
import select
import socket
import subprocess
import sys
import traceback
from pathlib import Path


def serve():
    action = {'module': 'stand_core'}
    selected = None
    sample = streak = 0
    pending = False
    policy = None
    with socket.socket(socket.AF_UNIX) as sock:
        sock.connect('/run/robot/robot.sock')
        for i, line in enumerate(sock.makefile('rb')):
            s = json.loads(line)
            if i % 50 == 0:
                sample += 1
                status = s.get('status', s.get('state', '')).lower()
                streak = streak + 1 if status == 'ok' else 0
                s.update(sample=sample, streak=streak, action=action)
                if os.getenv('SELF_HOME'):
                    if policy is None or policy.poll() is not None:
                        policy = subprocess.Popen([sys.executable, '-B', '-m', 'bench.fold'],
                                                  stdin=subprocess.PIPE, stdout=subprocess.PIPE)
                        pending = False
                    if pending and select.select([policy.stdout], [], [], 0)[0]:
                        reply = policy.stdout.readline()
                        if reply:
                            action = json.loads(reply) or action
                            pending = False
                    if not pending:
                        policy.stdin.write((json.dumps(s)+'\n').encode())
                        policy.stdin.flush()
                        pending = True
                Path('latest.tmp').write_text(json.dumps(s))
                os.replace('latest.tmp', 'latest.json')
                if sample % 100 == 1:
                    print('sample', sample, 'streak', streak, 'module', action.get('module'), flush=True)
            s['action'] = action
            try:
                module = action['module']
                if not module.isidentifier():
                    raise ValueError('expected local Python module name')
                path = Path(module+'.py')
                key = (module, path.stat().st_mtime_ns)
                if selected != key:
                    torques = runpy.run_path(str(path))['torques']
                    selected = key
                u = torques(s)
                if len(u) != 12 or not all(math.isfinite(x) for x in u):
                    raise ValueError('expected 12 finite motor commands')
                sock.sendall((json.dumps({'u': u})+'\n').encode())
            except ConnectionError:
                return
            except Exception:  # noqa: BLE001 - keep receiving frames during live module edits
                if i % 500 == 0:
                    traceback.print_exc()


if __name__ == '__main__':
    serve()
