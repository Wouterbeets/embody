"""Read archived measurements from Git, without executing the archived code."""
import json
import subprocess
from pathlib import Path
from statistics import mean

ARCHIVE = '37e4620c0aaa54fad133e97600d2c1d68bd998b5'


def load(path):
    return json.loads(subprocess.check_output(['git', 'show', f'{ARCHIVE}:{path}']))


def figure(rows):
    svg = ['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 780 308" role="img">',
           '<title>Scores after replacing one inherited component, on a scale from zero to one</title>',
           '<rect width="780" height="308" fill="#f8fafc"/>',
           '<g font-family="sans-serif" font-size="16" fill="#0f172a">']
    for i, (task, scores) in enumerate(rows):
        x = 18 + 254 * i
        svg.append(f'<text x="{x}" y="30" font-weight="bold">{task}</text>')
        for j, (label, color, score) in enumerate(zip(
                ['Intact', 'Original history', 'Original loop'],
                ['#047857', '#0369a1', '#a63c16'], scores)):
            y = 62 + j * 75
            svg.extend([f'<text x="{x}" y="{y}">{label}</text>',
                        f'<text x="{x+230}" y="{y}" text-anchor="end">{score:.4f}</text>',
                        f'<rect x="{x}" y="{y+10}" width="230" height="18" fill="#e2e8f0"/>',
                        f'<rect x="{x}" y="{y+10}" width="{230*score:.2f}" height="18" fill="{color}"/>'])
    svg.append('<text x="18" y="284">Mean score, five test seeds per task. Each track runs from 0 to 1.</text></g></svg>')
    return '\n'.join(svg) + '\n'


def main():
    runs = load('bench/causality_ablation/results.json')['runs']
    u = {(r['seed'], r['arm']): r['score']['25']['U'] for r in runs}
    assert len(runs) == len(u) == 180
    for a, b in [('C', 'B'), ('C', 'A'), ('C+CB', 'B+CB')]:
        print(a, 'minus', b, mean(u[i, a] - u[i, b] for i in range(30)))

    data = load('labs/rsi-transfer/runs/gemini-rsi-1/all_results.json')
    keys = ('baseline_score', 'best_score', 'best_test_score', 'baseline_ms', 'best_ms')
    print('Development', {k: data['phase_a'][k] for k in keys})
    labels = {'streaming_ledger_sla': 'Streaming ledger', 'shifting_warehouse': 'Warehouse',
              'noisy_thermostat_grid': 'Thermostat'}
    rows = []
    for run in data['transfer']:
        s = run['state']
        print(run['task'], run['arm'], 'initial train / final test', s['baseline_score'], s['best_test_score'])
        if run['arm'] != 'inherited':
            continue
        scores = []
        for key in ('full_evolved', 'baseline_self', 'baseline_embody'):
            v = run['ablation']['variants'][key]
            assert v['ok_count'] == len(v['episodes']) == 5
            scores.append(mean(e['score'] for e in v['episodes']))
        print('Intact / original history / original loop', scores)
        rows.append((labels[run['task']], scores))
    assert len(rows) == 3
    Path(__file__).with_name('components.svg').write_text(figure(rows))

    for run in load('labs/py-self-veldt/runs/gemini-rsi-1/history.json'):
        obs = run['obs']
        print(run['tier'], run['sha'], {k: obs[k] for k in (
            'total_jsonl_mb', 'rps', 'composite_p95_ms', 'slo_met', 'cold_rebuild_ok', 'parity_ok')})


if __name__ == '__main__':
    main()
