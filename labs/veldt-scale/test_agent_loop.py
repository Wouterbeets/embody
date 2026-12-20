#!/usr/bin/env python3
"""Offline unit/integration tests for experience_view.py and agent_loop.py.

Runs against the real unmodified /home/wouter/embody/embody.py and mini-self
with temporary SELF_HOME, SQLite DB, and git target-app repos (no Codex/Claude
CLI calls, no 2 GB DBs).
"""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest

LAB_DIR = Path(__file__).resolve().parent
if str(LAB_DIR) not in sys.path:
    sys.path.insert(0, str(LAB_DIR))

import agent_loop  # noqa: E402


def _init_temp_git_repo(path: Path) -> str:
    path.mkdir(parents=True, exist_ok=True)
    subprocess.run(['git', '-C', str(path), 'init', '-b', 'main'], check=True, capture_output=True)
    subprocess.run(['git', '-C', str(path), 'config', 'user.name', 'Test Bot'], check=True, capture_output=True)
    subprocess.run(['git', '-C', str(path), 'config', 'user.email', 'test@example.com'], check=True, capture_output=True)
    (path / 'app.go').write_text('package main\n// baseline\n', encoding='utf-8')
    (path / 'build').mkdir(exist_ok=True)
    (path / 'build' / 'veldt-server').write_bytes(b'fake-binary')
    subprocess.run(['git', '-C', str(path), 'add', 'app.go'], check=True, capture_output=True)
    subprocess.run(['git', '-C', str(path), 'commit', '-m', 'initial baseline'], check=True, capture_output=True)
    return agent_loop.git_head(path)


def _init_temp_sqlite_db(path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path))
    try:
        conn.execute('CREATE TABLE orders (id INTEGER PRIMARY KEY, status TEXT, created_at TEXT)')
        conn.executemany(
            'INSERT INTO orders (status, created_at) VALUES (?, ?)',
            [('open', f'2025-01-0{(i % 9) + 1}') for i in range(50)],
        )
        conn.commit()
    finally:
        conn.close()
    return path


def _load_events(self_home: Path) -> list[dict]:
    events = []
    with (self_home / 'events.jsonl').open('r', encoding='utf-8') as fh:
        for line in fh:
            line = line.strip()
            if line:
                events.append(json.loads(line))
    return events


