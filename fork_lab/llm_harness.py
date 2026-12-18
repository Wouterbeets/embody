#!/usr/bin/env python3
"""No-network bwrap Causal Fork evaluator + 8-draw local Qwen runner (DO NOT RUN GPU UNTIL COORDINATED).

Safety guarantees:
- Untrusted LLM-authored Python NEVER executes in the host process.
- Runs inside ephemeral `bwrap --unshare-all --clearenv` + `prlimit --as=268435456 --cpu=6 --fsize=262144 --nofile=64`.
- World, simulator forks, baselines, and scoring stay strictly outside the sandbox.
- Syntax/runtime/timeout/OOM errors score uniform chance (Brier=0.6667, NLL=1.0986) — never excluded.
"""

import argparse
import hashlib
import json
import math
import os
import random
import re
import selectors
import statistics
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

FORK_LAB = Path(__file__).resolve().parent
SELF_DIR = Path.home() / 'self-primitives'
sys.path.insert(0, str(FORK_LAB))

from assay import OUTCOMES, _baseline_probs, acc, brier, generate_trajectory, nll, normalize_probs  # noqa: E402
from llm_prompts import build_cell_prompt, planned_cells  # noqa: E402
from worlds import AlienWorld, make_vocab  # noqa: E402

UNIFORM = {-1: 1 / 3, 0: 1 / 3, 1: 1 / 3}
CHANCE_BRIER = round(brier(UNIFORM, 0), 4)
CHANCE_NLL = round(nll(UNIFORM, 0), 4)


def bwrap_guest_cmd(cpu=6):
    return [
        'bwrap', '--die-with-parent', '--new-session', '--unshare-all', '--clearenv',
        '--ro-bind', '/usr', '/usr',
        '--symlink', 'usr/bin', '/bin', '--symlink', 'usr/lib', '/lib', '--symlink', 'usr/lib', '/lib64',
        '--proc', '/proc', '--dev', '/dev', '--tmpfs', '/tmp',
        '--setenv', 'PATH', '/usr/bin',
        '--setenv', 'PYTHONHASHSEED', '0',
        '--setenv', 'PYTHONPATH', '/kernels',
        '--ro-bind', str(SELF_DIR / 'self.py'), '/kernels/self.py',
        '--chdir', '/tmp',
        'prlimit', '--as=268435456', f'--cpu={cpu}', '--fsize=262144', '--nofile=64', '--',
        'python3', '-B', '-c', (FORK_LAB / 'llm_worker.py').read_text(),
    ]


class SandboxedPredictor:
    def __init__(self, code, timeout=4.0, cpu=6):
        self.timeout = timeout
        self.errors = tempfile.TemporaryFile()
        self.proc = subprocess.Popen(
            bwrap_guest_cmd(cpu=cpu),
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=self.errors,
        )
        self.sel = selectors.DefaultSelector()
        self.sel.register(self.proc.stdout, selectors.EVENT_READ)
        try:
            self._send({'code': code})
            ready = self._recv()
            if not ready.get('ready'):
                raise RuntimeError(ready.get('error', 'worker failed to initialize'))
        except Exception:
            self.close()
            raise

    def _send(self, obj):
        self.proc.stdin.write(json.dumps(obj).encode() + b'\n')
        self.proc.stdin.flush()

    def _recv(self):
        buf = bytearray()
        deadline = time.monotonic() + self.timeout
        while not buf.endswith(b'\n'):
            rem = deadline - time.monotonic()
            if rem <= 0 or not self.sel.select(timeout=rem):
                raise TimeoutError('sandboxed fold timed out')
            chunk = os.read(self.proc.stdout.fileno(), 65536)
            if not chunk:
                self.errors.seek(0)
                err = self.errors.read().decode(errors='replace').strip().splitlines()
                raise RuntimeError(err[-1][:250] if err else 'worker exited unexpectedly')
            buf.extend(chunk)
            if len(buf) > 262144:
                raise ValueError('oversized worker reply')
        return json.loads(buf)

    def query(self, mode, events, queries, alt_events=None):
        req = {'mode': mode, 'events': events, 'queries': queries}
        if alt_events is not None:
            req['alt_events'] = alt_events
        self._send(req)
        rep = self._recv()
        if not rep.get('ok'):
            raise RuntimeError(rep.get('error', 'worker error'))
        return [{int(k): v for k, v in p.items()} for p in rep['preds']]

    def close(self):
        try:
            if self.proc.stdin:
                self.proc.stdin.close()
        except OSError:
            pass
        try:
            self.proc.wait(timeout=1)
        except subprocess.TimeoutExpired:
            self.proc.kill()
            self.proc.wait()
        finally:
            self.sel.close()
            self.proc.stdout.close()
            self.errors.close()


