"""In-process worker: one episode through the bench's own runner, keeping the log and the loop, then a replay audit.
usage: episode.py WORK_DIR TASK SEED  (WORK_DIR holds self.py, embody.py, propose.py)"""
import json, sys
from collections import Counter
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent / 'bench'))
import tasks


def norm(loop):
    """score without never-played default entries, and pending bets, both through JSON"""
    score = {k: list(v) for k, v in loop.score.items()}
    fresh = list(type(loop)().score['x']) if hasattr(loop.score, 'default_factory') else [1, 1]
    score = {k: v for k, v in score.items() if v != fresh}
    return json.loads(json.dumps({'score': score, 'pending': {k: v for k, v in loop.pending.items() if v}}))


def main():
    work, task, seed = Path(sys.argv[1]), sys.argv[2], int(sys.argv[3])
    spec = tasks.TASK_SPECS[task]
    body, loop, _, log = tasks._make_runtime(work)
    res = spec['runner'](body, loop, seed, spec['budget_s'])
    live = norm(loop)
    events = [e for e in log if e['name'].startswith('embody.')]
    lines = [json.dumps(e) for e in log if e['name'].startswith('embody.') or e['name'] == 'view.made']
    embody = sys.modules[type(loop).__module__]
    wakes = Counter(e['payload']['wake'] for e in events if e['payload']['wake'])
    kept = Counter(e['payload']['result']['kept'] for e in events if e['payload']['result'])
    fresh = embody.Loop(); fresh.replay(lines)
    # crash/resume: replay a prefix, then replay the rest in the same loop (state must be a pure left fold)
    n, bad = len(lines), 0
    cuts = sorted({n * i // 20 for i in range(1, 20)}) if n < 1000 else [n // 3]
    for c in cuts:
        a = embody.Loop(); a.replay(lines[:c]); a.replay(lines[c:]); bad += norm(a) != live
    # live re-tick from a replayed prefix must reproduce the logged result/bet of every later step
    retick_bad = 0
    if n < 1000:
        for c in cuts:
            a = embody.Loop(); a.replay(lines[:c])
            hist = [json.loads(x) for x in lines[:c]]
            ns = {}; exec((work / 'propose.py').read_text(), ns)
            for x in lines[c:]:
                ev = json.loads(x)
                def prop(st):
                    k = ns['initial']()
                    for h in hist: k = ns['update'](k, h)
                    return json.loads(json.dumps(ns.get('answer')(k, (json.dumps(st),))))
                s = a.tick(ev['payload']['state'], prop)
                if json.loads(json.dumps(s)) != ev['payload']:
                    retick_bad += 1; break
                hist.append(ev)
    print(json.dumps({'ok': True, 'seed': seed, 'score': res['score'], 'elapsed_ms': res['elapsed_ms'],
                      'metrics': res['metrics'], 'wakes': dict(wakes), 'kept': kept[True], 'missed': kept[False],
                      'replay_full': norm(fresh) == live, 'replay_cuts': len(cuts), 'replay_cuts_bad': bad,
                      'resume_bad': retick_bad, 'n_pending_end': len(live['pending'])}))


main()
