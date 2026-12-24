"""Fold task without the 200 ms stop: CPU time (robust to a shared machine) and wall time for all 5000 steps.
Interleaved repeats. fold_timing.py REPS OUT.json"""
import json, shutil, statistics, sys, tempfile, time
from pathlib import Path
H = Path(__file__).resolve().parent; sys.path.insert(0, str(H / 'bench')); import tasks
L = H.parent
ARMS = {'base + clean': (L.parent / 'base', 'clean'), 'base + published FROZEN': (L.parent / 'base', 'pub_frozen'),
        'fold + baseline': (L / 'variants/fold', 'baseline'), 'fold + clean': (L / 'variants/fold', 'clean'),
        'all + clean': (L / 'variants/all', 'clean'), 'fold + published FROZEN': (L / 'variants/fold', 'pub_frozen'),
        'fold-clone + clean': (L / 'variants/fold-clone', 'clean'), 'published MUTABLE kernel + its reflex': (H / 'pub_kernels/high_throughput_fold', 'pub_mutable')}
run, res = tasks.TASK_SPECS['high_throughput_fold']['runner'], {}
with tempfile.TemporaryDirectory() as t:
    for n, (hh, r) in ARMS.items():
        d = Path(t) / n.replace(' ', '_'); d.mkdir()
        for f in ('self.py', 'embody.py'): shutil.copy(hh / 'hh' / f, d)
        shutil.copy(H / f'reflexes/{r}/high_throughput_fold.py', d / 'propose.py')
        res[n] = {'cpu_ms': [], 'wall_ms': [], 'dir': str(d)}
    for i in range(int(sys.argv[1])):
        for n, x in res.items():
            if n == 'base + clean' and i >= 3: continue
            body, loop, _, _ = tasks._make_runtime(Path(x['dir'])); c = time.process_time()
            o = run(body, loop, 31, None); x['cpu_ms'].append((time.process_time() - c) * 1e3); x['wall_ms'].append(o['elapsed_ms'])
            assert o['score'] == 1.0
for n, x in res.items():
    x.pop('dir'); print(f"{n:40} cpu median {statistics.median(x['cpu_ms']):7.1f} min {min(x['cpu_ms']):7.1f} | wall median {statistics.median(x['wall_ms']):7.1f} min {min(x['wall_ms']):7.1f} max {max(x['wall_ms']):7.1f}  n={len(x['cpu_ms'])}")
Path(sys.argv[2]).write_text(json.dumps(res, indent=1))
