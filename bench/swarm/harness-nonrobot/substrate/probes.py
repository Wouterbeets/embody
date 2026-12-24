"""Side probes (not the bench): what the kernel changes break or buy. Usage: probes.py BASE VARIANTS_DIR PUB_KERNELS OUT.json"""
import importlib.util, json, shutil, subprocess, sys, tempfile
from pathlib import Path
BASE, VAR, PUB, OUT = map(lambda p: Path(p).resolve(), sys.argv[1:5])
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / 'bench'))
import tasks
out = {}


def load(path, name=[0]):
    name[0] += 1
    s = importlib.util.spec_from_file_location(f'm{name[0]}', path); m = importlib.util.module_from_spec(s); s.loader.exec_module(m)
    return m


def norm(L):
    n = lambda b: [x for x in b] if isinstance(b, list) else [b]
    return json.loads(json.dumps({'score': {k: list(v) for k, v in L.score.items() if list(v) != [1, 1]},
                                  'pending': {k: n(v) for k, v in L.pending.items() if v}}))


# 1. through hh's real runner: a pipelined queue where job 5 is lost, so a miss wakes a (scripted) mind mid-flight
WORLD = '''import json, sys
due = {}
for t in range(30):
    st = {"subject": "queue", "t": t, "arrived_id": t if t < 27 else None, "completed_id": due.pop(t, None), "done": False}
    print(json.dumps(st), flush=True)
    a = json.loads(sys.stdin.readline() or "null")
    if a is not None and a != 5: due[t + 3] = a
'''
REFLEX = '''def propose(st):
    a = st["arrived_id"]
    if a is None: return None
    return {f"dispatch_{a}": {"act": a, "expect": {"completed_id": a}, "within": 3, "parallel": True}}
'''
MIND = '''import os, pathlib
p = pathlib.Path(os.environ["HH_WORK"], "propose.py"); p.write_text(p.read_text() + "# touched\\n") if "def propose(st)" in p.read_text() else p.write_text(%r)
''' % REFLEX
DRIVE = '''import json, sys
sys.path.insert(0, sys.argv[1])
from pathlib import Path
from hh.runner import RunConfig, run_harness
from hh.embody import Loop
d = Path(sys.argv[2])
s = run_harness(RunConfig(world=d/"world.py", mind_cmd=[sys.executable, str(d/"mind.py")], run_dir=d/"run", use_bwrap=False, quiet=True))
L = Loop(); L.replay((d/"run/state/events.jsonl").open())
clean = lambda x: {k: list(v) for k, v in x.items() if list(v) != [1, 1]}
a, b = clean(s["scores"]), clean(L.score)
print(json.dumps({"steps": s["steps"], "wakes": s["wakes"], "kept": s["kept"], "missed": s["missed"], "scored_ids": len(a),
  "replay_equal": a == b, "differs": sorted(k for k in a.keys() | b.keys() if a.get(k) != b.get(k))}))
'''


def runner(hh):
    with tempfile.TemporaryDirectory() as t:
        t = Path(t)
        for n, s in (('world.py', WORLD), ('mind.py', MIND), ('drive.py', DRIVE)): (t / n).write_text(s)
        p = subprocess.run([sys.executable, '-B', str(t / 'drive.py'), str(hh), str(t)], capture_output=True, text=True)
        return json.loads(p.stdout.splitlines()[-1]) if p.returncode == 0 else {'crash': p.stderr.strip().splitlines()[-1]}


out['runner_midflight_promotion'] = {v: runner(p) for v, p in
    [('base', BASE)] + [(v, VAR / v) for v in ('multi', 'multi-always', 'multi-naive', 'multi-decay', 'all')]}
with tempfile.TemporaryDirectory() as t:  # the published pipelined embody.py dropped into hh as is
    shutil.copytree(BASE, Path(t) / 'x', ignore=shutil.ignore_patterns('.git')); shutil.copy(PUB / 'delayed_multi_act/hh/embody.py', Path(t) / 'x/hh/embody.py')
    out['runner_midflight_promotion']['published embody.py'] = runner(Path(t) / 'x')
    p = subprocess.run([sys.executable, '-m', 'unittest', 'discover', '-s', 'tests'], cwd=Path(t) / 'x', capture_output=True, text=True)
    out['published_embody_upstream_tests'] = p.stderr.strip().splitlines()[-1]


