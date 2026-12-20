#!/usr/bin/env python3
"""Embodied agent loop for veldt-scale using unmodified self.py + embody.py.

Architecture:
- Unmodified /home/wouter/embody/embody.py runs as a subprocess with SELF_HOME.
- mini-self (/home/wouter/.local/bin/self) is always placed first on PATH.
- Every candidate policy (`propose`) is installed into self as an executable view,
  versioned via view.made inside events.jsonl.
- Experience summary is installed as the `experience` brief view.
- Candidate source edits inside target-app/ are committed as revision bets,
  evaluated against Go tests + build + stress_harness.py, and either promoted
  or rolled back (preserving failed commits at refs/failed/<short_sha>).
"""
from __future__ import annotations

import argparse
import datetime
import fcntl
import importlib.util
import json
import os
from pathlib import Path
import shlex
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
from typing import Any, Callable

EMBODY_ROOT = Path('/home/wouter/embody')
DEFAULT_EMBODY_PY = EMBODY_ROOT / 'embody.py'
DEFAULT_SELF_PY = Path('/home/wouter/self/self.py')
DEFAULT_LAB_DIR = Path(__file__).resolve().parent
DEFAULT_EXPERIENCE_VIEW = DEFAULT_LAB_DIR / 'experience_view.py'
DEFAULT_TARGET_APP = DEFAULT_LAB_DIR / 'target-app'
DEFAULT_DATA_DIR = DEFAULT_LAB_DIR / 'data'
DEFAULT_ORACLE_DIR = DEFAULT_LAB_DIR / 'oracle'
DEFAULT_STRESS_HARNESS = DEFAULT_LAB_DIR / 'stress_harness.py'
MINI_SELF_BIN_DIR = Path('/home/wouter/.local/bin')

GO_TEST_CMD = [
    'go', 'test',
    '-skip', 'TestEveryPDFEntryUsesSavedTemplateAndRestoresHistory',
    './...',
]
GO_BUILD_CMD = ['go', 'build', '-o', 'build/veldt-server', './cmd/veldt-server']

# Untracked binary produced by GO_BUILD_CMD inside target-app/.
IGNORED_DIRTY_PATHS = ('build/veldt-server',)
CLAIM_FILENAME = '.veldt-claim.json'
PASS_EXPECT = {'slo_met': True, 'parity_ok': True, 'tests_ok': True}


def self_env(self_home: Path, caller: str = 'agent-loop') -> dict[str, str]:
    """Build subprocess environment ensuring mini-self precedes Go self on PATH."""
    env = dict(os.environ)
    env['SELF_HOME'] = str(Path(self_home).resolve())
    env['SELF_CALLER'] = caller
    cur_path = env.get('PATH', '')
    parts = [str(MINI_SELF_BIN_DIR)]
    if cur_path:
        parts.append(cur_path)
    env['PATH'] = ':'.join(parts)
    return env


def self_cmd(
    self_home: Path,
    *args: str,
    stdin_text: str = '',
    caller: str = 'agent-loop',
    check: bool = True,
) -> subprocess.CompletedProcess[str]:
    proc = subprocess.run(
        ['self', *args],
        input=stdin_text,
        text=True,
        capture_output=True,
        env=self_env(self_home, caller=caller),
        check=False,
    )
    if check and proc.returncode != 0:
        raise RuntimeError(
            f"self {' '.join(args)} failed (rc={proc.returncode}): "
            f"{proc.stderr.strip() or proc.stdout.strip()}"
        )
    return proc


def self_hear(
    self_home: Path,
    event_name: str,
    payload: dict[str, Any],
    caller: str = 'agent-loop',
) -> None:
    line = json.dumps({'name': event_name, 'payload': payload}, ensure_ascii=False) + '\n'
    self_cmd(self_home, 'hear', stdin_text=line, caller=caller)


def self_view(self_home: Path, name: str, *args: str, caller: str = 'agent-loop') -> str:
    return self_cmd(self_home, 'view', name, *args, caller=caller).stdout


def ensure_self_home(self_home: Path, experience_view_path: Path = DEFAULT_EXPERIENCE_VIEW) -> None:
    self_home.mkdir(parents=True, exist_ok=True)
    events_path = self_home / 'events.jsonl'
    if not events_path.exists():
        events_path.touch()
    install_experience_view(self_home, experience_view_path)


def install_experience_view(
    self_home: Path,
    experience_view_path: Path = DEFAULT_EXPERIENCE_VIEW,
) -> None:
    source = Path(experience_view_path).read_text(encoding='utf-8')
    self_cmd(
        self_home,
        'make', 'view', 'experience', 'Veldt scale embodied experience', '--brief',
        stdin_text=source,
        caller='agent-loop',
    )


def render_propose_script(policy_dict: dict[str, Any]) -> str:
    """Return a tiny deterministic #!/usr/bin/env python3 propose view script."""
    encoded = json.dumps(policy_dict, sort_keys=True)
    return (
        '#!/usr/bin/env python3\n'
        'import json, sys\n'
        f'POLICY = json.loads({encoded!r})\n'
        'state = json.loads(sys.argv[1]) if len(sys.argv) > 1 else {}\n'
        'if (\n'
        '    state.get("slo_met") is True\n'
        '    and state.get("parity_ok") is True\n'
        '    and state.get("tests_ok") is True\n'
        '):\n'
        '    print("null")\n'
        'else:\n'
        '    print(json.dumps(POLICY))\n'
    )


def install_propose(
    self_home: Path,
    policy_dict: dict[str, Any],
    summary: str = 'veldt-scale propose policy',
    caller: str = 'agent-loop',
) -> None:
    script = render_propose_script(policy_dict)
    self_cmd(
        self_home,
        'make', 'view', 'propose', summary,
        stdin_text=script,
        caller=caller,
    )


def make_analyze_policy() -> dict[str, Any]:
    return {
        'sqlite_analyze': {
            'act': {'kind': 'sqlite_analyze'},
            'expect': dict(PASS_EXPECT),
            'within': 1,
            'want': 1.0,
        }
    }


def make_revision_policy(short_sha: str, summary: str = '') -> dict[str, Any]:
    bet_id = f'rev_{short_sha[:10]}'
    return {
        bet_id: {
            'act': {'kind': 'evaluate_revision', 'rev': short_sha, 'summary': summary[:120]},
            'expect': dict(PASS_EXPECT),
            'within': 1,
            'want': 1.0,
        }
    }


