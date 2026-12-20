#!/usr/bin/env python3
"""Step-by-step driver for Cross-Model Champion Synthesis (Codex -> Gemini).

Reuses the unmodified embody.py + mini-self substrate and agent_loop.py helpers,
exposing three subcommands so a run_workflow script can invoke fresh Gemini
agent() minds on each wake:
  - prepare-tier --tier <10y|10gb>
  - settle-wake  --tier <10y|10gb> --wake <n>
  - finalize
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

LAB_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(LAB_DIR))

import agent_loop as al  # noqa: E402


def _state_path(run_dir: Path, tier: str) -> Path:
    return run_dir / f'tier-{tier}' / 'state.json'


def _load_state(run_dir: Path, tier: str) -> dict:
    return json.loads(_state_path(run_dir, tier).read_text(encoding='utf-8'))


def _save_state(run_dir: Path, tier: str, state: dict) -> None:
    p = _state_path(run_dir, tier)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(state, indent=2) + '\n', encoding='utf-8')


def _ensure_initialized(args: argparse.Namespace) -> Path:
    run_dir: Path = args.run_dir
    run_dir.mkdir(parents=True, exist_ok=True)
    self_home = run_dir / 'self'
    marker = run_dir / '.initialized'
    if not marker.exists():
        al.ensure_self_home(self_home)
        peers = [Path(x.strip()) for x in args.inherit_self_homes.split(',') if x.strip()]
        imported = al.inherit_peer_accounts(self_home, peers) if peers else 0
        marker.write_text(json.dumps({'inherited_peer_revisions': imported}) + '\n', encoding='utf-8')
    return self_home


def _eval_tier(args: argparse.Namespace, tier: str, report_path: Path) -> dict:
    db_path = args.data_dir / f'{tier}.db'
    manifest = args.data_dir / f'{tier}.db.manifest.json'
    return al.default_evaluator(
        tier=tier,
        db_path=db_path,
        oracle_dir=args.oracle_dir,
        target_app=args.target_app,
        stress_harness=args.stress_harness,
        concurrency=args.concurrency,
        duration_s=args.duration_s,
        report_path=report_path,
        manifest_path=manifest if manifest.exists() else None,
        profile=args.profile,
        timeout_s=args.http_timeout_s,
    )


def _write_wake_brief(
    args: argparse.Namespace,
    self_home: Path,
    tier: str,
    wake_index: int,
    wake_reason: str,
    incumbent_sha: str,
    incumbent_obs: dict,
) -> Path:
    wakes_dir = args.run_dir / 'wakes'
    wakes_dir.mkdir(parents=True, exist_ok=True)
    db_info = al.inspect_sqlite_schema(args.data_dir / f'{tier}.db')
    mandate_text = args.mandate_file.read_text(encoding='utf-8') if args.mandate_file else ''
    peer_text = args.peer_context_file.read_text(encoding='utf-8') if args.peer_context_file else ''
    brief = al.build_wake_brief(
        self_home=self_home,
        tier=tier,
        wake_index=wake_index,
        wake_reason=wake_reason,
        target_app=args.target_app,
        db_info=db_info,
        incumbent_sha=incumbent_sha,
        incumbent_obs=incumbent_obs,
        mind='gemini-neon',
        profile=args.profile,
        mandate_text=mandate_text,
        peer_context_text=peer_text,
    )
    prompt_path = wakes_dir / f'{tier}-wake-{wake_index}-prompt.md'
    prompt_path.write_text(brief, encoding='utf-8')
    return prompt_path


def cmd_prepare_tier(args: argparse.Namespace) -> int:
    self_home = _ensure_initialized(args)
    tier = args.tier
    tier_dir = args.run_dir / f'tier-{tier}'
    tier_dir.mkdir(parents=True, exist_ok=True)

    incumbent_sha = al.git_head(args.target_app)
    incumbent_obs = al.normalize_observation(
        _eval_tier(args, tier, tier_dir / 'baseline.json'),
        tier=tier,
    )
    subject = f'veldt:{tier}'
    al.self_hear(self_home, 'veldt.baseline', {
        'tier': tier,
        'subject': subject,
        'incumbent_sha': incumbent_sha,
        'composite_p95_ms': incumbent_obs.get('composite_p95_ms'),
        'billing_batch_ms': incumbent_obs.get('billing_batch_ms'),
        'export_invoices_ms': incumbent_obs.get('export_invoices_ms'),
        'rps': incumbent_obs.get('rps'),
        'startup_ms': incumbent_obs.get('startup_ms'),
        'slo_met': incumbent_obs['slo_met'],
        'parity_ok': incumbent_obs['parity_ok'],
        'tests_ok': incumbent_obs['tests_ok'],
        'failing_slos': incumbent_obs.get('failing_slos') or [],
    })

    al.install_propose(self_home, {}, summary=f'{tier}: champion synthesis impasse')
    with al.EmbodySubprocess(self_home, restart_per_turn=True) as body:
        body.tick(al.obs_for_embody(incumbent_obs, phase='baseline'))
    last_ev = al.last_embody_event(self_home)

    already_passed = al._is_fully_passing(incumbent_obs)
    state = {
        'tier': tier,
        'status': 'passed' if already_passed else 'running',
        'wakes': 0,
        'promoted': 0,
        'rolled_back': 0,
        'no_change': 0,
        'baseline_p95_ms': incumbent_obs.get('composite_p95_ms'),
        'final_p95_ms': incumbent_obs.get('composite_p95_ms'),
        'incumbent_sha': incumbent_sha,
        'incumbent_obs': incumbent_obs,
        'last_wake_reason': ((last_ev or {}).get('payload') or {}).get('wake') or 'empty',
    }

    wake_brief_path = None
    if already_passed:
        al.self_hear(self_home, 'veldt.tier', {
            'tier': tier,
            'status': 'passed',
            'reason': 'incumbent already met Hyper SLOs, parity, and tests',
            'incumbent_sha': incumbent_sha,
            'composite_p95_ms': incumbent_obs.get('composite_p95_ms'),
        })
    else:
        bp = _write_wake_brief(
            args, self_home, tier, 1, state['last_wake_reason'], incumbent_sha, incumbent_obs
        )
        wake_brief_path = str(bp)
        al.self_hear(self_home, 'veldt.mind_wake', {
            'tier': tier,
            'subject': subject,
            'wake_index': 1,
            'wake_reason': state['last_wake_reason'],
            'mind': 'gemini-neon',
            'incumbent_sha': incumbent_sha,
            'prompt_path': wake_brief_path,
        })

    _save_state(args.run_dir, tier, state)
    print(json.dumps({
        'tier': tier,
        'already_passed': already_passed,
        'incumbent_sha': incumbent_sha,
        'baseline_p95_ms': incumbent_obs.get('composite_p95_ms'),
        'rps': incumbent_obs.get('rps'),
        'failing_slos': incumbent_obs.get('failing_slos') or [],
        'wake_brief_path': wake_brief_path,
    }, indent=2))
    return 0


def cmd_settle_wake(args: argparse.Namespace) -> int:
    self_home = args.run_dir / 'self'
    tier = args.tier
    wake_idx = args.wake
    tier_dir = args.run_dir / f'tier-{tier}'
    state = _load_state(args.run_dir, tier)
    incumbent_sha = state['incumbent_sha']
    incumbent_obs = state['incumbent_obs']
    subject = f'veldt:{tier}'
    state['wakes'] += 1

    claim = al.read_and_remove_claim(args.target_app)
    claim_summary = str(claim.get('summary') or claim.get('hypothesis') or '')[:160]

    if not al.git_has_changes(args.target_app):
        state['no_change'] += 1
        al.self_hear(self_home, 'veldt.revision', {
            'tier': tier,
            'wake_index': wake_idx,
            'mind': 'gemini-neon',
            'candidate_sha': None,
            'short_sha': '-',
            'incumbent_sha': incumbent_sha,
            'outcome': 'no_change',
            'before_p95_ms': incumbent_obs.get('composite_p95_ms'),
            'after_p95_ms': incumbent_obs.get('composite_p95_ms'),
            'claim': claim,
            'claim_summary': claim_summary,
            'reason': 'mind returned with no working-tree changes',
        })
        next_bp = None
        if wake_idx < args.max_wakes_per_tier:
            bp = _write_wake_brief(
                args, self_home, tier, wake_idx + 1, 'empty', incumbent_sha, incumbent_obs
            )
            next_bp = str(bp)
        else:
            state['status'] = 'exhausted'
            al.self_hear(self_home, 'veldt.tier', {
                'tier': tier, 'status': 'exhausted',
                'incumbent_sha': incumbent_sha,
                'composite_p95_ms': incumbent_obs.get('composite_p95_ms'),
                'wakes': state['wakes'],
            })
        _save_state(args.run_dir, tier, state)
        print(json.dumps({
            'outcome': 'no_change', 'slo_met': False, 'next_wake_brief_path': next_bp,
            'reason': 'no working-tree changes',
        }, indent=2))
        return 0

    commit_msg = f'embody({tier}/champion-wake-{wake_idx}): {claim_summary or "champion synthesis"}'
    candidate_sha, short_sha, diff_stat = al.git_commit_candidate(args.target_app, commit_msg)

    al.install_propose(
        self_home,
        al.make_revision_policy(short_sha, summary=claim_summary),
        summary=f'{tier}: bet rev_{short_sha}',
    )
    with al.EmbodySubprocess(self_home, restart_per_turn=True) as body:
        body.tick(al.obs_for_embody(incumbent_obs, phase='pre_eval'))

    before_p95 = incumbent_obs.get('composite_p95_ms')
    build_ok, tests_ok, bt_note = al.build_and_test(args.target_app)
    if build_ok and tests_ok:
        raw_cand = _eval_tier(args, tier, tier_dir / f'wake-{wake_idx}-{short_sha}.json')
        candidate_obs = al.normalize_observation(raw_cand, tier=tier)
        candidate_obs['build_ok'] = True
        candidate_obs['tests_ok'] = True
    else:
        candidate_obs = al.normalize_observation({
            'subject': subject,
            'tier': tier,
            'slo_met': False,
            'parity_ok': False,
            'tests_ok': tests_ok,
            'build_ok': build_ok,
            'error_count': 1,
            'composite_p95_ms': before_p95,
            'failing_slos': incumbent_obs.get('failing_slos') or [],
            'build_test_note': bt_note,
        }, tier=tier)

    after_p95 = candidate_obs.get('composite_p95_ms')
    promote, reason = al.should_promote(incumbent_obs, candidate_obs, min_gain=args.promote_min_gain)
    if not (build_ok and tests_ok):
        reason = bt_note[:240]

    al.install_propose(self_home, {}, summary=f'{tier}: settle rev_{short_sha} (impasse if failing)')
    with al.EmbodySubprocess(self_home, restart_per_turn=True) as body:
        body.tick(al.obs_for_embody(candidate_obs, phase='post_eval'))
    last_ev = al.last_embody_event(self_home)
    wake_reason = ((last_ev or {}).get('payload') or {}).get('wake') or 'miss'

    outcome = 'promoted' if promote else 'rolled_back'
    rev_payload = {
        'tier': tier,
        'wake_index': wake_idx,
        'mind': 'gemini-neon',
        'candidate_sha': candidate_sha,
        'short_sha': short_sha,
        'incumbent_sha': candidate_sha if promote else incumbent_sha,
        'outcome': outcome,
        'before_p95_ms': before_p95,
        'after_p95_ms': after_p95,
        'rps': candidate_obs.get('rps'),
        'billing_batch_ms': candidate_obs.get('billing_batch_ms'),
        'export_invoices_ms': candidate_obs.get('export_invoices_ms'),
        'startup_ms': candidate_obs.get('startup_ms'),
        'slo_met': candidate_obs['slo_met'],
        'parity_ok': candidate_obs['parity_ok'],
        'tests_ok': candidate_obs['tests_ok'],
        'build_ok': candidate_obs['build_ok'],
        'failing_slos': candidate_obs.get('failing_slos') or [],
        'claim': claim,
        'claim_summary': claim_summary,
        'diff_stat': diff_stat,
        'reason': reason,
    }

    if promote:
        state['incumbent_sha'] = candidate_sha
        state['incumbent_obs'] = candidate_obs
        state['promoted'] += 1
        state['final_p95_ms'] = after_p95
    else:
        failed_ref = al.git_rollback(args.target_app, incumbent_sha, candidate_sha, short_sha)
        al.build_and_test(args.target_app)
        rev_payload['failed_ref'] = failed_ref
        state['rolled_back'] += 1

    al.self_hear(self_home, 'veldt.revision', rev_payload)
    state['last_wake_reason'] = wake_reason

    done_passing = promote and al._is_fully_passing(candidate_obs)
    next_bp = None
    if done_passing:
        state['status'] = 'passed'
        al.self_hear(self_home, 'veldt.tier', {
            'tier': tier, 'status': 'passed',
            'incumbent_sha': state['incumbent_sha'],
            'composite_p95_ms': state['final_p95_ms'],
            'wakes': state['wakes'],
        })
    elif wake_idx < args.max_wakes_per_tier:
        bp = _write_wake_brief(
            args, self_home, tier, wake_idx + 1, wake_reason,
            state['incumbent_sha'], state['incumbent_obs'],
        )
        next_bp = str(bp)
        al.self_hear(self_home, 'veldt.mind_wake', {
            'tier': tier, 'subject': subject,
            'wake_index': wake_idx + 1,
            'wake_reason': wake_reason,
            'mind': 'gemini-neon',
            'incumbent_sha': state['incumbent_sha'],
            'prompt_path': next_bp,
        })
    else:
        state['status'] = 'exhausted'
        al.self_hear(self_home, 'veldt.tier', {
            'tier': tier, 'status': 'exhausted',
            'incumbent_sha': state['incumbent_sha'],
            'composite_p95_ms': state['final_p95_ms'],
            'wakes': state['wakes'],
        })

    _save_state(args.run_dir, tier, state)
    print(json.dumps({
        'tier': tier,
        'wake': wake_idx,
        'short_sha': short_sha,
        'outcome': outcome,
        'reason': reason,
        'before_p95_ms': before_p95,
        'after_p95_ms': after_p95,
        'rps': candidate_obs.get('rps'),
        'billing_batch_ms': candidate_obs.get('billing_batch_ms'),
        'export_invoices_ms': candidate_obs.get('export_invoices_ms'),
        'startup_ms': candidate_obs.get('startup_ms'),
        'endpoints_p95': {
            k: v.get('p95_ms') for k, v in (candidate_obs.get('endpoints') or {}).items()
        },
        'slo_met': done_passing,
        'parity_ok': candidate_obs['parity_ok'],
        'failing_slos': candidate_obs.get('failing_slos') or [],
        'incumbent_sha': state['incumbent_sha'],
        'next_wake_brief_path': next_bp,
    }, indent=2))
    return 0


def cmd_finalize(args: argparse.Namespace) -> int:
    self_home = args.run_dir / 'self'
    tiers = [t.strip() for t in args.tiers.split(',') if t.strip()]
    summaries = []
    for t in tiers:
        p = _state_path(args.run_dir, t)
        if p.exists():
            st = json.loads(p.read_text(encoding='utf-8'))
            st.pop('incumbent_obs', None)
            summaries.append(st)
    proof = al.cold_restart_proof(self_home, receipt_path=args.run_dir / 'cold_restart_proof.json')
    init_meta = {}
    marker = args.run_dir / '.initialized'
    if marker.exists():
        init_meta = json.loads(marker.read_text(encoding='utf-8'))
    report = {
        'run_dir': str(args.run_dir.resolve()),
        'self_home': str(self_home.resolve()),
        'mind': 'gemini-neon (cross-model from codex alpha/beta/gamma)',
        'profile': args.profile,
        'inherited_peer_revisions': init_meta.get('inherited_peer_revisions', 0),
        'tiers': summaries,
        'cold_restart_proof': proof,
    }
    (args.run_dir / 'summary.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(report, indent=2))
    return 0


def main() -> int:
    p = argparse.ArgumentParser()
    sub = p.add_subparsers(dest='cmd', required=True)

    def add_common(sp: argparse.ArgumentParser) -> None:
        sp.add_argument('--data-dir', type=Path, default=LAB_DIR / 'data')
        sp.add_argument('--target-app', type=Path, required=True)
        sp.add_argument('--oracle-dir', type=Path, default=LAB_DIR / 'data' / 'oracles')
        sp.add_argument('--stress-harness', type=Path, default=LAB_DIR / 'stress_harness.py')
        sp.add_argument('--run-dir', type=Path, required=True)
        sp.add_argument('--profile', choices=['standard', 'hyper'], default='hyper')
        sp.add_argument('--concurrency', type=int, default=24)
        sp.add_argument('--duration-s', type=int, default=10)
        sp.add_argument('--http-timeout-s', type=int, default=120)
        sp.add_argument('--max-wakes-per-tier', type=int, default=4)
        sp.add_argument('--promote-min-gain', type=float, default=0.05)
        sp.add_argument('--mandate-file', type=Path, default=None)
        sp.add_argument('--peer-context-file', type=Path, default=None)
        sp.add_argument('--inherit-self-homes', default='')

    sp_prep = sub.add_parser('prepare-tier')
    add_common(sp_prep)
    sp_prep.add_argument('--tier', required=True)

    sp_settle = sub.add_parser('settle-wake')
    add_common(sp_settle)
    sp_settle.add_argument('--tier', required=True)
    sp_settle.add_argument('--wake', type=int, required=True)

    sp_fin = sub.add_parser('finalize')
    add_common(sp_fin)
    sp_fin.add_argument('--tiers', default='10y,10gb')

    args = p.parse_args()
    if args.cmd == 'prepare-tier':
        return cmd_prepare_tier(args)
    if args.cmd == 'settle-wake':
        return cmd_settle_wake(args)
    if args.cmd == 'finalize':
        return cmd_finalize(args)
    return 2


if __name__ == '__main__':
    raise SystemExit(main())
