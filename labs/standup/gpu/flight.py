"""One isolated visitor bet: does a GPU-nominated correction transfer to the CPU kitchen?"""
import argparse
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from workshop import event, load


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root', type=Path)
    p.add_argument('campaign', type=Path)
    p.add_argument('gpu_python')
    p.add_argument('cpu_python')
    p.add_argument('--genomes', type=int, default=125000)
    args = p.parse_args()
    root = args.root.resolve()
    path = Path(__file__).parent
    me, loop = load(root)
    if me.state['events']:
        p.error('use a new home: do not overwrite or reselect after an audit')
    prior = args.campaign/'jepa.json'
    me.learn({'from': 'CPU stand-up distillery', 'intent': 'improve K2',
              'record': [event('timing.prior', {'sha256': sha(prior)})]})
    me.want('transfer', 'Beat the inherited prior on five-second stands, without more invalid physics')
    expected = {'better': True}
    step = loop.tick({'subject': 'transfer'}, lambda _: {
        'gpu.search': {'act': {'genomes': args.genomes, 'prior': sha(prior)}, 'expect': expected}})
    me.hear(event('embody.step', step))
    try:
        subprocess.run([args.gpu_python, '-uB', str(path/'screen.py'), str(root), str(prior),
                        '--genomes', str(step['bet']['act']['genomes'])], check=True)
        frozen = root/'finalists.json'
        digest = sha(frozen)
        me.hear(event('screen.frozen', {'sha256': digest, 'selection': json.loads(frozen.read_text())}))
        if sha(prior) != step['bet']['act']['prior']:
            raise ValueError('prior changed')
        subprocess.run([args.cpu_python, '-uB', str(path/'verify.py'), str(args.campaign), str(root),
                        '--audit', str(frozen), '-j', '3'], check=True, env={**os.environ, 'CUDA_VISIBLE_DEVICES': ''})
        rows = [json.loads(line) for line in (root/'audit.jsonl').read_text().splitlines()]
        if sha(frozen) != digest or [r['seed'] for r in rows] != list(range(9100000, 9100064)):
            raise ValueError('incomplete or changed audit')
        stats = {}
        for name in ('teacher', 'prior', 'fast', 'hull'):
            outcomes = [r['results'][name] for r in rows]
            stats[name] = {k: sum(r[k] for r in outcomes) for k in ('success', 'invalid', 'fallen')}
            stats[name]['wins'] = sum(r['success'] and not s['results']['prior']['success']
                                      for r, s in zip(outcomes, rows, strict=True))
            stats[name]['losses'] = sum(not r['success'] and s['results']['prior']['success']
                                        for r, s in zip(outcomes, rows, strict=True))
        # Predeclare the hull finalist; don't cherry-pick a different arm on test.
        better = (stats['hull']['success'] > stats['prior']['success'] and
                  stats['hull']['invalid'] <= stats['prior']['invalid'])
        state = {'subject': 'transfer', 'better': better, 'stats': stats, 'n': len(rows),
                 'audit': sha(root/'audit.jsonl')}
        step = loop.tick(state, lambda _: None)
        me.hear(event('embody.step' if better else 'embody.wake', step))
        if better:
            me.close('transfer', 'observed', 'Positive point difference, not deployment approval')
        else:
            me.want('inspect', 'Inspect proxy errors and regressions before selecting another motion')
        _, cold = load(root)
        if cold.pending or cold.score != loop.score:
            raise RuntimeError('cold replay diverged')
        (root/'verdict.json').write_text(json.dumps(state, indent=2))
        print('Final:', state, flush=True)
    except Exception as exc:
        me.hear(event('screen.error', {'error': str(exc)}))
        me.want('inspect', 'Inspect interrupted search; no transfer verdict')
        raise


if __name__ == '__main__':
    main()