class EmbodySubprocess:
    """Driver around unmodified /home/wouter/embody/embody.py."""

    def __init__(
        self,
        self_home: Path,
        embody_path: Path = DEFAULT_EMBODY_PY,
        restart_per_turn: bool = True,
    ):
        self.self_home = Path(self_home).resolve()
        self.embody_path = Path(embody_path).resolve()
        self.restart_per_turn = restart_per_turn
        self.proc: subprocess.Popen[str] | None = None
        self.stderr_log = self.self_home / 'embody_stderr.log'
        self._stderr_fh = None

    def _start(self) -> None:
        if self.proc is not None and self.proc.poll() is None:
            return
        self.self_home.mkdir(parents=True, exist_ok=True)
        events_path = self.self_home / 'events.jsonl'
        if not events_path.exists():
            events_path.touch()
        self._stderr_fh = self.stderr_log.open('a', encoding='utf-8')
        self.proc = subprocess.Popen(
            [sys.executable, '-B', str(self.embody_path)],
            env=self_env(self.self_home),
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=self._stderr_fh,
            text=True,
        )

    def tick(self, observation: dict[str, Any]) -> Any:
        self._start()
        assert self.proc is not None and self.proc.stdin is not None and self.proc.stdout is not None
        try:
            self.proc.stdin.write(json.dumps(observation, ensure_ascii=False) + '\n')
            self.proc.stdin.flush()
            line = self.proc.stdout.readline()
            if not line:
                stderr_tail = self.stderr_log.read_text(encoding='utf-8', errors='replace')[-2000:]
                raise ChildProcessError(f'embody.py exited without output:\n{stderr_tail}')
            return json.loads(line)
        finally:
            if self.restart_per_turn:
                self.close()

    def close(self) -> None:
        if self.proc is not None:
            try:
                if self.proc.stdin and not self.proc.stdin.closed:
                    self.proc.stdin.close()
                self.proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                self.proc.kill()
                self.proc.wait(timeout=5)
            finally:
                if self.proc.stdout and not self.proc.stdout.closed:
                    self.proc.stdout.close()
                self.proc = None
        if self._stderr_fh is not None:
            try:
                self._stderr_fh.close()
            finally:
                self._stderr_fh = None

    def restart(self) -> None:
        self.close()
        self._start()

    def __enter__(self) -> 'EmbodySubprocess':
        return self

    def __exit__(self, *_: Any) -> None:
        self.close()


def last_embody_event(self_home: Path) -> dict[str, Any] | None:
    events_path = Path(self_home) / 'events.jsonl'
    if not events_path.exists():
        return None
    last = None
    with events_path.open('r', encoding='utf-8') as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            try:
                ev = json.loads(line)
            except ValueError:
                continue
            if ev.get('name') in ('embody.step', 'embody.wake'):
                last = ev
    return last


def tail_relevant_events(self_home: Path, limit: int = 15) -> list[dict[str, Any]]:
    events_path = Path(self_home) / 'events.jsonl'
    if not events_path.exists():
        return []
    wanted = {
        'embody.step', 'embody.wake', 'veldt.revision', 'veldt.tier',
        'veldt.baseline', 'veldt.mind_wake', 'view.made', 'script.installed',
    }
    found: list[dict[str, Any]] = []
    with events_path.open('r', encoding='utf-8') as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            try:
                ev = json.loads(line)
            except ValueError:
                continue
            if ev.get('name') in wanted:
                # Omit huge inline script source in wake brief excerpts.
                if ev.get('name') in ('view.made', 'script.installed'):
                    p = dict(ev.get('payload') or {})
                    if 'source' in p:
                        p['source'] = f'<{len(p["source"])} bytes>'
                    if 'script' in p:
                        p['script'] = f'<{len(p["script"])} bytes>'
                    ev = dict(ev, payload=p)
                found.append(ev)
    return found[-limit:]


def all_revision_events(self_home: Path) -> list[dict[str, Any]]:
    events_path = Path(self_home) / 'events.jsonl'
    if not events_path.exists():
        return []
    revs: list[dict[str, Any]] = []
    with events_path.open('r', encoding='utf-8') as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            try:
                ev = json.loads(line)
            except ValueError:
                continue
            if ev.get('name') == 'veldt.revision':
                revs.append(ev.get('payload') or {})
    return revs


# --- Git helpers scoped strictly to target_app ---

def _git(target_app: Path, *args: str, check: bool = True) -> subprocess.CompletedProcess[str]:
    proc = subprocess.run(
        ['git', '-C', str(target_app), *args],
        text=True,
        capture_output=True,
        check=False,
    )
    if check and proc.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} failed: {proc.stderr.strip() or proc.stdout.strip()}")
    return proc


def _pathspec_excludes(*extra: str) -> list[str]:
    items = [*IGNORED_DIRTY_PATHS, *extra]
    return ['--', '.', *[f':!{p}' for p in items]]


def git_head(target_app: Path) -> str:
    return _git(target_app, 'rev-parse', 'HEAD').stdout.strip()


def git_status_lines(target_app: Path, ignore_claim: bool = False) -> list[str]:
    excludes = _pathspec_excludes(CLAIM_FILENAME) if ignore_claim else _pathspec_excludes()
    out = _git(target_app, 'status', '--porcelain', '--untracked-files=all', *excludes).stdout
    return [line for line in out.splitlines() if line.strip()]


def git_is_clean(target_app: Path) -> bool:
    return len(git_status_lines(target_app, ignore_claim=False)) == 0


def git_has_changes(target_app: Path) -> bool:
    return len(git_status_lines(target_app, ignore_claim=True)) > 0


def git_commit_candidate(target_app: Path, message: str) -> tuple[str, str, str]:
    """Commit candidate changes excluding build/veldt-server and .veldt-claim.json."""
    _git(target_app, 'add', '-A', *_pathspec_excludes(CLAIM_FILENAME))
    _git(target_app, 'commit', '--no-verify', '-m', message)
    sha = git_head(target_app)
    short_sha = sha[:10]
    diff_stat = _git(target_app, 'show', '--stat', '--format=', sha).stdout.strip()
    return sha, short_sha, diff_stat


def git_rollback(
    target_app: Path,
    incumbent_sha: str,
    candidate_sha: str,
    short_sha: str,
) -> str:
    ref_name = f'refs/failed/{short_sha}'
    _git(target_app, 'update-ref', ref_name, candidate_sha)
    _git(target_app, 'reset', '--hard', incumbent_sha)
    _git(target_app, 'clean', '-fd', '-e', 'build/veldt-server')
    return ref_name


# --- Build, test, SQLite helpers ---

def build_and_test(target_app: Path, timeout_s: int = 300) -> tuple[bool, bool, str]:
    notes: list[str] = []
    test_proc = subprocess.run(
        GO_TEST_CMD,
        cwd=str(target_app),
        text=True,
        capture_output=True,
        timeout=timeout_s,
        check=False,
    )
    tests_ok = test_proc.returncode == 0
    if not tests_ok:
        tail = (test_proc.stderr + '\n' + test_proc.stdout).strip()[-1500:]
        notes.append(f'go test failed (rc={test_proc.returncode}): {tail}')
    else:
        notes.append('go test passed')

    build_proc = subprocess.run(
        GO_BUILD_CMD,
        cwd=str(target_app),
        text=True,
        capture_output=True,
        timeout=timeout_s,
        check=False,
    )
    build_ok = build_proc.returncode == 0
    if not build_ok:
        tail = (build_proc.stderr + '\n' + build_proc.stdout).strip()[-1500:]
        notes.append(f'go build failed (rc={build_proc.returncode}): {tail}')
    else:
        notes.append('go build passed')

    return build_ok, tests_ok, '; '.join(notes)


def analyze_db_copy(db_path: Path, dest_path: Path) -> Path:
    """Create a scratch copy of db_path and run ANALYZE + PRAGMA optimize on it."""
    dest_path.parent.mkdir(parents=True, exist_ok=True)
    if dest_path.exists():
        dest_path.unlink()
    cp = subprocess.run(
        ['cp', '--reflink=auto', str(db_path), str(dest_path)],
        capture_output=True,
        text=True,
        check=False,
    )
    if cp.returncode != 0:
        shutil.copy2(db_path, dest_path)
    conn = sqlite3.connect(str(dest_path))
    try:
        conn.execute('ANALYZE;')
        conn.execute('PRAGMA optimize;')
        conn.commit()
    finally:
        conn.close()
    return dest_path


