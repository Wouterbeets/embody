#!/usr/bin/env python3
"""Step-by-step Embodied Gemini driver for veldt-events (event-log-only).

Reuses unmodified embody.py + mini-self + experience_view.py primitives from
labs/veldt-scale/agent_loop.py, exposing the same three subcommands as
champion_driver.py so a workflow can invoke fresh Gemini minds on each wake:
  - prepare-tier --tier <1y|5y|10y|10gb>
  - settle-wake  --tier <1y|5y|10y|10gb> --wake <n>
  - finalize     --tiers <comma-list>
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import subprocess
import sys
from typing import Any

LAB_DIR = Path(__file__).resolve().parent
VELDT_SCALE_DIR = LAB_DIR.parent / "veldt-scale"
DEFAULT_DATA_DIR = LAB_DIR / "data"
DEFAULT_ORACLE_DIR = VELDT_SCALE_DIR / "data" / "oracles"
DEFAULT_EVAL_SCRIPT = LAB_DIR / "eval_events.py"

if str(VELDT_SCALE_DIR) not in sys.path:
    sys.path.insert(0, str(VELDT_SCALE_DIR))

import agent_loop as al  # noqa: E402

GO_TEST_CMD = ["go", "test", "./..."]
GO_BUILD_CMD = ["go", "build", "-o", "build/veldt-events-server", "."]
BINARY_REL_PATH = "build/veldt-events-server"
IGNORED_DIRTY_PATHS = (BINARY_REL_PATH,)
CLAIM_FILENAME = al.CLAIM_FILENAME
MIND_NAME = "gemini-neon"

EVENTS_SLO_KEYS = (
    "read_p95_slo",
    "write_p95_slo",
    "billing_slo",
    "export_slo",
    "cold_startup_slo",
    "zero_errors",
)


# --- Git & build helpers scoped strictly to veldt-events-server ---

def _git(target_app: Path, *args: str, check: bool = True) -> subprocess.CompletedProcess[str]:
    proc = subprocess.run(
        ["git", "-C", str(target_app), *args],
        text=True,
        capture_output=True,
        check=False,
    )
    if check and proc.returncode != 0:
        raise RuntimeError(
            f"git {' '.join(args)} failed: {proc.stderr.strip() or proc.stdout.strip()}"
        )
    return proc


def _pathspec_excludes(*extra: str) -> list[str]:
    items = [*IGNORED_DIRTY_PATHS, *extra]
    return ["--", ".", *[f":!{p}" for p in items]]


def events_git_head(target_app: Path) -> str:
    return _git(target_app, "rev-parse", "HEAD").stdout.strip()


def events_git_status_lines(target_app: Path, ignore_claim: bool = False) -> list[str]:
    excludes = _pathspec_excludes(CLAIM_FILENAME) if ignore_claim else _pathspec_excludes()
    out = _git(target_app, "status", "--porcelain", "--untracked-files=all", *excludes).stdout
    return [line for line in out.splitlines() if line.strip()]


def events_git_has_changes(target_app: Path) -> bool:
    return len(events_git_status_lines(target_app, ignore_claim=True)) > 0


def events_git_commit_candidate(target_app: Path, message: str) -> tuple[str, str, str]:
    """Commit candidate changes excluding build/veldt-events-server and .veldt-claim.json."""
    _git(target_app, "add", "-A")
    _git(target_app, "reset", "-q", "HEAD", "--", *IGNORED_DIRTY_PATHS, CLAIM_FILENAME, check=False)
    _git(target_app, "commit", "--no-verify", "-m", message)
    sha = events_git_head(target_app)
    short_sha = sha[:10]
    diff_stat = _git(target_app, "show", "--stat", "--format=", sha).stdout.strip()
    return sha, short_sha, diff_stat


def events_git_rollback(
    target_app: Path,
    incumbent_sha: str,
    candidate_sha: str,
    short_sha: str,
) -> str:
    ref_name = f"refs/failed/{short_sha}"
    _git(target_app, "update-ref", ref_name, candidate_sha)
    _git(target_app, "reset", "--hard", incumbent_sha)
    _git(target_app, "clean", "-fd", "-e", BINARY_REL_PATH)
    return ref_name


def events_build_and_test(target_app: Path, timeout_s: int = 300) -> tuple[bool, bool, str]:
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
        tail = (test_proc.stderr + "\n" + test_proc.stdout).strip()[-1500:]
        notes.append(f"go test failed (rc={test_proc.returncode}): {tail}")
    else:
        notes.append("go test passed")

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
        tail = (build_proc.stderr + "\n" + build_proc.stdout).strip()[-1500:]
        notes.append(f"go build failed (rc={build_proc.returncode}): {tail}")
    else:
        notes.append("go build passed")

    return build_ok, tests_ok, "; ".join(notes)


# --- Observation & state helpers ---

def _state_path(run_dir: Path, tier: str) -> Path:
    return run_dir / f"tier-{tier}" / "state.json"


def _load_state(run_dir: Path, tier: str) -> dict[str, Any]:
    return json.loads(_state_path(run_dir, tier).read_text(encoding="utf-8"))


def _save_state(run_dir: Path, tier: str, state: dict[str, Any]) -> None:
    p = _state_path(run_dir, tier)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")


def _ensure_initialized(args: argparse.Namespace) -> Path:
    run_dir: Path = args.run_dir
    run_dir.mkdir(parents=True, exist_ok=True)
    self_home = run_dir / "self"
    marker = run_dir / ".initialized"
    if not marker.exists():
        al.ensure_self_home(self_home)
        peers = [Path(x.strip()) for x in args.inherit_self_homes.split(",") if x.strip()]
        imported = al.inherit_peer_accounts(self_home, peers) if peers else 0
        marker.write_text(
            json.dumps({"inherited_peer_revisions": imported}) + "\n",
            encoding="utf-8",
        )
    return self_home


def normalize_events_obs(obs: dict[str, Any], tier: str) -> dict[str, Any]:
    out = dict(obs)
    out["tier"] = str(obs.get("tier") or tier)
    out["subject"] = str(obs.get("subject") or f"veldt-events:{tier}")
    out["slo_met"] = bool(obs.get("slo_met", False))
    out["parity_ok"] = bool(obs.get("parity_ok", False))
    out["tests_ok"] = bool(obs.get("tests_ok", True))
    out["build_ok"] = bool(obs.get("build_ok", True))
    out["eventlog_only_ok"] = bool(obs.get("eventlog_only_ok", False))
    out["cold_rebuild_ok"] = bool(obs.get("cold_rebuild_ok", False))
    out["jsonl_grew_ok"] = bool(obs.get("jsonl_grew_ok", False))
    out["error_count"] = int(obs.get("error_count", 0))
    if "failing_slos" not in out:
        failing = [k for k in EVENTS_SLO_KEYS if k in out and out[k] is False]
        passing = [k for k in EVENTS_SLO_KEYS if k in out and out[k] is True]
        out["failing_slos"] = failing
        out.setdefault("passing_slos", passing)
    return out


def _is_fully_passing(obs: dict[str, Any]) -> bool:
    return bool(
        obs.get("slo_met") is True
        and obs.get("parity_ok") is True
        and obs.get("tests_ok") is True
        and obs.get("build_ok", True) is True
        and obs.get("eventlog_only_ok") is True
        and obs.get("cold_rebuild_ok") is True
        and obs.get("jsonl_grew_ok") is True
    )


def _obs_for_embody(obs: dict[str, Any], phase: str) -> dict[str, Any]:
    state = al.obs_for_embody(obs, phase=phase)
    for key in ("cold_startup_ms", "cold_rebuild_ms", "peak_rss_mb"):
        if key in obs and obs[key] is not None:
            state[key] = obs[key]
    return state


def _eval_tier(args: argparse.Namespace, tier: str, report_path: Path) -> dict[str, Any]:
    tier_home = args.data_dir / tier
    oracle_path = args.oracle_dir / f"{tier}.json"
    binary_path = args.target_app / BINARY_REL_PATH
    cmd = [
        sys.executable,
        "-B",
        str(args.eval_script),
        "--home", str(tier_home),
        "--binary", str(binary_path),
        "--target-app", str(args.target_app),
        "--tier", tier,
        "--oracle", str(oracle_path),
        "--profile", args.profile,
        "--concurrency", str(args.concurrency),
        "--duration-s", str(args.duration_s),
        "--timeout-s", str(args.http_timeout_s),
        "--startup-timeout-s", str(args.startup_timeout_s),
        "--out", str(report_path),
    ]
    manifest = tier_home / "manifest.json"
    if manifest.exists():
        cmd.extend(["--manifest", str(manifest)])
    if args.bench_lock is not None:
        cmd.extend(["--bench-lock", str(args.bench_lock)])

    report_path.parent.mkdir(parents=True, exist_ok=True)
    proc = subprocess.run(cmd, text=True, capture_output=True, check=False)
    if report_path.exists():
        raw = json.loads(report_path.read_text(encoding="utf-8"))
    elif proc.returncode == 0:
        raw = al._extract_last_json_object(proc.stdout)
    else:
        raise RuntimeError(
            f"eval_events.py failed (rc={proc.returncode}): "
            f"{proc.stderr.strip() or proc.stdout.strip()}"
        )
    return normalize_events_obs(raw, tier=tier)


# --- Source-in-Prompt wake brief ---

def _format_jsonl_sizes(sizes: dict[str, Any]) -> str:
    if not sizes:
        return "- (no `*.jsonl` size data reported)"
    lines: list[str] = []
    for rel, b in sorted(sizes.items()):
        try:
            mb = float(b) / (1024.0 * 1024.0)
            lines.append(f"- `{rel}`: `{int(b)}` bytes (`{mb:.2f} MB`)")
        except (TypeError, ValueError):
            lines.append(f"- `{rel}`: `{b}`")
    return "\n".join(lines)


def build_events_wake_brief(
    *,
    self_home: Path,
    tier: str,
    wake_index: int,
    wake_reason: str,
    target_app: Path,
    incumbent_sha: str,
    incumbent_obs: dict[str, Any],
    profile: str,
    mandate_text: str = "",
    peer_context_text: str = "",
) -> str:
    """Build a sharp Source-in-Prompt wake brief for a fresh Gemini mind."""
    self_src = (
        al.DEFAULT_SELF_PY.read_text(encoding="utf-8")
        if al.DEFAULT_SELF_PY.exists()
        else "(self.py unavailable)"
    )
    embody_src = (
        al.DEFAULT_EMBODY_PY.read_text(encoding="utf-8")
        if al.DEFAULT_EMBODY_PY.exists()
        else "(embody.py unavailable)"
    )
    try:
        experience = al.self_view(self_home, "experience").strip()
    except Exception as err:
        experience = f"(unavailable: {err})"

    recent_events = al.tail_relevant_events(self_home, limit=15)
    rev_history = al.all_revision_events(self_home)
    violations = incumbent_obs.get("violations") or []

    lines: list[str] = [
        f"# Veldt Events Wake Brief — tier `{tier}` · wake `{wake_index}` (`{wake_reason}`) · mind `{MIND_NAME}`",
        "",
        "You are a fresh Gemini mind waking inside an unmodified `self.py` + `embody.py` embodied loop.",
        "This is **Track 2 (Event-Log-Only)**: ZERO SQLite or embedded/external DB engines are allowed.",
        "Optimize ONLY inside the target Go repository to meet every Hyper SLO, cold startup/rebuild limit,",
        "and 100% Track-1 business parity purely from append-only `*.jsonl` event logs.",
        "",
        "## 1. Frozen Substrate: `/home/wouter/self/self.py`",
        "```python",
        self_src.rstrip("\n"),
        "```",
        "",
        "## 2. Frozen Substrate: `/home/wouter/embody/embody.py`",
        "```python",
        embody_src.rstrip("\n"),
        "```",
        "",
        "## 3. Inherited Experience (`self view experience`)",
        "```text",
        experience,
        "```",
        "",
        "### Full `veldt.revision` History (Promoted & Rolled Back)",
    ]
    if rev_history:
        for r in rev_history:
            lines.append(f"- `{json.dumps(r, ensure_ascii=False, sort_keys=True)}`")
    else:
        lines.append("- (none yet)")

    lines.extend([
        "",
        "### Last 15 Relevant Events",
        "```jsonl",
        *[json.dumps(e, ensure_ascii=False) for e in recent_events],
        "```",
        "",
        "## 4. Current Tier & Observed Event-Log Metrics",
        f"- Target app: `{target_app}`",
        f"- Tier: `{tier}`",
        f"- Incumbent SHA: `{incumbent_sha}`",
        f"- SLO Profile: `{profile}` | Limits: `{json.dumps(incumbent_obs.get('limits') or {})}`",
        f"- `composite_p95_ms`: `{incumbent_obs.get('composite_p95_ms', '-')}` (lower is better)",
        f"- Throughput: `{incumbent_obs.get('rps', '-')}` req/s | `error_count`: `{incumbent_obs.get('error_count', 0)}`",
        f"- `cold_startup_ms`: `{incumbent_obs.get('cold_startup_ms', '-')}` ms",
        f"- `cold_rebuild_ms` (after deleting ALL non-`.jsonl` files): `{incumbent_obs.get('cold_rebuild_ms', '-')}` ms",
        f"- `peak_rss_mb`: `{incumbent_obs.get('peak_rss_mb', '-')}` MB | `cold_rebuild_rss_mb`: `{incumbent_obs.get('cold_rebuild_rss_mb', '-')}` MB",
        f"- `billing_batch_ms`: `{incumbent_obs.get('billing_batch_ms', '-')}` ms",
        f"- `export_invoices_ms`: `{incumbent_obs.get('export_invoices_ms', '-')}` ms",
        f"- `total_jsonl_mb`: `{incumbent_obs.get('total_jsonl_mb', '-')}` MB",
        f"- Gates: `slo_met={incumbent_obs.get('slo_met')}` | `parity_ok={incumbent_obs.get('parity_ok')}` | "
        f"`eventlog_only_ok={incumbent_obs.get('eventlog_only_ok')}` | `jsonl_grew_ok={incumbent_obs.get('jsonl_grew_ok')}` | "
        f"`cold_rebuild_ok={incumbent_obs.get('cold_rebuild_ok')}` | `tests_ok={incumbent_obs.get('tests_ok')}`",
        f"- Failing SLOs: `{json.dumps(incumbent_obs.get('failing_slos') or [])}`",
        "",
        "### Per-Endpoint Latency Table",
        al._format_endpoint_table(incumbent_obs),
        "",
        "### Event-Log File Sizes (`jsonl_sizes_bytes`)",
        _format_jsonl_sizes(incumbent_obs.get("jsonl_sizes_bytes") or {}),
    ])

    if violations:
        lines.extend(["", "### Current Violations / Parity Failures"])
        for v in violations[:25]:
            lines.append(f"- {v}")

    if mandate_text.strip():
        lines.extend([
            "",
            "## 5a. Optimization Mandate",
            mandate_text.strip(),
        ])
    if peer_context_text.strip():
        lines.extend([
            "",
            "## 5b. Peer Evidence (Epistemic Testimony)",
            peer_context_text.strip(),
        ])

    lines.extend([
        "",
        "## 5. Strict Event-Log-Only Rules",
        f"1. Edit ONLY files inside `{target_app}`.",
        "2. **ZERO SQLite / DB Engines**: Static guard scans `go.mod` AND ALL `**/*.go` (including `*_test.go`).",
        "   Forbidden tokens: `database/sql`, `sqlite`, `postgres`, `pgx`, `bolt`, `bbolt`, `badger`, `pebble`, `leveldb`, `duckdb`, `mysql`, `libsql`, `duck`.",
        "3. **Append-only `*.jsonl` durability**: Every write MUST durably append to `*.jsonl`.",
        "   `sub/orders/events.jsonl` and `sub/facturen/events.jsonl` MUST grow after `SaveWeekbestellingen` + `GenereerFacturenVoorDatum`.",
        "4. **Discardable caches ONLY in non-`.jsonl` paths**: On EVERY evaluation, the harness deletes EVERY non-`.jsonl` file",
        "   inside `<scratch>/home` and cold-restarts the server. Derived indexes/snapshots/caches MUST be 100% rebuildable from `*.jsonl` alone.",
        "5. **100% Track-1 Business Parity** (anti-cheat checks enforced):",
        "   - Read-after-write: `KookLijst`, `RouteLijst`, `GetWeekstatistiek` MUST reflect `SaveWeekbestellingen` edits immediately.",
        "   - Billing cache consistency: `ListFacturen(alleenOpen=true)` MUST reflect newly generated invoices immediately and after full cache wipe.",
        "   - Optimistic concurrency: stale `revision` rejection AND stale `If-Match` HTTP 409.",
        "   - Billed-order immutability & duplicate-invoice guard (`aangemaakt == 0` before and after cold rebuild).",
        "   - Exact cent-level billing parity vs SQLite oracle and valid XLSX (`PK` zip) export.",
        "6. Do NOT run `git commit` yourself — `driver.py` commits and evaluates your revision as a bet.",
        "7. Before finishing, run:",
        "   - `go test ./...`",
        "   - `go build -o build/veldt-events-server .`",
        f"8. Write `{target_app}/{CLAIM_FILENAME}` with JSON:",
        '   `{"hypothesis": "...", "expected_improvement": "...", "refutation_condition": "...", "summary": "..."}`',
        "9. Base every optimization on measured data above (and do NOT repeat rolled-back approaches from `veldt.revision` history).",
        "10. Do NOT run `eval_events.py` against large live tiers in parallel; use fast unit tests/micro-benchmarks inside Go.",
        "",
    ])
    return "\n".join(lines)


def _write_wake_brief(
    args: argparse.Namespace,
    self_home: Path,
    tier: str,
    wake_index: int,
    wake_reason: str,
    incumbent_sha: str,
    incumbent_obs: dict[str, Any],
) -> Path:
    wakes_dir = args.run_dir / "wakes"
    wakes_dir.mkdir(parents=True, exist_ok=True)
    mandate_text = args.mandate_file.read_text(encoding="utf-8") if args.mandate_file else ""
    peer_text = args.peer_context_file.read_text(encoding="utf-8") if args.peer_context_file else ""
    brief = build_events_wake_brief(
        self_home=self_home,
        tier=tier,
        wake_index=wake_index,
        wake_reason=wake_reason,
        target_app=args.target_app,
        incumbent_sha=incumbent_sha,
        incumbent_obs=incumbent_obs,
        profile=args.profile,
        mandate_text=mandate_text,
        peer_context_text=peer_text,
    )
    prompt_path = wakes_dir / f"{tier}-wake-{wake_index}-prompt.md"
    prompt_path.write_text(brief, encoding="utf-8")
    return prompt_path


# --- Subcommands ---

def cmd_prepare_tier(args: argparse.Namespace) -> int:
    self_home = _ensure_initialized(args)
    tier = args.tier
    tier_dir = args.run_dir / f"tier-{tier}"
    tier_dir.mkdir(parents=True, exist_ok=True)

    incumbent_sha = events_git_head(args.target_app)
    binary_path = args.target_app / BINARY_REL_PATH
    subject = f"veldt-events:{tier}"

    if not binary_path.exists():
        build_ok, tests_ok, bt_note = events_build_and_test(args.target_app)
    else:
        build_ok, tests_ok, bt_note = True, True, "existing binary reused"

    if build_ok and tests_ok:
        incumbent_obs = _eval_tier(args, tier, tier_dir / "baseline.json")
        incumbent_obs["build_ok"] = True
        incumbent_obs["tests_ok"] = True
    else:
        incumbent_obs = normalize_events_obs({
            "subject": subject,
            "tier": tier,
            "slo_met": False,
            "parity_ok": False,
            "tests_ok": tests_ok,
            "build_ok": build_ok,
            "error_count": 1,
            "violations": [bt_note[:500]],
        }, tier=tier)

    al.self_hear(self_home, "veldt.baseline", {
        "tier": tier,
        "subject": subject,
        "incumbent_sha": incumbent_sha,
        "composite_p95_ms": incumbent_obs.get("composite_p95_ms"),
        "billing_batch_ms": incumbent_obs.get("billing_batch_ms"),
        "export_invoices_ms": incumbent_obs.get("export_invoices_ms"),
        "cold_startup_ms": incumbent_obs.get("cold_startup_ms"),
        "cold_rebuild_ms": incumbent_obs.get("cold_rebuild_ms"),
        "peak_rss_mb": incumbent_obs.get("peak_rss_mb"),
        "total_jsonl_mb": incumbent_obs.get("total_jsonl_mb"),
        "rps": incumbent_obs.get("rps"),
        "slo_met": incumbent_obs["slo_met"],
        "parity_ok": incumbent_obs["parity_ok"],
        "eventlog_only_ok": incumbent_obs["eventlog_only_ok"],
        "cold_rebuild_ok": incumbent_obs["cold_rebuild_ok"],
        "jsonl_grew_ok": incumbent_obs["jsonl_grew_ok"],
        "tests_ok": incumbent_obs["tests_ok"],
        "failing_slos": incumbent_obs.get("failing_slos") or [],
    })

    al.install_propose(self_home, {}, summary=f"{tier}: veldt-events baseline impasse")
    with al.EmbodySubprocess(self_home, restart_per_turn=True) as body:
        body.tick(_obs_for_embody(incumbent_obs, phase="baseline"))
    last_ev = al.last_embody_event(self_home)

    already_passed = _is_fully_passing(incumbent_obs)
    state: dict[str, Any] = {
        "tier": tier,
        "status": "passed" if already_passed else "running",
        "wakes": 0,
        "promoted": 0,
        "rolled_back": 0,
        "no_change": 0,
        "baseline_p95_ms": incumbent_obs.get("composite_p95_ms"),
        "final_p95_ms": incumbent_obs.get("composite_p95_ms"),
        "incumbent_sha": incumbent_sha,
        "incumbent_obs": incumbent_obs,
        "last_wake_reason": ((last_ev or {}).get("payload") or {}).get("wake") or "empty",
    }

    wake_brief_path = None
    if already_passed:
        al.self_hear(self_home, "veldt.tier", {
            "tier": tier,
            "status": "passed",
            "reason": "incumbent already met all veldt-events SLOs, guards, parity, and tests",
            "incumbent_sha": incumbent_sha,
            "composite_p95_ms": incumbent_obs.get("composite_p95_ms"),
        })
    else:
        bp = _write_wake_brief(
            args, self_home, tier, 1, state["last_wake_reason"], incumbent_sha, incumbent_obs
        )
        wake_brief_path = str(bp)
        al.self_hear(self_home, "veldt.mind_wake", {
            "tier": tier,
            "subject": subject,
            "wake_index": 1,
            "wake_reason": state["last_wake_reason"],
            "mind": MIND_NAME,
            "incumbent_sha": incumbent_sha,
            "prompt_path": wake_brief_path,
        })

    _save_state(args.run_dir, tier, state)
    print(json.dumps({
        "tier": tier,
        "already_passed": already_passed,
        "incumbent_sha": incumbent_sha,
        "baseline_p95_ms": incumbent_obs.get("composite_p95_ms"),
        "cold_startup_ms": incumbent_obs.get("cold_startup_ms"),
        "cold_rebuild_ms": incumbent_obs.get("cold_rebuild_ms"),
        "peak_rss_mb": incumbent_obs.get("peak_rss_mb"),
        "rps": incumbent_obs.get("rps"),
        "eventlog_only_ok": incumbent_obs.get("eventlog_only_ok"),
        "cold_rebuild_ok": incumbent_obs.get("cold_rebuild_ok"),
        "jsonl_grew_ok": incumbent_obs.get("jsonl_grew_ok"),
        "failing_slos": incumbent_obs.get("failing_slos") or [],
        "violations": incumbent_obs.get("violations") or [],
        "wake_brief_path": wake_brief_path,
    }, indent=2))
    return 0


def cmd_settle_wake(args: argparse.Namespace) -> int:
    self_home = args.run_dir / "self"
    tier = args.tier
    wake_idx = args.wake
    tier_dir = args.run_dir / f"tier-{tier}"
    state = _load_state(args.run_dir, tier)
    incumbent_sha = state["incumbent_sha"]
    incumbent_obs = state["incumbent_obs"]
    subject = f"veldt-events:{tier}"
    state["wakes"] += 1

    claim = al.read_and_remove_claim(args.target_app)
    claim_summary = str(claim.get("summary") or claim.get("hypothesis") or "")[:160]

    if not events_git_has_changes(args.target_app):
        state["no_change"] += 1
        al.self_hear(self_home, "veldt.revision", {
            "tier": tier,
            "wake_index": wake_idx,
            "mind": MIND_NAME,
            "candidate_sha": None,
            "short_sha": "-",
            "incumbent_sha": incumbent_sha,
            "outcome": "no_change",
            "before_p95_ms": incumbent_obs.get("composite_p95_ms"),
            "after_p95_ms": incumbent_obs.get("composite_p95_ms"),
            "claim": claim,
            "claim_summary": claim_summary,
            "reason": "mind returned with no working-tree changes",
        })
        next_bp = None
        if wake_idx < args.max_wakes_per_tier:
            bp = _write_wake_brief(
                args, self_home, tier, wake_idx + 1, "empty", incumbent_sha, incumbent_obs
            )
            next_bp = str(bp)
        else:
            state["status"] = "exhausted"
            al.self_hear(self_home, "veldt.tier", {
                "tier": tier,
                "status": "exhausted",
                "incumbent_sha": incumbent_sha,
                "composite_p95_ms": incumbent_obs.get("composite_p95_ms"),
                "wakes": state["wakes"],
            })
        _save_state(args.run_dir, tier, state)
        print(json.dumps({
            "outcome": "no_change",
            "slo_met": False,
            "next_wake_brief_path": next_bp,
            "reason": "no working-tree changes",
        }, indent=2))
        return 0

    commit_msg = f"embody({tier}/events-wake-{wake_idx}): {claim_summary or 'event-log optimization'}"
    candidate_sha, short_sha, diff_stat = events_git_commit_candidate(args.target_app, commit_msg)

    al.install_propose(
        self_home,
        al.make_revision_policy(short_sha, summary=claim_summary),
        summary=f"{tier}: bet rev_{short_sha}",
    )
    with al.EmbodySubprocess(self_home, restart_per_turn=True) as body:
        body.tick(_obs_for_embody(incumbent_obs, phase="pre_eval"))

    before_p95 = incumbent_obs.get("composite_p95_ms")
    build_ok, tests_ok, bt_note = events_build_and_test(args.target_app)
    if build_ok and tests_ok:
        candidate_obs = _eval_tier(args, tier, tier_dir / f"wake-{wake_idx}-{short_sha}.json")
        candidate_obs["build_ok"] = True
        candidate_obs["tests_ok"] = True
    else:
        candidate_obs = normalize_events_obs({
            "subject": subject,
            "tier": tier,
            "slo_met": False,
            "parity_ok": False,
            "tests_ok": tests_ok,
            "build_ok": build_ok,
            "error_count": 1,
            "composite_p95_ms": before_p95,
            "failing_slos": incumbent_obs.get("failing_slos") or [],
            "violations": [bt_note[:500]],
            "build_test_note": bt_note,
        }, tier=tier)

    after_p95 = candidate_obs.get("composite_p95_ms")
    if not (build_ok and tests_ok):
        promote, reason = False, bt_note[:240]
    elif not candidate_obs.get("eventlog_only_ok", False):
        promote, reason = False, "static eventlog-only guard failed"
    elif not candidate_obs.get("jsonl_grew_ok", False):
        promote, reason = False, "jsonl durability growth check failed"
    elif not candidate_obs.get("cold_rebuild_ok", False):
        promote, reason = False, "cold rebuild after cache wipe failed"
    elif (
        candidate_obs.get("build_ok", False)
        and candidate_obs.get("tests_ok", False)
        and candidate_obs.get("parity_ok", False)
        and int(candidate_obs.get("error_count", 0)) == 0
        and (
            not incumbent_obs.get("parity_ok", False)
            or not isinstance(incumbent_obs.get("composite_p95_ms"), (int, float))
            or incumbent_obs.get("composite_p95_ms", 0) <= 0
        )
    ):
        promote, reason = True, f"first parity-passing candidate (composite_p95={candidate_obs.get('composite_p95_ms')}ms)"
    else:
        promote, reason = al.should_promote(
            incumbent_obs, candidate_obs, min_gain=args.promote_min_gain
        )

    al.install_propose(self_home, {}, summary=f"{tier}: settle rev_{short_sha} (impasse if failing)")
    with al.EmbodySubprocess(self_home, restart_per_turn=True) as body:
        body.tick(_obs_for_embody(candidate_obs, phase="post_eval"))
    last_ev = al.last_embody_event(self_home)
    wake_reason = ((last_ev or {}).get("payload") or {}).get("wake") or "miss"

    outcome = "promoted" if promote else "rolled_back"
    rev_payload: dict[str, Any] = {
        "tier": tier,
        "wake_index": wake_idx,
        "mind": MIND_NAME,
        "candidate_sha": candidate_sha,
        "short_sha": short_sha,
        "incumbent_sha": candidate_sha if promote else incumbent_sha,
        "outcome": outcome,
        "before_p95_ms": before_p95,
        "after_p95_ms": after_p95,
        "rps": candidate_obs.get("rps"),
        "billing_batch_ms": candidate_obs.get("billing_batch_ms"),
        "export_invoices_ms": candidate_obs.get("export_invoices_ms"),
        "cold_startup_ms": candidate_obs.get("cold_startup_ms"),
        "cold_rebuild_ms": candidate_obs.get("cold_rebuild_ms"),
        "peak_rss_mb": candidate_obs.get("peak_rss_mb"),
        "total_jsonl_mb": candidate_obs.get("total_jsonl_mb"),
        "slo_met": candidate_obs["slo_met"],
        "parity_ok": candidate_obs["parity_ok"],
        "eventlog_only_ok": candidate_obs["eventlog_only_ok"],
        "cold_rebuild_ok": candidate_obs["cold_rebuild_ok"],
        "jsonl_grew_ok": candidate_obs["jsonl_grew_ok"],
        "tests_ok": candidate_obs["tests_ok"],
        "build_ok": candidate_obs["build_ok"],
        "failing_slos": candidate_obs.get("failing_slos") or [],
        "violations": candidate_obs.get("violations") or [],
        "claim": claim,
        "claim_summary": claim_summary,
        "diff_stat": diff_stat,
        "reason": reason,
    }

    if promote:
        state["incumbent_sha"] = candidate_sha
        state["incumbent_obs"] = candidate_obs
        state["promoted"] += 1
        state["final_p95_ms"] = after_p95
    else:
        failed_ref = events_git_rollback(args.target_app, incumbent_sha, candidate_sha, short_sha)
        events_build_and_test(args.target_app)
        rev_payload["failed_ref"] = failed_ref
        state["rolled_back"] += 1

    al.self_hear(self_home, "veldt.revision", rev_payload)
    state["last_wake_reason"] = wake_reason

    done_passing = promote and _is_fully_passing(candidate_obs)
    next_bp = None
    if done_passing:
        state["status"] = "passed"
        al.self_hear(self_home, "veldt.tier", {
            "tier": tier,
            "status": "passed",
            "incumbent_sha": state["incumbent_sha"],
            "composite_p95_ms": state["final_p95_ms"],
            "wakes": state["wakes"],
        })
    elif wake_idx < args.max_wakes_per_tier:
        bp = _write_wake_brief(
            args,
            self_home,
            tier,
            wake_idx + 1,
            wake_reason,
            state["incumbent_sha"],
            state["incumbent_obs"],
        )
        next_bp = str(bp)
        al.self_hear(self_home, "veldt.mind_wake", {
            "tier": tier,
            "subject": subject,
            "wake_index": wake_idx + 1,
            "wake_reason": wake_reason,
            "mind": MIND_NAME,
            "incumbent_sha": state["incumbent_sha"],
            "prompt_path": next_bp,
        })
    else:
        state["status"] = "exhausted"
        al.self_hear(self_home, "veldt.tier", {
            "tier": tier,
            "status": "exhausted",
            "incumbent_sha": state["incumbent_sha"],
            "composite_p95_ms": state["final_p95_ms"],
            "wakes": state["wakes"],
        })

    _save_state(args.run_dir, tier, state)
    print(json.dumps({
        "tier": tier,
        "wake": wake_idx,
        "short_sha": short_sha,
        "outcome": outcome,
        "reason": reason,
        "before_p95_ms": before_p95,
        "after_p95_ms": after_p95,
        "rps": candidate_obs.get("rps"),
        "billing_batch_ms": candidate_obs.get("billing_batch_ms"),
        "export_invoices_ms": candidate_obs.get("export_invoices_ms"),
        "cold_startup_ms": candidate_obs.get("cold_startup_ms"),
        "cold_rebuild_ms": candidate_obs.get("cold_rebuild_ms"),
        "peak_rss_mb": candidate_obs.get("peak_rss_mb"),
        "endpoints_p95": {
            k: v.get("p95_ms") for k, v in (candidate_obs.get("endpoints") or {}).items()
        },
        "slo_met": done_passing,
        "parity_ok": candidate_obs["parity_ok"],
        "eventlog_only_ok": candidate_obs["eventlog_only_ok"],
        "cold_rebuild_ok": candidate_obs["cold_rebuild_ok"],
        "jsonl_grew_ok": candidate_obs["jsonl_grew_ok"],
        "failing_slos": candidate_obs.get("failing_slos") or [],
        "violations": candidate_obs.get("violations") or [],
        "incumbent_sha": state["incumbent_sha"],
        "next_wake_brief_path": next_bp,
    }, indent=2))
    return 0


def cmd_finalize(args: argparse.Namespace) -> int:
    self_home = args.run_dir / "self"
    tiers = [t.strip() for t in args.tiers.split(",") if t.strip()]
    summaries: list[dict[str, Any]] = []
    for t in tiers:
        p = _state_path(args.run_dir, t)
        if p.exists():
            st = json.loads(p.read_text(encoding="utf-8"))
            st.pop("incumbent_obs", None)
            summaries.append(st)
    proof = al.cold_restart_proof(self_home, receipt_path=args.run_dir / "cold_restart_proof.json")
    init_meta: dict[str, Any] = {}
    marker = args.run_dir / ".initialized"
    if marker.exists():
        init_meta = json.loads(marker.read_text(encoding="utf-8"))
    report = {
        "run_dir": str(args.run_dir.resolve()),
        "self_home": str(self_home.resolve()),
        "mind": f"{MIND_NAME} (100% Gemini event-log-only)",
        "profile": args.profile,
        "inherited_peer_revisions": init_meta.get("inherited_peer_revisions", 0),
        "tiers": summaries,
        "cold_restart_proof": proof,
    }
    (args.run_dir / "summary.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))
    return 0


def main() -> int:
    p = argparse.ArgumentParser(
        description="Embodied Gemini driver for veldt-events (event-log-only)."
    )
    sub = p.add_subparsers(dest="cmd", required=True)

    def add_common(sp: argparse.ArgumentParser) -> None:
        sp.add_argument("--data-dir", type=Path, default=DEFAULT_DATA_DIR)
        sp.add_argument("--target-app", type=Path, required=True)
        sp.add_argument("--oracle-dir", type=Path, default=DEFAULT_ORACLE_DIR)
        sp.add_argument("--eval-script", type=Path, default=DEFAULT_EVAL_SCRIPT)
        sp.add_argument("--run-dir", type=Path, required=True)
        sp.add_argument("--profile", choices=["standard", "hyper"], default="hyper")
        sp.add_argument("--concurrency", type=int, default=24)
        sp.add_argument("--duration-s", type=float, default=10.0)
        sp.add_argument("--http-timeout-s", type=float, default=60.0)
        sp.add_argument("--startup-timeout-s", type=float, default=180.0)
        sp.add_argument("--max-wakes-per-tier", type=int, default=4)
        sp.add_argument("--promote-min-gain", type=float, default=0.05)
        sp.add_argument("--bench-lock", type=Path, default=None)
        sp.add_argument("--mandate-file", type=Path, default=None)
        sp.add_argument("--peer-context-file", type=Path, default=None)
        sp.add_argument("--inherit-self-homes", default="")

    sp_prep = sub.add_parser("prepare-tier")
    add_common(sp_prep)
    sp_prep.add_argument("--tier", choices=["1y", "5y", "10y", "10gb"], required=True)

    sp_settle = sub.add_parser("settle-wake")
    add_common(sp_settle)
    sp_settle.add_argument("--tier", choices=["1y", "5y", "10y", "10gb"], required=True)
    sp_settle.add_argument("--wake", type=int, required=True)

    sp_fin = sub.add_parser("finalize")
    add_common(sp_fin)
    sp_fin.add_argument("--tiers", default="1y,5y,10y,10gb")

    args = p.parse_args()
    if args.cmd == "prepare-tier":
        return cmd_prepare_tier(args)
    if args.cmd == "settle-wake":
        return cmd_settle_wake(args)
    if args.cmd == "finalize":
        return cmd_finalize(args)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