# 2. who notices a lost job, and whom do they blame (kernel level, 120 jobs, 12 lost)
def lossy(hh, reflex):
    ns = {}; exec((HERE / f'reflexes/{reflex}/delayed_multi_act.py').read_text(), ns)
    L, k, due = load(hh / 'hh/embody.py').Loop(), ns['initial'](), {}
    lost, blamed, late = set(range(7, 120, 10)), [], []
    for t in range(123):
        st = {'subject': 'queue', 't': t, 'arrived_id': t if t < 120 else None, 'completed_id': due.pop(t, None), 'pending_count': 0, 'done': False}
        s = L.tick(st, lambda x: ns['answer'](k, (json.dumps(x),)))
        k = ns['update'](k, {'name': 'embody.step', 'payload': json.loads(json.dumps(s))})
        if s['result'] and not s['result']['kept']: blamed.append(int(s['result']['id'].split('_')[1]))
        if s['bet'] and s['bet']['act'] not in lost: due[t + 3] = s['bet']['act']
    return {'lost': len(lost), 'misses': len(blamed), 'right_job_blamed': len(lost & set(blamed))}


out['lost_jobs'] = {'base+own bets blocked (clean)': lossy(BASE, 'clean'), 'base+shifted bets (smart)': lossy(BASE, 'smart'),
                    'base+published FROZEN': lossy(BASE, 'pub_frozen'), 'base+void trick': lossy(BASE, 'void'), 'multi+own bets (clean)': lossy(VAR / 'multi', 'clean')}

# 3. incremental fold: an answer() that mutates its knowledge was harmless and no longer is
for v, hh in (('base', BASE), ('fold', VAR / 'fold'), ('published', PUB / 'high_throughput_fold')):
    m = load(hh / 'hh/self.py'); log = tasks.MemoryLog(); upd = lambda k, e: k + [e]; ini = lambda: []
    got = []
    for i in range(4):
        log.append([i]); got.append(m.project(log, ini, upd, lambda k, a=(): (len(k), k.clear())[0]))
    out.setdefault('mutating_answer_counts', {})[v] = got

# 4. logs crossed between kernels: log written by row, replayed by column
K = {'base': BASE, 'multi': VAR / 'multi', 'decay': VAR / 'decay', 'multi-decay': VAR / 'multi-decay'}
cross = {}
for w, hh in K.items():
    lines, live = [], {}
    for task, reflex in (('delayed_multi_act', 'clean'), ('regime_bandit', 'baseline')):
        with tempfile.TemporaryDirectory() as t:
            t = Path(t); shutil.copy(hh / 'hh/self.py', t); shutil.copy(hh / 'hh/embody.py', t); shutil.copy(HERE / f'reflexes/{reflex}/{task}.py', t / 'propose.py')
            body, loop, _, log = tasks._make_runtime(t); spec = tasks.TASK_SPECS[task]
            spec['runner'](body, loop, spec['train_seeds'][0], None); live[task] = norm(loop)
            L = [json.dumps(e) for e in log if e['name'].startswith('embody.')]
        for r, rh in K.items():
            R = load(rh / 'hh/embody.py').Loop(); R.replay(L); cross[f'{task}: {w} -> {r}'] = norm(R) == live[task]
out['cross_replay_equal'] = cross

# 5. positive control: the audit must flag a multi-bet kernel whose replay() still overwrites the pending bet
with tempfile.TemporaryDirectory() as t:
    t = Path(t); s = (VAR / 'multi/hh/embody.py').read_text(); a = "self.pending.setdefault(subject, []).append(step['bet'])"
    assert s.count(a) == 1
    (t / 'embody.py').write_text(s.replace(a, "self.pending[subject] = [step['bet']]")); shutil.copy(BASE / 'hh/self.py', t)
    shutil.copy(HERE / 'reflexes/clean/delayed_multi_act.py', t / 'propose.py')
    p = subprocess.run([sys.executable, '-B', str(HERE / 'episode.py'), str(t), 'delayed_multi_act', '53'], capture_output=True, text=True)
    r = json.loads(p.stdout); out['control_broken_replay'] = {k: r[k] for k in ('score', 'replay_full', 'replay_cuts', 'replay_cuts_bad', 'resume_bad')}
OUT.write_text(json.dumps(out, indent=1)); print(json.dumps(out, indent=1))