def inspect_sqlite_schema(db_path: Path) -> dict[str, Any]:
    """Read-only inspection of DB size, indexes, and representative EXPLAIN QUERY PLANs."""
    info: dict[str, Any] = {
        'db_path': str(db_path),
        'size_bytes': 0,
        'size_mb': 0.0,
        'tables': [],
        'indexes': [],
        'explain_query_plans': [],
    }
    if not db_path.exists():
        return info
    size_bytes = db_path.stat().st_size
    info['size_bytes'] = size_bytes
    info['size_mb'] = round(size_bytes / (1024 * 1024), 2)

    try:
        conn = sqlite3.connect(f'file:{db_path}?mode=ro', uri=True)
    except sqlite3.Error as err:
        info['error'] = str(err)
        return info

    try:
        cur = conn.cursor()
        tables = [
            row[0] for row in cur.execute(
                "SELECT name FROM sqlite_master WHERE type='table' "
                "AND name NOT LIKE 'sqlite_%' ORDER BY name"
            ).fetchall()
        ]
        info['tables'] = tables
        indexes = cur.execute(
            "SELECT tbl_name, name, sql FROM sqlite_master "
            "WHERE type='index' AND sql IS NOT NULL ORDER BY tbl_name, name"
        ).fetchall()
        info['indexes'] = [f'{t}.{n}: {s}' for t, n, s in indexes]

        # Build read-only sample EQP probes only for tables present in this DB.
        probes: list[tuple[str, str]] = []
        for t in tables:
            cols = [r[1] for r in cur.execute(f'PRAGMA table_info("{t}")').fetchall()]
            col_set = set(cols)
            if 'status' in col_set and 'created_at' in col_set:
                probes.append((
                    f'{t} by status+created_at',
                    f'SELECT * FROM "{t}" WHERE status = ? ORDER BY created_at DESC LIMIT 50',
                ))
            elif 'date' in col_set:
                probes.append((
                    f'{t} ordered by date',
                    f'SELECT * FROM "{t}" ORDER BY date DESC LIMIT 50',
                ))
            elif 'datum' in col_set:
                probes.append((
                    f'{t} ordered by datum',
                    f'SELECT * FROM "{t}" ORDER BY datum DESC LIMIT 50',
                ))
            elif 'updated_at' in col_set:
                probes.append((
                    f'{t} ordered by updated_at',
                    f'SELECT * FROM "{t}" ORDER BY updated_at DESC LIMIT 50',
                ))
            elif 'created_at' in col_set:
                probes.append((
                    f'{t} ordered by created_at',
                    f'SELECT * FROM "{t}" ORDER BY created_at DESC LIMIT 50',
                ))
            elif 'customer_id' in col_set:
                probes.append((
                    f'{t} by customer_id',
                    f'SELECT * FROM "{t}" WHERE customer_id = ? LIMIT 50',
                ))
            elif 'klant_id' in col_set:
                probes.append((
                    f'{t} by klant_id',
                    f'SELECT * FROM "{t}" WHERE klant_id = ? LIMIT 50',
                ))
            if len(probes) >= 12:
                break

        for label, sql in probes:
            try:
                rows = cur.execute(f'EXPLAIN QUERY PLAN {sql}').fetchall()
                plan = '; '.join(str(r[-1]) for r in rows)
                info['explain_query_plans'].append({'probe': label, 'sql': sql, 'plan': plan})
            except sqlite3.Error as err:
                info['explain_query_plans'].append({'probe': label, 'sql': sql, 'plan': f'(err: {err})'})
    except sqlite3.Error as err:
        info['error'] = str(err)
    finally:
        conn.close()
    return info


# --- Evaluation & SLO logic ---

def _extract_last_json_object(text: str) -> dict[str, Any]:
    text = text.strip()
    if not text:
        raise ValueError('empty evaluator output')
    try:
        obj = json.loads(text)
        if isinstance(obj, dict):
            return obj
    except ValueError:
        pass
    for line in reversed(text.splitlines()):
        line = line.strip()
        if line.startswith('{') and line.endswith('}'):
            try:
                obj = json.loads(line)
                if isinstance(obj, dict):
                    return obj
            except ValueError:
                continue
    raise ValueError(f'no JSON object found in evaluator output: {text[-500:]}')


def _resolve_oracle_file(oracle_dir: Path, tier: str) -> Path:
    candidates = [
        oracle_dir / f'{tier}.oracle.json',
        oracle_dir / f'{tier}.json',
        oracle_dir / f'oracle-{tier}.json',
    ]
    for path in candidates:
        if path.exists():
            return path
    return candidates[0]


def default_evaluator(
    *,
    tier: str,
    db_path: Path,
    oracle_dir: Path,
    target_app: Path,
    stress_harness: Path,
    concurrency: int,
    duration_s: int,
    report_path: Path | None = None,
    manifest_path: Path | None = None,
    profile: str = 'standard',
    bench_lock: Path | None = None,
    timeout_s: int = 60,
) -> dict[str, Any]:
    """Run stress_harness.py --eval and return the parsed observation dict."""
    binary_path = target_app / 'build' / 'veldt-server'
    oracle_path = _resolve_oracle_file(oracle_dir, tier)
    cmd = [
        sys.executable, '-B', str(stress_harness),
        '--eval',
        '--tier', tier,
        '--profile', profile,
        '--db', str(db_path),
        '--binary', str(binary_path),
        '--oracle', str(oracle_path),
        '--concurrency', str(concurrency),
        '--duration-s', str(duration_s),
        '--timeout-s', str(timeout_s),
    ]
    if manifest_path is not None and manifest_path.exists():
        cmd.extend(['--manifest', str(manifest_path)])
    if report_path is not None:
        report_path.parent.mkdir(parents=True, exist_ok=True)
        cmd.extend(['--out', str(report_path)])

    def _run() -> subprocess.CompletedProcess[str]:
        return subprocess.run(cmd, text=True, capture_output=True, check=False)

    if bench_lock is not None:
        bench_lock.parent.mkdir(parents=True, exist_ok=True)
        with bench_lock.open('a+', encoding='utf-8') as lock_fh:
            fcntl.flock(lock_fh.fileno(), fcntl.LOCK_EX)
            try:
                proc = _run()
            finally:
                fcntl.flock(lock_fh.fileno(), fcntl.LOCK_UN)
    else:
        proc = _run()
    if proc.returncode != 0 and not (report_path and report_path.exists()):
        raise RuntimeError(
            f'stress_harness failed (rc={proc.returncode}): '
            f'{proc.stderr.strip() or proc.stdout.strip()}'
        )
    if report_path is not None and report_path.exists():
        raw = json.loads(report_path.read_text(encoding='utf-8'))
    else:
        raw = _extract_last_json_object(proc.stdout)
    return normalize_observation(raw, tier=tier)


_STRESS_HARNESS_SLO_KEYS = (
    'read_p95_slo',
    'write_p95_slo',
    'billing_slo',
    'export_slo',
    'zero_errors',
)