class TestVeldtAgentLoop(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory(prefix='veldt-agent-loop-test-')
        self.root = Path(self.tmp.name)
        self.target_app = self.root / 'target-app'
        self.data_dir = self.root / 'data'
        self.oracle_dir = self.root / 'oracle'
        self.oracle_dir.mkdir(parents=True, exist_ok=True)
        self.run_dir = self.root / 'run'
        self.self_home = self.run_dir / 'self'
        self.initial_sha = _init_temp_git_repo(self.target_app)
        self.db_path = _init_temp_sqlite_db(self.data_dir / '1y.db')

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def _obs(
        self,
        *,
        tier: str = '1y',
        slo_met: bool = False,
        parity_ok: bool = True,
        tests_ok: bool = True,
        build_ok: bool = True,
        p95: float = 1200.0,
        error_count: int = 0,
        failing_slos: list[str] | None = None,
        passing_slos: list[str] | None = None,
    ) -> dict:
        return {
            'subject': f'veldt:{tier}',
            'tier': tier,
            'slo_met': slo_met,
            'parity_ok': parity_ok,
            'tests_ok': tests_ok,
            'build_ok': build_ok,
            'error_count': error_count,
            'composite_p95_ms': p95,
            'billing_batch_ms': p95 * 2,
            'export_invoices_ms': p95 * 1.5,
            'failing_slos': failing_slos if failing_slos is not None else ([] if slo_met else ['orders_list']),
            'passing_slos': passing_slos if passing_slos is not None else (['orders_list'] if slo_met else ['health']),
            'endpoints': {
                'GET /api/orders': {'p50_ms': p95 * 0.4, 'p95_ms': p95, 'p99_ms': p95 * 1.3, 'errors': error_count},
            },
        }

    def test_1_embody_sqlite_analyze_miss_and_experience_view(self) -> None:
        agent_loop.ensure_self_home(self.self_home)
        agent_loop.install_propose(self.self_home, agent_loop.make_analyze_policy(), summary='initial analyze')

        with agent_loop.EmbodySubprocess(self.self_home, restart_per_turn=True) as body:
            act1 = body.tick(agent_loop.obs_for_embody(self._obs(slo_met=False, p95=1500.0), 'baseline'))
            self.assertEqual(act1, {'kind': 'sqlite_analyze'})

            # Install impasse policy before settling so miss wakes cleanly.
            agent_loop.install_propose(self.self_home, {}, summary='impasse after analyze')
            act2 = body.tick(agent_loop.obs_for_embody(self._obs(slo_met=False, p95=1480.0), 'sqlite_analyze_result'))
            self.assertIsNone(act2)

        events = _load_events(self.self_home)
        last = events[-1]
        self.assertEqual(last['name'], 'embody.wake')
        self.assertEqual(last['payload']['wake'], 'miss')
        self.assertEqual(last['payload']['result']['id'], 'sqlite_analyze')
        self.assertFalse(last['payload']['result']['kept'])

        exp = agent_loop.self_view(self.self_home, 'experience')
        self.assertIn('embody.step: 1 | embody.wake: 1 (miss=1, empty=0)', exp)
        self.assertIn('sqlite_analyze', exp)
        self.assertIn('kept=1', exp)
        self.assertIn('missed=2', exp)
        self.assertIn('score=0.333', exp)

    def test_2_promotion_on_slo_parity_and_tests(self) -> None:
        # Mind edits app.go to meet SLOs cleanly.
        def mind_runner(mind: str, target_app: Path, brief: str, timeout_s: int):
            self.assertEqual(mind, 'codex')
            self.assertIn('Frozen Substrate: `/home/wouter/self/self.py`', brief)
            self.assertIn('Frozen Substrate: `/home/wouter/embody/embody.py`', brief)
            (target_app / 'app.go').write_text('package main\n// indexed orders\n', encoding='utf-8')
            (target_app / '.veldt-claim.json').write_text(json.dumps({
                'hypothesis': 'Add missing orders(status, created_at) index',
                'expected_improvement': 'p95 < 100ms',
                'refutation_condition': 'p95 stays >= 100ms',
                'summary': 'add orders composite index',
            }), encoding='utf-8')
            return 0, 'done', ''

        eval_calls = {'n': 0}

        def evaluator(tier: str, db_path: Path, report_path: Path | None = None):
            eval_calls['n'] += 1
            # 1: baseline, 2: sqlite_analyze (still slow), 3: candidate revision (passes!)
            if eval_calls['n'] <= 2:
                return self._obs(tier=tier, slo_met=False, parity_ok=True, tests_ok=True, p95=1200.0)
            return self._obs(tier=tier, slo_met=True, parity_ok=True, tests_ok=True, p95=45.0)

        def builder(target_app: Path):
            return True, True, 'ok'

        report = agent_loop.run_loop(
            tiers=['1y'],
            data_dir=self.data_dir,
            target_app=self.target_app,
            oracle_dir=self.oracle_dir,
            run_dir=self.run_dir,
            mind_mode='codex',
            max_wakes_per_tier=3,
            evaluator=evaluator,
            mind_runner=mind_runner,
            builder=builder,
        )

        self.assertEqual(report['tiers'][0]['status'], 'passed')
        self.assertEqual(report['tiers'][0]['promoted'], 1)
        self.assertEqual(report['tiers'][0]['rolled_back'], 0)
        promoted_sha = agent_loop.git_head(self.target_app)
        self.assertNotEqual(promoted_sha, self.initial_sha)
        self.assertIn('indexed orders', (self.target_app / 'app.go').read_text(encoding='utf-8'))
        self.assertFalse((self.target_app / '.veldt-claim.json').exists())

        # Next observation on passing state returns None (rest) from unmodified embody.py.
        with agent_loop.EmbodySubprocess(self.self_home, restart_per_turn=True) as body:
            rest = body.tick(agent_loop.obs_for_embody(self._obs(slo_met=True, p95=45.0), 'post_check'))
            self.assertIsNone(rest)

        # Verify bet kept in events.jsonl and experience view.
        revs = agent_loop.all_revision_events(self.self_home)
        self.assertEqual(len(revs), 1)
        self.assertEqual(revs[0]['outcome'], 'promoted')
        self.assertEqual(revs[0]['candidate_sha'], promoted_sha)

        events = _load_events(self.self_home)
        rev_results = [
            e['payload']['result'] for e in events
            if e['name'] in ('embody.step', 'embody.wake')
            and e['payload'].get('result')
            and e['payload']['result']['id'].startswith('rev_')
        ]
        self.assertEqual(len(rev_results), 1)
        self.assertTrue(rev_results[0]['kept'])

    def test_3_rollback_on_parity_failure_and_regression(self) -> None:
        wake_counter = {'n': 0}

        def mind_runner(mind: str, target_app: Path, brief: str, timeout_s: int):
            wake_counter['n'] += 1
            n = wake_counter['n']
            (target_app / 'app.go').write_text(f'package main\n// bad candidate {n}\n', encoding='utf-8')
            (target_app / f'extra_{n}.go').write_text('package main\n', encoding='utf-8')
            (target_app / '.veldt-claim.json').write_text(json.dumps({
                'summary': f'attempt {n}',
            }), encoding='utf-8')
            return 0, f'attempt {n}', ''

        eval_calls = {'n': 0}

        def evaluator(tier: str, db_path: Path, report_path: Path | None = None):
            eval_calls['n'] += 1
            if eval_calls['n'] <= 2:
                return self._obs(tier=tier, slo_met=False, parity_ok=True, p95=1000.0)
            if eval_calls['n'] == 3:
                # Candidate 1: fast but breaks parity!
                return self._obs(tier=tier, slo_met=True, parity_ok=False, p95=20.0)
            if eval_calls['n'] == 4:
                # Candidate 2: parity ok but regresses latency!
                return self._obs(tier=tier, slo_met=False, parity_ok=True, p95=1400.0)
            # Candidate 3: tests_ok handled by builder returning False
            return self._obs(tier=tier, slo_met=True, parity_ok=True, p95=30.0)

        build_calls = {'n': 0}

        def builder(target_app: Path):
            build_calls['n'] += 1
            # Wake 1 candidate build (1), rollback rebuild (2),
            # Wake 2 candidate build (3), rollback rebuild (4),
            # Wake 3 candidate build (5 -> fail tests!), rollback rebuild (6)
            if build_calls['n'] == 5:
                return False, False, 'go test failed: TestConcurrency'
            return True, True, 'ok'

        report = agent_loop.run_loop(
            tiers=['1y'],
            data_dir=self.data_dir,
            target_app=self.target_app,
            oracle_dir=self.oracle_dir,
            run_dir=self.run_dir,
            mind_mode='codex',
            max_wakes_per_tier=3,
            evaluator=evaluator,
            mind_runner=mind_runner,
            builder=builder,
        )

        self.assertEqual(report['tiers'][0]['status'], 'exhausted')
        self.assertEqual(report['tiers'][0]['promoted'], 0)
        self.assertEqual(report['tiers'][0]['rolled_back'], 3)
        # HEAD reset cleanly to initial baseline; untracked extra_*.go cleaned; binary preserved.
        self.assertEqual(agent_loop.git_head(self.target_app), self.initial_sha)
        self.assertTrue(agent_loop.git_is_clean(self.target_app))
        self.assertFalse((self.target_app / 'extra_1.go').exists())
        self.assertTrue((self.target_app / 'build' / 'veldt-server').exists())

        revs = agent_loop.all_revision_events(self.self_home)
        self.assertEqual(len(revs), 3)
        for rev in revs:
            self.assertEqual(rev['outcome'], 'rolled_back')
            ref = rev['failed_ref']
            self.assertTrue(ref.startswith('refs/failed/'))
            check = subprocess.run(
                ['git', '-C', str(self.target_app), 'rev-parse', '--verify', ref],
                capture_output=True, text=True, check=False,
            )
            self.assertEqual(check.returncode, 0, f'missing failed ref {ref}')
            self.assertEqual(check.stdout.strip(), rev['candidate_sha'])

        exp = agent_loop.self_view(self.self_home, 'experience')
        self.assertIn('rolled_back', exp)
        self.assertIn('parity check failed', exp)

    def test_4_partial_improvement_promotes_but_still_misses_and_wakes(self) -> None:
        prompts: list[str] = []

        def mind_runner(mind: str, target_app: Path, brief: str, timeout_s: int):
            prompts.append(brief)
            n = len(prompts)
            (target_app / 'app.go').write_text(f'package main\n// improvement {n}\n', encoding='utf-8')
            (target_app / '.veldt-claim.json').write_text(json.dumps({
                'summary': f'step {n} optimization',
            }), encoding='utf-8')
            return 0, f'step {n}', ''

        eval_calls = {'n': 0}

        def evaluator(tier: str, db_path: Path, report_path: Path | None = None):
            eval_calls['n'] += 1
            if eval_calls['n'] <= 2:
                return self._obs(tier=tier, slo_met=False, p95=2000.0, failing_slos=['orders_list', 'billing'])
            if eval_calls['n'] == 3:
                # 10x faster (2000 -> 200ms) so promoted, yet still above SLO!
                return self._obs(tier=tier, slo_met=False, p95=200.0, failing_slos=['billing'])
            return self._obs(tier=tier, slo_met=True, p95=50.0, failing_slos=[])

        report = agent_loop.run_loop(
            tiers=['1y'],
            data_dir=self.data_dir,
            target_app=self.target_app,
            oracle_dir=self.oracle_dir,
            run_dir=self.run_dir,
            mind_mode='codex',
            max_wakes_per_tier=3,
            evaluator=evaluator,
            mind_runner=mind_runner,
            builder=lambda _: (True, True, 'ok'),
        )

        self.assertEqual(len(prompts), 2)
        self.assertEqual(report['tiers'][0]['status'], 'passed')
        self.assertEqual(report['tiers'][0]['promoted'], 2)
        self.assertEqual(report['tiers'][0]['rolled_back'], 0)

        revs = agent_loop.all_revision_events(self.self_home)
        self.assertEqual([r['outcome'] for r in revs], ['promoted', 'promoted'])
        self.assertFalse(revs[0]['slo_met'])
        self.assertTrue(revs[1]['slo_met'])

        # Wake 2 prompt must inherit wake 1's promoted revision and embody history.
        self.assertIn(revs[0]['short_sha'], prompts[1])
        self.assertIn('step 1 optimization', prompts[1])
        self.assertIn('EXPLAIN QUERY PLAN', prompts[1])

        # Verify embody.py scored first revision as missed and second as kept.
        events = _load_events(self.self_home)
        rev_results = [
            e['payload']['result'] for e in events
            if e['name'] in ('embody.step', 'embody.wake')
            and e['payload'].get('result')
            and e['payload']['result']['id'].startswith('rev_')
        ]
        self.assertEqual(len(rev_results), 2)
        self.assertFalse(rev_results[0]['kept'])
        self.assertTrue(rev_results[1]['kept'])

    def test_5_cold_restart_proof_settled_and_mid_flight(self) -> None:
        agent_loop.ensure_self_home(self.self_home)
        agent_loop.install_propose(self.self_home, agent_loop.make_analyze_policy(), summary='analyze')

        # Mid-flight: place a pending bet, close subprocess, verify fresh Loop.replay() matches.
        with agent_loop.EmbodySubprocess(self.self_home, restart_per_turn=True) as body:
            act = body.tick(agent_loop.obs_for_embody(self._obs(slo_met=False, p95=900.0), 'baseline'))
            self.assertEqual(act, {'kind': 'sqlite_analyze'})

        mid_proof = agent_loop.cold_restart_proof(
            self.self_home,
            receipt_path=self.run_dir / 'cold_restart_mid.json',
        )
        self.assertTrue(mid_proof['ok'])
        self.assertIn('veldt:1y', mid_proof['pending'])
        self.assertEqual(mid_proof['pending']['veldt:1y']['id'], 'sqlite_analyze')
        self.assertEqual(mid_proof['pending']['veldt:1y']['within'], 1)

        # Resume in a brand-new subprocess and settle the bet.
        agent_loop.install_propose(self.self_home, {}, summary='settle')
        with agent_loop.EmbodySubprocess(self.self_home, restart_per_turn=True) as body:
            body.tick(agent_loop.obs_for_embody(self._obs(slo_met=True, p95=40.0), 'post_analyze'))

        end_proof = agent_loop.cold_restart_proof(
            self.self_home,
            receipt_path=self.run_dir / 'cold_restart_end.json',
        )
        self.assertTrue(end_proof['ok'])
        self.assertEqual(end_proof['pending'], {})
        self.assertEqual(end_proof['score']['sqlite_analyze'], [2, 1])

        # Also check swap mind mapping.
        self.assertEqual(agent_loop.resolve_mind('swap', '1y'), 'claude')
        self.assertEqual(agent_loop.resolve_mind('swap', '5y'), 'claude')
        self.assertEqual(agent_loop.resolve_mind('swap', '10y'), 'codex')


if __name__ == '__main__':
    unittest.main()
