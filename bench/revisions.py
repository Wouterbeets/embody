"""python3 -B -m bench.revisions CLEAN_QWEN_RUN NEW_OUTPUT_DIR

Frozen candidate replay, not new training. Never use audit scores to choose a revision.
"""

import hashlib
import json
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from statistics import mean

from bench.learner_clean import sandbox
from embody import Loop

GATES = [list(range(31000, 31008)), list(range(31008, 31016))]
AUDIT = list(range(41000, 41016))


def replay(source, out):
    rows = [json.loads(line) for line in (source / 'scores.jsonl').read_text().splitlines()]
    train = {f"{r['rep']}-{r['arm']}-{r['turn']}": sum(r['train']) for r in rows}
    families = sorted({key.rsplit('-', 1)[0] for key in train})
    code = {key: (source / f'{key}.jq').read_text() for key in train}
    plan = {'gates': GATES, 'audit': AUDIT, 'rule': 'strictly higher paired mean, errors score zero',
            'sha256': {k: hashlib.sha256(v.encode()).hexdigest() for k, v in code.items()}}
    out.mkdir(parents=True, exist_ok=False)
    (out / 'plan.json').write_text(json.dumps(plan, indent=2))
    choices = {f: {'first': 0, 'latest': 2, 'train': max(range(3), key=lambda t: train[f'{f}-{t}']),
                   'gate': 0} for f in families}
    loop = Loop()
    env = dict(os.environ, SELF_HOME=str(out.resolve() / 'home'), SELF_CALLER='revision-trial')

    def remember(step):
        event = {'name': 'embody.wake' if step['wake'] else 'embody.step', 'payload': step}
        subprocess.run([Path.home() / 'self-fold/self', 'hear'], input=json.dumps(event)+'\n',
                       env=env, text=True, check=True, stdout=subprocess.DEVNULL)

    def episode(pair):
        key, seed = pair
        result = sandbox(code[key], key.split('-')[1], seed)
        return result['score'], result.get('error')

    def race(keys, seeds, label):
        keys = sorted(keys)
        jobs = [(key, seed) for key in keys for seed in seeds]
        scores = {key: [] for key in keys}
        with ThreadPoolExecutor(6) as pool, (out / f'{label}.jsonl').open('w') as log:
            for (key, seed), (score, error) in zip(jobs, pool.map(episode, jobs), strict=True):
                scores[key].append(score)
                print(json.dumps({'key': key, 'seed': seed, 'score': score, 'error': error}), file=log)
        print(label, len(jobs), 'episodes', flush=True)
        return scores

    for turn, seeds in enumerate(GATES, 1):
        trials = {}
        for f, choice in choices.items():
            pair = [f"{f}-{choice['gate']}", f'{f}-{turn}']
            step = loop.tick({'subject': f, 'seeds': seeds}, lambda _, pair=pair: {
                'replace': {'act': pair, 'expect': {'better': True}}})
            remember(step)
            trials[f] = step['bet']['act']
        scores = race({k for pair in trials.values() for k in pair}, seeds, f'gate{turn}')
        for f, (old, new) in trials.items():
            delta = mean(scores[new]) - mean(scores[old])
            step = loop.tick({'subject': f, 'incumbent': old, 'candidate': new,
                              'delta': delta, 'better': delta > 0}, lambda _: None)
            remember(step)
            if step['result']['kept']:
                choices[f]['gate'] = turn

    assert not loop.pending
    (out / 'choices.json').write_text(json.dumps(choices, indent=2))
    audit = race(code, AUDIT, 'audit')
    table = {f: {p: mean(audit[f'{f}-{t}']) for p, t in choices[f].items()} for f in families}
    (out / 'means.json').write_text(json.dumps(table, indent=2))
    for f, row in table.items():
        print(f, choices[f]['gate'], row)
    for policy in ('first', 'latest', 'train', 'gate'):
        values = [v for f in families for v in audit[f"{f}-{choices[f][policy]}"]]
        print(policy, round(mean(values), 2), 'perfect', values.count(200), '/', len(values))


if __name__ == '__main__':
    replay(Path(sys.argv[1]), Path(sys.argv[2]))