def normalize_observation(obs: dict[str, Any], tier: str) -> dict[str, Any]:
    """Normalize evaluator output so embody.py sees exact bool/int/str types."""
    out = dict(obs)
    out['tier'] = str(obs.get('tier', tier))
    out['subject'] = str(obs.get('subject') or f'veldt:{tier}')
    out['slo_met'] = bool(obs.get('slo_met', False))
    out['parity_ok'] = bool(obs.get('parity_ok', False))
    out['tests_ok'] = bool(obs.get('tests_ok', True))
    out['build_ok'] = bool(obs.get('build_ok', True))
    out['error_count'] = int(obs.get('error_count', 0))
    if 'failing_slos' not in out:
        failing = [k for k in _STRESS_HARNESS_SLO_KEYS if k in out and not out[k]]
        passing = [k for k in _STRESS_HARNESS_SLO_KEYS if k in out and out[k]]
        if failing or passing:
            out['failing_slos'] = failing
            out.setdefault('passing_slos', passing)
    return out


def obs_for_embody(obs: dict[str, Any], phase: str) -> dict[str, Any]:
    """Compact observation payload written into events.jsonl via embody.py."""
    state: dict[str, Any] = {
        'subject': str(obs['subject']),
        'tier': str(obs['tier']),
        'phase': str(phase),
        'slo_met': bool(obs.get('slo_met', False)),
        'parity_ok': bool(obs.get('parity_ok', False)),
        'tests_ok': bool(obs.get('tests_ok', False)),
        'build_ok': bool(obs.get('build_ok', True)),
        'error_count': int(obs.get('error_count', 0)),
    }
    for key in ('composite_p95_ms', 'billing_batch_ms', 'export_invoices_ms', 'failing_slos'):
        if key in obs and obs[key] is not None:
            state[key] = obs[key]
    return state


def _slo_sets(obs: dict[str, Any]) -> tuple[set[str], set[str]]:
    failing: set[str] = set()
    passing: set[str] = set()
    slos = obs.get('slos')
    if isinstance(slos, dict):
        for name, ok in slos.items():
            (passing if ok else failing).add(str(name))
    for item in obs.get('failing_slos') or []:
        failing.add(str(item))
    for item in obs.get('passing_slos') or []:
        passing.add(str(item))
    return failing, passing


def should_promote(
    incumbent_obs: dict[str, Any],
    candidate_obs: dict[str, Any],
    min_gain: float = 0.10,
) -> tuple[bool, str]:
    """Revision-as-a-Bet promotion policy."""
    if not candidate_obs.get('build_ok', False):
        return False, 'build failed'
    if not candidate_obs.get('tests_ok', False):
        return False, 'tests failed'
    if not candidate_obs.get('parity_ok', False):
        return False, 'parity check failed'
    if candidate_obs.get('slo_met', False):
        return True, 'all SLOs, parity, and tests passed'

    errors = int(candidate_obs.get('error_count', 0))
    if errors != 0:
        return False, f'non-zero error_count={errors}'

    inc_p95 = incumbent_obs.get('composite_p95_ms')
    cand_p95 = candidate_obs.get('composite_p95_ms')
    if not isinstance(inc_p95, (int, float)) or not isinstance(cand_p95, (int, float)) or inc_p95 <= 0:
        return False, 'missing composite_p95_ms for partial-improvement check'

    threshold = 1.0 - max(0.0, min(0.95, float(min_gain)))
    pct = int(round(min_gain * 100))
    if cand_p95 >= inc_p95 * threshold:
        return False, f'no >={pct}% speedup ({inc_p95:.1f}ms -> {cand_p95:.1f}ms)'

    inc_failing, inc_passing = _slo_sets(incumbent_obs)
    cand_failing, _ = _slo_sets(candidate_obs)
    regressed = sorted(inc_passing & cand_failing)
    if regressed and len(cand_failing) >= len(inc_failing):
        return False, f'regressed passing SLO(s) without net fewer failures: {regressed}'

    return True, f'partial improvement ({inc_p95:.1f}ms -> {cand_p95:.1f}ms, >={pct}% faster)'


# --- Mind selection & execution ---

def resolve_mind(mind_mode: str, tier: str) -> str:
    if mind_mode == 'swap':
        return 'claude' if tier in ('1y', '5y') else 'codex'
    if mind_mode in ('codex', 'claude'):
        return mind_mode
    raise ValueError(f'unknown mind mode: {mind_mode!r}')


def run_mind_cli(
    mind: str,
    target_app: Path,
    brief: str,
    timeout_s: int = 420,
) -> tuple[int, str, str]:
    if mind == 'codex':
        cmd = [
            'codex', 'exec',
            '--ephemeral',
            '--dangerously-bypass-approvals-and-sandbox',
            '-C', str(target_app),
            '-',
        ]
        cwd = str(target_app)
    elif mind == 'claude':
        cmd = [
            'claude', '-p',
            '--dangerously-skip-permissions',
            '--max-turns', '30',
        ]
        cwd = str(target_app)
    else:
        raise ValueError(f'unsupported mind: {mind!r}')

    try:
        proc = subprocess.run(
            cmd,
            input=brief,
            cwd=cwd,
            text=True,
            capture_output=True,
            timeout=timeout_s,
            check=False,
        )
        return proc.returncode, proc.stdout, proc.stderr
    except subprocess.TimeoutExpired as err:
        out = err.stdout.decode('utf-8', errors='replace') if isinstance(err.stdout, bytes) else (err.stdout or '')
        stderr = err.stderr.decode('utf-8', errors='replace') if isinstance(err.stderr, bytes) else (err.stderr or '')
        return 124, out, f'TIMEOUT after {timeout_s}s\n{stderr}'


def _format_endpoint_table(obs: dict[str, Any]) -> str:
    endpoints = obs.get('endpoints') or obs.get('endpoint_metrics') or {}
    if not endpoints:
        return '(no per-endpoint latency data reported)'
    lines = ['| Endpoint | p50 (ms) | p95 (ms) | p99 (ms) | Errors |', '|---|---:|---:|---:|---:|']
    items = endpoints.items() if isinstance(endpoints, dict) else [(e.get('name', '?'), e) for e in endpoints]
    for name, m in items:
        if not isinstance(m, dict):
            continue
        p50 = m.get('p50_ms', m.get('p50', '-'))
        p95 = m.get('p95_ms', m.get('p95', '-'))
        p99 = m.get('p99_ms', m.get('p99', '-'))
        errs = m.get('errors', m.get('error_count', 0))
        lines.append(f'| `{name}` | {p50} | {p95} | {p99} | {errs} |')
    return '\n'.join(lines)