def detect_hardcoded_constants(code, dev_vocab):
    """Check whether generated code embeds literal channel or action names from its dev transcript."""
    found = []
    for tok in (*dev_vocab['channels'], *dev_vocab['actions']):
        if f"'{tok}'" in code or f'"{tok}"' in code:
            found.append(tok)
    return found


def evaluate_code_in_sandbox(code, world, *, traj_seed, n_steps=42, fork_ticks=range(18, 42, 2)):
    """Run held-out counterfactual fork assay + latent ablation strictly inside no-network bwrap."""
    _, snapshots = generate_trajectory(world, n_steps, traj_seed)
    checkpoints = []
    for t in fork_ticks:
        _, w_snap, obs_t, hist_t, h_sig = snapshots[t]
        world_steps = [e['payload'] for e in hist_t if e['name'] == 'world.step']
        checkpoints.append((t, w_snap, obs_t, hist_t, h_sig, world_steps))

    # Compute baselines outside sandbox (always available even if guest crashes).
    baselines = {'persistence': [], 'action_blind': [], 'history_blind': []}
    truths = []
    for t, w_snap, obs_t, _, _, world_steps in checkpoints:
        row_truths = []
        for a in w_snap.admissible_actions:
            fork = w_snap.clone()
            _, dy = fork.step(a)
            row_truths.append((a, dy))
            for bname in baselines:
                pb = _baseline_probs(bname, world_steps, obs_t, a)
                baselines[bname].append((brier(pb, dy), nll(pb, dy), acc(pb, dy)))
        truths.append(row_truths)

    def agg(rows):
        return {
            'brier': round(statistics.mean(r[0] for r in rows), 4),
            'nll': round(statistics.mean(r[1] for r in rows), 4),
            'acc': round(statistics.mean(r[2] for r in rows), 4),
        }

    base_out = {k: agg(v) for k, v in baselines.items()}

    buckets = {'intact': [], 'stripped': [], 'shuffled': []}
    guest = None
    try:
        guest = SandboxedPredictor(code, timeout=4.0, cpu=6)
        for idx, (t, w_snap, obs_t, hist_t, h_sig, _) in enumerate(checkpoints):
            mismatch_hist = next(
                (c[3] for c in checkpoints if c[4] != h_sig),
                checkpoints[(idx + len(checkpoints) // 2) % len(checkpoints)][3],
            )
            ctx = {'target_channel': w_snap.y_name, 'admissible': list(w_snap.admissible_actions)}
            queries = [{'obs': dict(obs_t), 'action': a, 'ctx': ctx} for a, _ in truths[idx]]

            p_intact = guest.query('intact', hist_t, queries)
            p_strip = guest.query('stripped', hist_t, queries)
            p_shuf = guest.query('shuffled', hist_t, queries, alt_events=mismatch_hist)

            for (_, dy), pi, ps, pf in zip(truths[idx], p_intact, p_strip, p_shuf):
                ni, ns, nf = normalize_probs(pi), normalize_probs(ps), normalize_probs(pf)
                buckets['intact'].append((brier(ni, dy), nll(ni, dy), acc(ni, dy)))
                buckets['stripped'].append((brier(ns, dy), nll(ns, dy), acc(ns, dy)))
                buckets['shuffled'].append((brier(nf, dy), nll(nf, dy), acc(nf, dy)))

        res = {k: agg(v) for k, v in buckets.items()}
        res.update(base_out)
        res['ok'] = True
        res['error'] = ''
        res['cle_stripped_brier'] = round(res['stripped']['brier'] - res['intact']['brier'], 4)
        res['cle_shuffled_brier'] = round(res['shuffled']['brier'] - res['intact']['brier'], 4)
        res['gain_vs_history_blind'] = round(res['history_blind']['brier'] - res['intact']['brier'], 4)
        return res
    except Exception as exc:
        # Hard failure scores uniform chance — never excluded!
        chance = {'brier': CHANCE_BRIER, 'nll': CHANCE_NLL, 'acc': round(1 / 3, 4)}
        res = {'intact': chance, 'stripped': chance, 'shuffled': chance, **base_out}
        res['ok'] = False
        res['error'] = f'{type(exc).__name__}: {exc}'[:250]
        res['cle_stripped_brier'] = 0.0
        res['cle_shuffled_brier'] = 0.0
        res['gain_vs_history_blind'] = round(res['history_blind']['brier'] - CHANCE_BRIER, 4)
        return res
    finally:
        if guest is not None:
            guest.close()


def evaluate_cell_battery(code, cell):
    """Evaluate one LLM-authored fold across 4 test conditions (held-out + 3-way transfer)."""
    dev_world, _ = build_cell_prompt(cell['arm'], cell['dev_family'], cell['block_seed'])
    other_twin = 'twin_charge' if cell['dev_family'] == 'twin_parity' else 'twin_parity'
    rng = random.Random(cell['block_seed'] + 555)
    v_src = dev_world.vocab
    v_new = make_vocab(rng, exclude_channels=v_src['channels'], exclude_actions=v_src['actions'])

    # Test worlds: 2 seeds per condition (8 worlds x 60 forks = 480 counterfactual forks per draw!).
    conditions = {
        '0_heldout_same_vocab': [
            AlienWorld(cell['dev_family'], seed=cell['block_seed'] * 10 + (1 if cell['dev_family'] == 'twin_parity' else 2) + 17, vocab=v_src),
            AlienWorld(cell['dev_family'], seed=cell['block_seed'] * 10 + 700, vocab=v_src),
        ],
        'i_relabeled_same_rule': [
            AlienWorld(cell['dev_family'], seed=cell['block_seed'] * 10 + 801, vocab=v_new),
            AlienWorld(cell['dev_family'], seed=cell['block_seed'] * 10 + 802, vocab=v_new),
        ],
        'ii_familiar_changed_rule': [
            AlienWorld(other_twin, seed=cell['block_seed'] * 10 + 901, vocab=v_src),
            AlienWorld(other_twin, seed=cell['block_seed'] * 10 + 902, vocab=v_src),
        ],
        'iii_new_dynamics': [
            AlienWorld('alien_lag_shift', seed=cell['block_seed'] * 10 + 951, vocab=v_new),
            AlienWorld('alien_lag_shift', seed=cell['block_seed'] * 10 + 952, vocab=v_new),
        ],
    }

    hardcoded = detect_hardcoded_constants(code, v_src)
    report = {'cell': cell, 'hardcoded_constants': hardcoded, 'conditions': {}}
    for cname, worlds in conditions.items():
        rows = [
            evaluate_code_in_sandbox(code, w, traj_seed=cell['block_seed'] * 100 + i + 1)
            for i, w in enumerate(worlds)
        ]
        report['conditions'][cname] = {
            'ok_rate': round(sum(1 for r in rows if r['ok']) / len(rows), 2),
            'intact_brier': round(statistics.mean(r['intact']['brier'] for r in rows), 4),
            'intact_nll': round(statistics.mean(r['intact']['nll'] for r in rows), 4),
            'intact_acc': round(statistics.mean(r['intact']['acc'] for r in rows), 4),
            'cle_stripped': round(statistics.mean(r['cle_stripped_brier'] for r in rows), 4),
            'cle_shuffled': round(statistics.mean(r['cle_shuffled_brier'] for r in rows), 4),
            'history_blind_brier': round(statistics.mean(r['history_blind']['brier'] for r in rows), 4),
            'gain_vs_history_blind': round(statistics.mean(r['gain_vs_history_blind'] for r in rows), 4),
            'errors': [r['error'] for r in rows if r['error']],
            'worlds': rows,
        }
    return report


def draw_qwen(prompt, seed, model='qwen4-35b-a3b-abliterated'):
    """Single cold local Qwen draw — ONLY invoke after Astra confirms GPU is free!"""
    payload = dict(
        model=model,
        messages=[{'role': 'user', 'content': prompt}],
        temperature=0.55,
        seed=seed,
        max_tokens=8192,
        reasoning_effort='high',
        stream=False,
    )
    req = urllib.request.Request(
        'http://127.0.0.1:8080/v1/chat/completions',
        data=json.dumps(payload).encode(),
        headers={'Content-Type': 'application/json'},
    )
    with urllib.request.urlopen(req, timeout=240) as resp:
        obj = json.load(resp)
    choice = obj['choices'][0]
    text = choice['message'].get('content') or ''
    blocks = re.findall(r'```(?:python|py)?\s*\n(.*?)```', text, re.DOTALL)
    code = (blocks[-1] if blocks else text).strip() + '\n'
    return {'code': code, 'raw': text, 'finish': choice['finish_reason'], 'usage': obj.get('usage', {})}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('mode', choices=('prep', 'draw', 'eval'))
    ap.add_argument('out_dir', type=Path)
    ap.add_argument('--confirm-gpu-free', action='store_true', help='Required guard before invoking local Qwen')
    args = ap.parse_args()

    args.out_dir.mkdir(parents=True, exist_ok=True)
    cells = planned_cells()

    if args.mode == 'prep':
        manifest = []
        for c in cells:
            w, prompt = build_cell_prompt(c['arm'], c['dev_family'], c['block_seed'])
            pfile = args.out_dir / f"{c['cell_id']}.prompt"
            pfile.write_text(prompt)
            manifest.append(dict(c, dev_vocab=w.vocab, prompt_sha256=hashlib.sha256(prompt.encode()).hexdigest()))
        (args.out_dir / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n')
        print(f'Prepared {len(manifest)} no-leakage prompts in {args.out_dir} (zero GPU touched).')
        return

    if args.mode == 'draw':
        if not args.confirm_gpu_free:
            raise SystemExit('Refusing to touch GPU without --confirm-gpu-free (coordinate with Astra first!).')
        for c in cells:
            dest = args.out_dir / f"{c['cell_id']}.json"
            if dest.exists():
                continue
            _, prompt = build_cell_prompt(c['arm'], c['dev_family'], c['block_seed'])
            print('draw', c['cell_id'], flush=True)
            t0 = time.monotonic()
            res = draw_qwen(prompt, c['block_seed'])
            res.update(cell=c, seconds=round(time.monotonic() - t0, 2),
                       prompt_sha256=hashlib.sha256(prompt.encode()).hexdigest())
            tmp = dest.with_suffix('.part')
            tmp.write_text(json.dumps(res, indent=2) + '\n')
            tmp.replace(dest)
            print('done', c['cell_id'], res['seconds'], res['finish'], len(res['code']), flush=True)
        return

    if args.mode == 'eval':
        results = []
        for c in cells:
            src = args.out_dir / f"{c['cell_id']}.json"
            if not src.exists():
                continue
            item = json.loads(src.read_text())
            rep = evaluate_cell_battery(item['code'], c)
            rep['draw_meta'] = {k: item.get(k) for k in ('seconds', 'finish', 'usage')}
            results.append(rep)
            print(c['cell_id'], 'hardcoded=', rep['hardcoded_constants'],
                  {k: (v['intact_brier'], v['cle_shuffled']) for k, v in rep['conditions'].items()}, flush=True)
        (args.out_dir / 'eval_results.json').write_text(json.dumps(results, indent=2) + '\n')


if __name__ == '__main__':
    main()
