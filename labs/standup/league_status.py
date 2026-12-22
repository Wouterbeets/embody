"""Read progress, training diagnostics and the frozen verdict. No simulator required."""
import argparse
import json
from pathlib import Path


def show(root):
    def get(name, default=None):
        path = root / (name + '.json')
        return json.loads(path.read_text()) if path.exists() else default

    status = get('status', {'phase': 'initialising'})
    print(root.name, status['phase'], end='')
    if 'complete' in status:
        print(f" {status['complete']}/{status['total']} paired starts", end='')
    print()
    if 'error' in status:
        print(status['error'])
    history = get('evolution', [])
    if history:
        print('Search only: best one-second stands / starts (new seeds each generation)')
        for i, board in enumerate(history):
            print(i + 1, ' '.join(f"{p} {rows[0]['stood']}/{rows[0]['n']}" for p, rows in board.items()))
        print('Last generation: fraction reaching leg swing')
        print(' '.join(f"{p} {rows[0]['launched']}/{rows[0]['n']}" for p, rows in history[-1].items()))
    bank = get('bank/index', {})
    if bank:
        print('Portable selectors:', sum(map(len, bank.values())))
    gate = get('gate')
    if gate:
        print('Frozen:', gate['winner'])
    final = get('results')
    if final:
        print('Blind audit: five-second stands, candidate and teacher; failures charged 15 s')
        for pose, result in final['selected'].items():
            s, baseline = result['candidate_stats'], result['teacher_stats']
            print(f"{pose:7} {result['candidate']:16} {s['stood']}/{s['n']} vs {baseline['stood']}/{baseline['n']} "
                  f"cost {s['penalized_s']:.2f}s vs {baseline['penalized_s']:.2f}s invalid={s['invalid']} "
                  f"{'PASS' if result['passed'] else 'HOLD'}")


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root', type=Path)
    show(parser.parse_args().root)