def build_wake_brief(
    *,
    self_home: Path,
    tier: str,
    wake_index: int,
    wake_reason: str,
    target_app: Path,
    db_info: dict[str, Any],
    incumbent_sha: str,
    incumbent_obs: dict[str, Any],
    self_py_path: Path = DEFAULT_SELF_PY,
    embody_py_path: Path = DEFAULT_EMBODY_PY,
    mind: str = 'codex',
    profile: str = 'standard',
    mandate_text: str = '',
    peer_context_text: str = '',
) -> str:
    """Build the Source-in-Prompt wake brief for a fresh or swapped mind."""
    self_src = self_py_path.read_text(encoding='utf-8') if self_py_path.exists() else '(self.py unavailable)'
    embody_src = embody_py_path.read_text(encoding='utf-8') if embody_py_path.exists() else '(embody.py unavailable)'
    try:
        experience = self_view(self_home, 'experience').strip()
    except Exception as err:
        experience = f'(unavailable: {err})'

    recent_events = tail_relevant_events(self_home, limit=15)
    rev_history = all_revision_events(self_home)

    lines: list[str] = [
        f'# Veldt Scale Wake Brief — tier `{tier}` · wake `{wake_index}` (`{wake_reason}`) · mind `{mind}`',
        '',
        'You are the visiting mind waking inside an unmodified `self.py` + `embody.py` embodied loop.',
        'Diagnose the performance bottlenecks from the real observed metrics and SQLite query plans below,',
        'and edit source code ONLY inside the target Go repository to meet all SLOs with 100% business parity.',
        '',
        '## 1. Frozen Substrate: `/home/wouter/self/self.py`',
        '```python',
        self_src.rstrip('\n'),
        '```',
        '',
        '## 2. Frozen Substrate: `/home/wouter/embody/embody.py`',
        '```python',
        embody_src.rstrip('\n'),
        '```',
        '',
        '## 3. Inherited Experience (`self view experience`)',
        '```text',
        experience,
        '```',
        '',
        '### Full `veldt.revision` History (Promoted & Rolled Back)',
    ]
    if rev_history:
        for r in rev_history:
            lines.append(f'- `{json.dumps(r, ensure_ascii=False, sort_keys=True)}`')
    else:
        lines.append('- (none yet)')

    lines.extend([
        '',
        '### Last 15 Relevant Events',
        '```jsonl',
        *[json.dumps(e, ensure_ascii=False) for e in recent_events],
        '```',
        '',
        '## 4. Current Tier, DB & Observed Metrics',
        f'- Target app: `{target_app}`',
        f'- Tier: `{tier}`',
        f'- DB path: `{db_info.get("db_path", "-")}`',
        f'- DB size: `{db_info.get("size_mb", 0)} MB` (`{db_info.get("size_bytes", 0)}` bytes)',
        f'- Incumbent SHA: `{incumbent_sha}`',
        f'- SLO Profile: `{profile}` | Limits: `{json.dumps(incumbent_obs.get("limits") or {})}`',
        f'- Throughput: `{incumbent_obs.get("rps", "-")}` req/s | `startup_ms`: `{incumbent_obs.get("startup_ms", "-")}`',
        f'- Incumbent `composite_p95_ms`: `{incumbent_obs.get("composite_p95_ms", "-")}`',
        f'- `billing_batch_ms`: `{incumbent_obs.get("billing_batch_ms", "-")}`',
        f'- `export_invoices_ms`: `{incumbent_obs.get("export_invoices_ms", "-")}`',
        f'- `slo_met`: `{incumbent_obs.get("slo_met")}` | `parity_ok`: `{incumbent_obs.get("parity_ok")}` | `tests_ok`: `{incumbent_obs.get("tests_ok")}` | `error_count`: `{incumbent_obs.get("error_count", 0)}`',
        f'- Failing SLOs: `{json.dumps(incumbent_obs.get("failing_slos") or [])}`',
        '',
        '### Per-Endpoint Latency Table',
        _format_endpoint_table(incumbent_obs),
        '',
        '### Current SQLite Indexes',
    ])
    indexes = db_info.get('indexes') or []
    if indexes:
        for idx in indexes:
            lines.append(f'- `{idx}`')
    else:
        lines.append('- (no explicit indexes found)')

    lines.extend(['', '### `EXPLAIN QUERY PLAN` Output'])
    eqps = db_info.get('explain_query_plans') or []
    if eqps:
        for item in eqps:
            lines.append(f'- **{item["probe"]}**: `{item["plan"]}`')
            lines.append(f'  - SQL: `{item["sql"]}`')
    else:
        lines.append('- (none)')

    if mandate_text.strip():
        lines.extend([
            '',
            '## 5a. Lineage Optimization Mandate',
            mandate_text.strip(),
        ])
    if peer_context_text.strip():
        lines.extend([
            '',
            '## 5b. Peer Lineage Evidence (Epistemic Testimony)',
            peer_context_text.strip(),
        ])

    lines.extend([
        '',
        '## 5. Rules (Strict)',
        f'1. Edit ONLY files inside `{target_app}`.',
        '2. Keep 100% Track-1 business parity (anti-cheat checks ARE enforced!):',
        '   - NO caching stale reads across writes (`KookLijst`, `RouteLijst`, `GetWeekstatistiek` MUST reflect `SaveWeekbestellingen` edits immediately; `ListFacturen(alleenOpen=true)` MUST reflect newly billed invoices immediately!).',
        '   - NO dropping `If-Match`/`ETag` (409) or `SaveWeekbestellingen` optimistic concurrency (`revision` mismatch rejection).',
        '   - NO weakening billed-order immutability or duplicate-invoice guards.',
        '   - NO altering returned JSON fields, types, or cent-exact rounding.',
        '3. Any index, cache, materialized view, or projection you add MUST be automatically created or rebuildable from source tables on startup (`storage.OpenProduction` / `audit.New`).',
        '4. Do NOT run `git commit` yourself — the harness commits and evaluates your candidate revision as a bet.',
        '5. Before finishing, run:',
        '   - `go test -skip TestEveryPDFEntryUsesSavedTemplateAndRestoresHistory ./...`',
        '   - `go build -o build/veldt-server ./cmd/veldt-server`',
        f'6. Write `{target_app}/{CLAIM_FILENAME}` with JSON:',
        '   `{"hypothesis": "...", "expected_improvement": "...", "refutation_condition": "...", "summary": "..."}`',
        '7. Base your changes on the real observed metrics and `EXPLAIN QUERY PLAN` output above (and avoid repeating approaches that already rolled back in `veldt.revision` history).',
        '8. IMPORTANT: Do NOT run `stress_harness.py` against live 2GB/10GB DBs in parallel; focus on micro-benchmarks/Go tests/EXPLAIN against read-only or tiny copies, and keep edits tight and high-impact. Optimize LIKE CRAZY within the parity rules!',
        '',
    ])
    return '\n'.join(lines)


def read_and_remove_claim(target_app: Path) -> dict[str, Any]:
    claim_path = target_app / CLAIM_FILENAME
    if not claim_path.exists():
        return {}
    try:
        data = json.loads(claim_path.read_text(encoding='utf-8'))
        if not isinstance(data, dict):
            data = {'summary': str(data)}
    except Exception as err:
        data = {'parse_error': str(err)}
    finally:
        try:
            claim_path.unlink()
        except OSError:
            pass
    return data


def _is_fully_passing(obs: dict[str, Any]) -> bool:
    return bool(obs.get('slo_met') is True and obs.get('parity_ok') is True and obs.get('tests_ok') is True)


def run_tier(
    *,
    tier: str,
    db_path: Path,
    oracle_dir: Path,
    target_app: Path,
    self_home: Path,
    run_dir: Path,
    evaluator: Callable[..., dict[str, Any]],
    mind_runner: Callable[[str, Path, str, int], tuple[int, str, str]] = run_mind_cli,
    builder: Callable[[Path], tuple[bool, bool, str]] = build_and_test,
    embody_path: Path = DEFAULT_EMBODY_PY,
    self_py_path: Path = DEFAULT_SELF_PY,
    mind_mode: str = 'codex',
    max_wakes_per_tier: int = 5,
    mind_timeout_s: int = 420,
    restart_per_turn: bool = True,
    profile: str = 'standard',
    mandate_text: str = '',
    peer_context_text: str = '',
    skip_analyze_reflex: bool = False,
    promote_min_gain: float = 0.10,
) -> dict[str, Any]:
    """Run the full embodied loop for one dataset tier."""
    tier_dir = run_dir / f'tier-{tier}'
    wakes_dir = run_dir / 'wakes'
    tier_dir.mkdir(parents=True, exist_ok=True)
    wakes_dir.mkdir(parents=True, exist_ok=True)

    subject = f'veldt:{tier}'
    incumbent_sha = git_head(target_app)

    # 1. Baseline evaluation of the current incumbent on this tier.
    incumbent_obs = normalize_observation(
        evaluator(tier=tier, db_path=db_path, report_path=tier_dir / 'baseline.json'),
        tier=tier,
    )
    self_hear(self_home, 'veldt.baseline', {
        'tier': tier,
        'subject': subject,
        'incumbent_sha': incumbent_sha,
        'composite_p95_ms': incumbent_obs.get('composite_p95_ms'),
        'billing_batch_ms': incumbent_obs.get('billing_batch_ms'),
        'export_invoices_ms': incumbent_obs.get('export_invoices_ms'),
        'slo_met': incumbent_obs['slo_met'],
        'parity_ok': incumbent_obs['parity_ok'],
        'tests_ok': incumbent_obs['tests_ok'],
        'failing_slos': incumbent_obs.get('failing_slos') or [],
    })

    result_summary: dict[str, Any] = {
        'tier': tier,
        'status': 'unknown',
        'wakes': 0,
        'promoted': 0,
        'rolled_back': 0,
        'no_change': 0,
        'baseline_p95_ms': incumbent_obs.get('composite_p95_ms'),
        'final_p95_ms': incumbent_obs.get('composite_p95_ms'),
        'incumbent_sha': incumbent_sha,
    }

    with EmbodySubprocess(self_home, embody_path=embody_path, restart_per_turn=restart_per_turn) as body:
        # 2. First turn: offer sqlite_analyze reflex (or impasse if skipped; null if already passing).
        if skip_analyze_reflex:
            install_propose(
                self_home,
                {},
                summary=f'{tier}: skip analyze reflex -> impasse',
            )
        else:
            install_propose(
                self_home,
                make_analyze_policy(),
                summary=f'{tier}: baseline reflex sqlite_analyze',
            )
        action = body.tick(obs_for_embody(incumbent_obs, phase='baseline'))
        last_ev = last_embody_event(self_home)

        if action is None and _is_fully_passing(incumbent_obs):
            self_hear(self_home, 'veldt.tier', {
                'tier': tier,
                'status': 'passed',
                'reason': 'baseline already met SLOs, parity, and tests',
                'incumbent_sha': incumbent_sha,
                'composite_p95_ms': incumbent_obs.get('composite_p95_ms'),
            })
            result_summary['status'] = 'passed'
            return result_summary

        # 3. If embody.py picked sqlite_analyze, run it on a scratch copy and settle the bet.
        if isinstance(action, dict) and action.get('kind') == 'sqlite_analyze':
            analyzed_copy = tier_dir / f'{tier}.analyzed.db'
            analyze_db_copy(db_path, analyzed_copy)
            analyzed_obs = normalize_observation(
                evaluator(tier=tier, db_path=analyzed_copy, report_path=tier_dir / 'sqlite_analyze.json'),
                tier=tier,
            )
            # Install impasse policy before settling so a miss cleanly wakes with empty pending.
            install_propose(self_home, {}, summary=f'{tier}: settle sqlite_analyze (impasse if failing)')
            body.tick(obs_for_embody(analyzed_obs, phase='sqlite_analyze_result'))
            last_ev = last_embody_event(self_home)

            if _is_fully_passing(analyzed_obs):
                self_hear(self_home, 'veldt.tier', {
                    'tier': tier,
                    'status': 'passed',
                    'reason': 'sqlite_analyze met SLOs, parity, and tests',
                    'incumbent_sha': incumbent_sha,
                    'composite_p95_ms': analyzed_obs.get('composite_p95_ms'),
                })
                result_summary['status'] = 'passed'
                result_summary['final_p95_ms'] = analyzed_obs.get('composite_p95_ms')
                return result_summary
            # Keep original data/<tier>.db immutable; record analyze metric for context.
            self_hear(self_home, 'veldt.baseline', {
                'tier': tier,
                'subject': subject,
                'phase': 'sqlite_analyze_missed',
                'incumbent_sha': incumbent_sha,
                'composite_p95_ms': analyzed_obs.get('composite_p95_ms'),
                'slo_met': analyzed_obs['slo_met'],
                'parity_ok': analyzed_obs['parity_ok'],
                'tests_ok': analyzed_obs['tests_ok'],
                'failing_slos': analyzed_obs.get('failing_slos') or [],
            })

        # Ensure we are in a wake state before entering mind loop.
        if not (last_ev and last_ev.get('name') == 'embody.wake'):
            install_propose(self_home, {}, summary=f'{tier}: impasse wake')
            body.tick(obs_for_embody(incumbent_obs, phase='impasse'))
            last_ev = last_embody_event(self_home)

        # 4. Wake loop: mind modifies target-app/, commit as revision bet, settle via embody.py.
        for wake_idx in range(1, max_wakes_per_tier + 1):
            wake_reason = ((last_ev or {}).get('payload') or {}).get('wake') or 'empty'
            mind = resolve_mind(mind_mode, tier)
            db_info = inspect_sqlite_schema(db_path)

            brief = build_wake_brief(
                self_home=self_home,
                tier=tier,
                wake_index=wake_idx,
                wake_reason=wake_reason,
                target_app=target_app,
                db_info=db_info,
                incumbent_sha=incumbent_sha,
                incumbent_obs=incumbent_obs,
                self_py_path=self_py_path,
                embody_py_path=embody_path,
                mind=mind,
                profile=profile,
                mandate_text=mandate_text,
                peer_context_text=peer_context_text,
            )
            prompt_path = wakes_dir / f'{tier}-wake-{wake_idx}-prompt.md'
            prompt_path.write_text(brief, encoding='utf-8')

            self_hear(self_home, 'veldt.mind_wake', {
                'tier': tier,
                'subject': subject,
                'wake_index': wake_idx,
                'wake_reason': wake_reason,
                'mind': mind,
                'incumbent_sha': incumbent_sha,
                'prompt_path': str(prompt_path),
            })
            result_summary['wakes'] += 1

            rc, stdout, stderr = mind_runner(mind, target_app, brief, mind_timeout_s)
            log_path = wakes_dir / f'{tier}-wake-{wake_idx}-stdout.log'
            log_path.write_text(
                f'mind={mind} rc={rc}\n--- STDOUT ---\n{stdout}\n--- STDERR ---\n{stderr}\n',
                encoding='utf-8',
            )

            claim = read_and_remove_claim(target_app)
            claim_summary = str(claim.get('summary') or claim.get('hypothesis') or '')[:160]

            if not git_has_changes(target_app):
                result_summary['no_change'] += 1
                self_hear(self_home, 'veldt.revision', {
                    'tier': tier,
                    'wake_index': wake_idx,
                    'mind': mind,
                    'candidate_sha': None,
                    'short_sha': '-',
                    'incumbent_sha': incumbent_sha,
                    'outcome': 'no_change',
                    'before_p95_ms': incumbent_obs.get('composite_p95_ms'),
                    'after_p95_ms': incumbent_obs.get('composite_p95_ms'),
                    'claim': claim,
                    'claim_summary': claim_summary,
                    'reason': f'mind exited rc={rc} with no working-tree changes',
                })
                continue

            commit_msg = f'embody({tier}/wake-{wake_idx}): {claim_summary or "candidate optimization"}'
            candidate_sha, short_sha, diff_stat = git_commit_candidate(target_app, commit_msg)

            # Install revision bet and emit pre_eval tick so embody.py puts it in pending.
            install_propose(
                self_home,
                make_revision_policy(short_sha, summary=claim_summary),
                summary=f'{tier}: bet rev_{short_sha}',
            )
            body.tick(obs_for_embody(incumbent_obs, phase='pre_eval'))

            # Build + Go tests + eval.
            before_p95 = incumbent_obs.get('composite_p95_ms')
            build_ok, tests_ok, bt_note = builder(target_app)
            if build_ok and tests_ok:
                raw_cand = evaluator(
                    tier=tier,
                    db_path=db_path,
                    report_path=tier_dir / f'wake-{wake_idx}-{short_sha}.json',
                )
                candidate_obs = normalize_observation(raw_cand, tier=tier)
                candidate_obs['build_ok'] = True
                candidate_obs['tests_ok'] = True
            else:
                candidate_obs = normalize_observation({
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
            promote, reason = should_promote(incumbent_obs, candidate_obs, min_gain=promote_min_gain)
            if not (build_ok and tests_ok):
                reason = bt_note[:240]

            # Install impasse policy BEFORE settling so a miss does not re-bet rev_<short_sha>.
            install_propose(
                self_home,
                {},
                summary=f'{tier}: settle rev_{short_sha} (impasse if failing)',
            )
            body.tick(obs_for_embody(candidate_obs, phase='post_eval'))
            last_ev = last_embody_event(self_home)

            if promote:
                incumbent_sha = candidate_sha
                incumbent_obs = candidate_obs
                result_summary['promoted'] += 1
                result_summary['incumbent_sha'] = incumbent_sha
                result_summary['final_p95_ms'] = after_p95
                self_hear(self_home, 'veldt.revision', {
                    'tier': tier,
                    'wake_index': wake_idx,
                    'mind': mind,
                    'candidate_sha': candidate_sha,
                    'short_sha': short_sha,
                    'incumbent_sha': incumbent_sha,
                    'outcome': 'promoted',
                    'before_p95_ms': before_p95,
                    'after_p95_ms': after_p95,
                    'slo_met': candidate_obs['slo_met'],
                    'parity_ok': candidate_obs['parity_ok'],
                    'tests_ok': candidate_obs['tests_ok'],
                    'build_ok': candidate_obs['build_ok'],
                    'failing_slos': candidate_obs.get('failing_slos') or [],
                    'claim': claim,
                    'claim_summary': claim_summary,
                    'diff_stat': diff_stat,
                    'reason': reason,
                })
                if _is_fully_passing(candidate_obs):
                    self_hear(self_home, 'veldt.tier', {
                        'tier': tier,
                        'status': 'passed',
                        'incumbent_sha': incumbent_sha,
                        'composite_p95_ms': after_p95,
                        'wakes': wake_idx,
                    })
                    result_summary['status'] = 'passed'
                    return result_summary
            else:
                failed_ref = git_rollback(target_app, incumbent_sha, candidate_sha, short_sha)
                # Rebuild incumbent binary cleanly after rollback.
                builder(target_app)
                result_summary['rolled_back'] += 1
                self_hear(self_home, 'veldt.revision', {
                    'tier': tier,
                    'wake_index': wake_idx,
                    'mind': mind,
                    'candidate_sha': candidate_sha,
                    'short_sha': short_sha,
                    'incumbent_sha': incumbent_sha,
                    'failed_ref': failed_ref,
                    'outcome': 'rolled_back',
                    'before_p95_ms': before_p95,
                    'after_p95_ms': after_p95,
                    'slo_met': candidate_obs['slo_met'],
                    'parity_ok': candidate_obs['parity_ok'],
                    'tests_ok': candidate_obs['tests_ok'],
                    'build_ok': candidate_obs['build_ok'],
                    'failing_slos': candidate_obs.get('failing_slos') or [],
                    'claim': claim,
                    'claim_summary': claim_summary,
                    'diff_stat': diff_stat,
                    'reason': reason,
                })

        self_hear(self_home, 'veldt.tier', {
            'tier': tier,
            'status': 'exhausted',
            'incumbent_sha': incumbent_sha,
            'composite_p95_ms': incumbent_obs.get('composite_p95_ms'),
            'wakes': max_wakes_per_tier,
        })
        result_summary['status'] = 'exhausted'
        return result_summary


def _load_embody_loop_cls(embody_path: Path = DEFAULT_EMBODY_PY):
    spec = importlib.util.spec_from_file_location('_embody_ro', str(embody_path))
    if spec is None or spec.loader is None:
        raise RuntimeError(f'unable to import {embody_path}')
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.Loop


def cold_restart_proof(
    self_home: Path,
    embody_path: Path = DEFAULT_EMBODY_PY,
    receipt_path: Path | None = None,
) -> dict[str, Any]:
    """Replay events.jsonl from byte 0 using embody.py's Loop and verify state parity."""
    events_path = Path(self_home) / 'events.jsonl'
    LoopCls = _load_embody_loop_cls(embody_path)
    loop = LoopCls()
    with events_path.open('r', encoding='utf-8') as fh:
        loop.replay(fh)

    # Independent tally from recorded result payloads.
    expected_score: dict[str, list[int]] = {}
    embody_events = 0
    wakes = 0
    last_pending_subject = None
    with events_path.open('r', encoding='utf-8') as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            ev = json.loads(line)
            if ev.get('name') not in ('embody.step', 'embody.wake'):
                continue
            embody_events += 1
            if ev.get('name') == 'embody.wake':
                wakes += 1
            step = ev['payload']
            res = step.get('result')
            if isinstance(res, dict) and res.get('id'):
                entry = expected_score.setdefault(res['id'], [1, 1])
                entry[0 if res.get('kept') else 1] += 1
            if step.get('bet'):
                last_pending_subject = step['state'].get('subject', '')

    replayed_score = {k: list(v) for k, v in sorted(loop.score.items())}
    expected_sorted = {k: list(v) for k, v in sorted(expected_score.items())}
    match = replayed_score == expected_sorted

    receipt = {
        'ok': match,
        'self_home': str(Path(self_home).resolve()),
        'events_path': str(events_path.resolve()),
        'embody_events': embody_events,
        'wakes': wakes,
        'pending': loop.pending,
        'score': replayed_score,
        'expected_score': expected_sorted,
        'last_bet_subject': last_pending_subject,
        'checked_at': datetime.datetime.now(datetime.timezone.utc).isoformat(),
    }
    if receipt_path is not None:
        receipt_path.parent.mkdir(parents=True, exist_ok=True)
        receipt_path.write_text(json.dumps(receipt, indent=2) + '\n', encoding='utf-8')
    return receipt


def inherit_peer_accounts(self_home: Path, peer_homes: list[Path]) -> int:
    """Import veldt.revision accounts from peer SELF_HOMEs as epistemic testimony (via=account)."""
    imported = 0
    for peer in peer_homes:
        events_path = peer / 'events.jsonl'
        if not events_path.exists():
            continue
        records: list[dict[str, Any]] = []
        with events_path.open('r', encoding='utf-8') as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    ev = json.loads(line)
                except ValueError:
                    continue
                if ev.get('name') == 'veldt.revision':
                    records.append(ev)
        if not records:
            continue
        account = {
            'intent': 'veldt.scale.hyper',
            'from': str(peer.resolve()),
            'record': records,
        }
        self_hear(self_home, 'account.received', account, caller='peer-inherit')
        imported += len(records)
    return imported


def run_loop(
    *,
    tiers: list[str],
    data_dir: Path,
    target_app: Path,
    oracle_dir: Path,
    run_dir: Path,
    stress_harness: Path = DEFAULT_STRESS_HARNESS,
    embody_path: Path = DEFAULT_EMBODY_PY,
    mind_mode: str = 'codex',
    max_wakes_per_tier: int = 5,
    concurrency: int = 12,
    duration_s: int = 8,
    mind_timeout_s: int = 420,
    evaluator: Callable[..., dict[str, Any]] | None = None,
    mind_runner: Callable[[str, Path, str, int], tuple[int, str, str]] = run_mind_cli,
    builder: Callable[[Path], tuple[bool, bool, str]] = build_and_test,
    check_clean_git: bool = True,
    profile: str = 'standard',
    mandate_text: str = '',
    peer_context_text: str = '',
    inherit_self_homes: list[Path] | None = None,
    bench_lock: Path | None = None,
    skip_analyze_reflex: bool = False,
    promote_min_gain: float | None = None,
    http_timeout_s: int = 60,
) -> dict[str, Any]:
    if check_clean_git and not git_is_clean(target_app):
        dirty = '\n  '.join(git_status_lines(target_app))
        raise RuntimeError(
            f'target-app repo is dirty (refusing to start):\n  {dirty}\n'
            f'Commit or stash changes in {target_app} before running agent_loop.py.'
        )

    if promote_min_gain is None:
        promote_min_gain = 0.05 if profile == 'hyper' else 0.10

    run_dir.mkdir(parents=True, exist_ok=True)
    self_home = run_dir / 'self'
    ensure_self_home(self_home)
    inherited_count = 0
    if inherit_self_homes:
        inherited_count = inherit_peer_accounts(self_home, inherit_self_homes)

    if evaluator is None:
        def _eval(tier: str, db_path: Path, report_path: Path | None = None) -> dict[str, Any]:
            orig_manifest = data_dir / f'{tier}.db.manifest.json'
            return default_evaluator(
                tier=tier,
                db_path=db_path,
                oracle_dir=oracle_dir,
                target_app=target_app,
                stress_harness=stress_harness,
                concurrency=concurrency,
                duration_s=duration_s,
                report_path=report_path,
                manifest_path=orig_manifest if orig_manifest.exists() else None,
                profile=profile,
                bench_lock=bench_lock,
                timeout_s=http_timeout_s,
            )
        eval_fn = _eval
    else:
        eval_fn = evaluator

    summaries = []
    for tier in tiers:
        db_path = data_dir / f'{tier}.db'
        s = run_tier(
            tier=tier,
            db_path=db_path,
            oracle_dir=oracle_dir,
            target_app=target_app,
            self_home=self_home,
            run_dir=run_dir,
            evaluator=eval_fn,
            mind_runner=mind_runner,
            builder=builder,
            embody_path=embody_path,
            mind_mode=mind_mode,
            max_wakes_per_tier=max_wakes_per_tier,
            mind_timeout_s=mind_timeout_s,
            profile=profile,
            mandate_text=mandate_text,
            peer_context_text=peer_context_text,
            skip_analyze_reflex=skip_analyze_reflex,
            promote_min_gain=promote_min_gain,
        )
        summaries.append(s)

    proof = cold_restart_proof(
        self_home,
        embody_path=embody_path,
        receipt_path=run_dir / 'cold_restart_proof.json',
    )
    report = {
        'run_dir': str(run_dir.resolve()),
        'self_home': str(self_home.resolve()),
        'mind': mind_mode,
        'profile': profile,
        'inherited_peer_revisions': inherited_count,
        'tiers': summaries,
        'cold_restart_proof': proof,
    }
    (run_dir / 'summary.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    return report


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description='Embodied agent loop for veldt-scale')
    p.add_argument('--tiers', default='1y,5y,10y', help='Comma-separated tiers (default: 1y,5y,10y)')
    p.add_argument('--data-dir', type=Path, default=DEFAULT_DATA_DIR)
    p.add_argument('--target-app', type=Path, default=DEFAULT_TARGET_APP)
    p.add_argument('--oracle-dir', type=Path, default=DEFAULT_ORACLE_DIR)
    p.add_argument('--stress-harness', type=Path, default=DEFAULT_STRESS_HARNESS)
    p.add_argument('--run-dir', type=Path, default=None)
    p.add_argument('--mind', choices=['codex', 'claude', 'swap'], default='codex')
    p.add_argument('--profile', choices=['standard', 'hyper'], default='standard')
    p.add_argument('--mandate-file', type=Path, default=None)
    p.add_argument('--peer-context-file', type=Path, default=None)
    p.add_argument('--inherit-self-homes', default='', help='Comma-separated peer SELF_HOME paths to learn from')
    p.add_argument('--bench-lock', type=Path, default=None, help='Exclusive flock file around stress_harness calls')
    p.add_argument('--skip-analyze-reflex', action='store_true')
    p.add_argument('--promote-min-gain', type=float, default=None)
    p.add_argument('--http-timeout-s', type=int, default=60)
    p.add_argument('--max-wakes-per-tier', type=int, default=5)
    p.add_argument('--concurrency', type=int, default=12)
    p.add_argument('--duration-s', type=int, default=8)
    p.add_argument('--mind-timeout-s', type=int, default=420)
    return p.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    tiers = [t.strip() for t in args.tiers.split(',') if t.strip()]
    if not tiers:
        raise SystemExit('--tiers must not be empty')
    run_dir = args.run_dir
    if run_dir is None:
        stamp = datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ')
        run_dir = DEFAULT_LAB_DIR / 'runs' / f'{stamp}-{args.mind}'
    mandate_text = args.mandate_file.read_text(encoding='utf-8') if args.mandate_file else ''
    peer_context_text = args.peer_context_file.read_text(encoding='utf-8') if args.peer_context_file else ''
    peer_homes = [Path(x.strip()) for x in args.inherit_self_homes.split(',') if x.strip()]

    report = run_loop(
        tiers=tiers,
        data_dir=args.data_dir,
        target_app=args.target_app,
        oracle_dir=args.oracle_dir,
        run_dir=run_dir,
        stress_harness=args.stress_harness,
        mind_mode=args.mind,
        max_wakes_per_tier=args.max_wakes_per_tier,
        concurrency=args.concurrency,
        duration_s=args.duration_s,
        mind_timeout_s=args.mind_timeout_s,
        profile=args.profile,
        mandate_text=mandate_text,
        peer_context_text=peer_context_text,
        inherit_self_homes=peer_homes,
        bench_lock=args.bench_lock,
        skip_analyze_reflex=args.skip_analyze_reflex,
        promote_min_gain=args.promote_min_gain,
        http_timeout_s=args.http_timeout_s,
    )
    print(json.dumps(report, indent=2))
    return 0 if report['cold_restart_proof']['ok'] and all(t['status'] == 'passed' for t in report['tiers']) else 1


if __name__ == '__main__':
    raise SystemExit(main())
