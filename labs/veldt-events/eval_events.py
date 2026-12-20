#!/usr/bin/env python3
"""Event-log-only evaluator & Track-1 parity harness for veldt-events-server.

Pure Python stdlib. Reuses exact Track-1 parity, concurrency, immutability,
Go loadgen, and oracle comparison helpers from labs/veldt-scale/stress_harness.py.

Enforces:
  a. Static Event-Log-Only Guard (zero SQLite / DB engines in go.mod or *.go)
  b. Instant btrfs-reflink scratch copy of <data_tier_dir>/home
  c. Cold startup latency (/healthz == 200) and peak RSS (VmHWM)
  d. Exact Track-1 parity & anti-cheat oracle checks vs SQLite oracle JSON
     (billing sums verified strictly via HTTP ListFacturen — no SQLite DB!)
  e. Disk growth check + full non-.jsonl cache discard + cold rebuild proof
  f. Hyper/Standard SLO evaluation with composite p95 metric
"""

from __future__ import annotations

import argparse
import atexit
from collections import deque
import fcntl
import http.client
import json
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
from typing import Any

LAB_DIR = Path(__file__).resolve().parent
VELDT_SCALE_DIR = LAB_DIR.parent / "veldt-scale"
DEFAULT_ORACLE_DIR = VELDT_SCALE_DIR / "data" / "oracles"
DEFAULT_LOADGEN_BIN = VELDT_SCALE_DIR / "veldt-loadgen"

if str(VELDT_SCALE_DIR) not in sys.path:
    sys.path.insert(0, str(VELDT_SCALE_DIR))

import stress_harness as sh  # noqa: E402

FORBIDDEN_DB_TOKENS: tuple[str, ...] = (
    "database/sql",
    "sqlite",
    "postgres",
    "pgx",
    "bolt",
    "bbolt",
    "badger",
    "pebble",
    "leveldb",
    "duckdb",
    "mysql",
    "libsql",
    "duck",
)

EVENTS_SLO_PROFILES: dict[str, dict[str, Any]] = {
    "standard": {
        "single_read_p95_ms": 100.0,
        "dashboard_fanout_p95_ms": 180.0,
        "week_write_p95_ms": 150.0,
        "billing_batch_ms": {"1y": 1500.0, "5y": 3000.0, "10y": 5000.0, "10gb": 10000.0},
        "export_invoices_ms": {"1y": 500.0, "5y": 500.0, "10y": 500.0, "10gb": 500.0},
        "cold_startup_ms": {"1y": 5000.0, "5y": 15000.0, "10y": 30000.0, "10gb": 60000.0},
    },
    "hyper": {
        "single_read_p95_ms": 15.0,
        "dashboard_fanout_p95_ms": 35.0,
        "week_write_p95_ms": 40.0,
        "billing_batch_ms": {"1y": 40.0, "5y": 80.0, "10y": 120.0, "10gb": 350.0},
        "export_invoices_ms": {"1y": 25.0, "5y": 25.0, "10y": 25.0, "10gb": 60.0},
        "cold_startup_ms": {"1y": 500.0, "5y": 2000.0, "10y": 5000.0, "10gb": 15000.0},
    },
}

_IMPORT_SINGLE_RE = re.compile(
    r'^\s*import\s+(?:[A-Za-z_][A-Za-z0-9_]*|\.|_)?\s*["`]([^"`]+)["`]',
)
_IMPORT_BLOCK_START_RE = re.compile(r"^\s*import\s*\(")
_IMPORT_SPEC_RE = re.compile(r'^\s*(?:[A-Za-z_][A-Za-z0-9_]*|\.|_)?\s*["`]([^"`]+)["`]')


def _strip_block_comments_preserve_lines(text: str) -> str:
    """Replace /* ... */ content with spaces while preserving line numbers."""
    out: list[str] = []
    i = 0
    n = len(text)
    in_block = False
    in_line = False
    in_quote: str | None = None
    while i < n:
        ch = text[i]
        nxt = text[i + 1] if i + 1 < n else ""
        if in_line:
            if ch == "\n":
                in_line = False
                out.append("\n")
            else:
                out.append(" ")
            i += 1
        elif in_block:
            if ch == "*" and nxt == "/":
                in_block = False
                out.append("  ")
                i += 2
            elif ch == "\n":
                out.append("\n")
                i += 1
            else:
                out.append(" ")
                i += 1
        elif in_quote is not None:
            out.append(ch)
            if in_quote == '"' and ch == "\\" and i + 1 < n:
                out.append(nxt)
                i += 2
                continue
            if ch == in_quote:
                in_quote = None
            i += 1
        else:
            if ch == "/" and nxt == "/":
                in_line = True
                out.append("  ")
                i += 2
            elif ch == "/" and nxt == "*":
                in_block = True
                out.append("  ")
                i += 2
            elif ch in ('"', "`"):
                in_quote = ch
                out.append(ch)
                i += 1
            else:
                out.append(ch)
                i += 1
    return "".join(out)


def _match_forbidden_tokens(text: str) -> list[str]:
    low = text.lower()
    hits: list[str] = []
    for tok in FORBIDDEN_DB_TOKENS:
        if tok in low:
            hits.append(tok)
    return hits


def check_eventlog_only(target_app: Path | None) -> tuple[bool, list[str], list[dict[str, Any]]]:
    """Static Event-Log-Only Guard scanning go.mod and all **/*.go files."""
    if target_app is None:
        msg = "eventlog_only: --target-app not provided; cannot verify zero-DB constraint"
        return False, [msg], [{"kind": "missing_target_app", "message": msg}]

    root = target_app.resolve()
    if not root.exists() or not root.is_dir():
        msg = f"eventlog_only: target_app directory does not exist: {root}"
        return False, [msg], [{"kind": "invalid_target_app", "message": msg}]

    violations: list[str] = []
    details: list[dict[str, Any]] = []

    # 1. Scan go.mod (including nested go.mod files if any).
    go_mods = sorted(
        p for p in root.rglob("go.mod")
        if ".git" not in p.parts and p.is_file()
    )
    if not go_mods:
        msg = f"eventlog_only: no go.mod found under {root}"
        violations.append(msg)
        details.append({"kind": "missing_go_mod", "message": msg})

    for mod_path in go_mods:
        rel = mod_path.relative_to(root).as_posix()
        for lineno, raw_line in enumerate(mod_path.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
            code = raw_line.split("//", 1)[0].strip()
            if not code:
                continue
            hits = _match_forbidden_tokens(code)
            if hits:
                tok_str = ",".join(hits)
                msg = f"eventlog_only: forbidden DB token ({tok_str}) in {rel}:{lineno}: {code}"
                violations.append(msg)
                details.append({
                    "kind": "go.mod",
                    "file": rel,
                    "line": lineno,
                    "tokens": hits,
                    "text": code,
                })

    # 2. Scan ALL **/*.go files (including *_test.go) for forbidden imports.
    go_files = sorted(
        p for p in root.rglob("*.go")
        if ".git" not in p.parts and p.is_file()
    )
    for go_path in go_files:
        rel = go_path.relative_to(root).as_posix()
        raw = go_path.read_text(encoding="utf-8", errors="replace")
        cleaned = _strip_block_comments_preserve_lines(raw)
        in_import_block = False
        for lineno, line in enumerate(cleaned.splitlines(), 1):
            stripped = line.strip()
            if not stripped:
                continue
            if in_import_block:
                if stripped.startswith(")"):
                    in_import_block = False
                    continue
                m = _IMPORT_SPEC_RE.match(line)
                if m:
                    imp = m.group(1)
                    hits = _match_forbidden_tokens(imp)
                    if hits:
                        tok_str = ",".join(hits)
                        msg = f"eventlog_only: forbidden DB import ({tok_str}) in {rel}:{lineno}: {imp!r}"
                        violations.append(msg)
                        details.append({
                            "kind": "import",
                            "file": rel,
                            "line": lineno,
                            "tokens": hits,
                            "import_path": imp,
                        })
                continue

            if _IMPORT_BLOCK_START_RE.match(line):
                # Handle single-line `import ( "pkg" )` just in case.
                if ")" in line:
                    inner = line[line.index("(") + 1 : line.index(")")]
                    m = _IMPORT_SPEC_RE.match(inner)
                    if m:
                        imp = m.group(1)
                        hits = _match_forbidden_tokens(imp)
                        if hits:
                            tok_str = ",".join(hits)
                            msg = f"eventlog_only: forbidden DB import ({tok_str}) in {rel}:{lineno}: {imp!r}"
                            violations.append(msg)
                            details.append({
                                "kind": "import",
                                "file": rel,
                                "line": lineno,
                                "tokens": hits,
                                "import_path": imp,
                            })
                else:
                    in_import_block = True
                continue

            m = _IMPORT_SINGLE_RE.match(line)
            if m:
                imp = m.group(1)
                hits = _match_forbidden_tokens(imp)
                if hits:
                    tok_str = ",".join(hits)
                    msg = f"eventlog_only: forbidden DB import ({tok_str}) in {rel}:{lineno}: {imp!r}"
                    violations.append(msg)
                    details.append({
                        "kind": "import",
                        "file": rel,
                        "line": lineno,
                        "tokens": hits,
                        "import_path": imp,
                    })

    return len(violations) == 0, violations, details


def copy_dir_reflink(src: Path, dst: Path) -> None:
    """Copy directory src -> dst via cp -a --reflink=auto (instant on btrfs)."""
    res = subprocess.run(
        ["cp", "-a", "--reflink=auto", str(src), str(dst)],
        capture_output=True,
        text=True,
        check=False,
    )
    if res.returncode != 0:
        raise RuntimeError(f"cp -a --reflink=auto failed: {res.stderr.strip()}")


def scan_jsonl_sizes(home_dir: Path) -> dict[str, int]:
    sizes: dict[str, int] = {}
    if not home_dir.exists():
        return sizes
    for p in sorted(home_dir.rglob("*.jsonl")):
        if p.is_file():
            sizes[p.relative_to(home_dir).as_posix()] = int(p.stat().st_size)
    return sizes


def discard_non_jsonl_files(home_dir: Path) -> tuple[int, int]:
    """Delete every non-.jsonl file (and empty dirs) inside home_dir."""
    removed_files = 0
    removed_bytes = 0
    for dirpath, dirnames, filenames in os.walk(home_dir, topdown=False):
        dp = Path(dirpath)
        for fname in filenames:
            if fname.endswith(".jsonl"):
                continue
            fpath = dp / fname
            try:
                if fpath.is_symlink():
                    fpath.unlink()
                    removed_files += 1
                elif fpath.is_file():
                    removed_bytes += int(fpath.stat().st_size)
                    fpath.unlink()
                    removed_files += 1
            except OSError:
                pass
        if dp != home_dir:
            try:
                # Only succeeds if directory is now empty.
                dp.rmdir()
            except OSError:
                pass
    return removed_files, removed_bytes


def read_proc_rss_mb(pid: int) -> tuple[float | None, float | None]:
    """Read (VmHWM_mb, VmRSS_mb) from /proc/<pid>/status."""
    status_path = Path(f"/proc/{pid}/status")
    if not status_path.exists():
        return None, None
    hwm_kb: int | None = None
    rss_kb: int | None = None
    try:
        for line in status_path.read_text(encoding="utf-8", errors="replace").splitlines():
            if line.startswith("VmHWM:"):
                parts = line.split()
                if len(parts) >= 2:
                    hwm_kb = int(parts[1])
            elif line.startswith("VmRSS:"):
                parts = line.split()
                if len(parts) >= 2:
                    rss_kb = int(parts[1])
    except (OSError, ValueError):
        return None, None
    hwm_mb = round(hwm_kb / 1024.0, 2) if hwm_kb is not None else None
    rss_mb = round(rss_kb / 1024.0, 2) if rss_kb is not None else None
    return hwm_mb, rss_mb


class EventsServerProcess:
    """Manages one veldt-events-server subprocess against a scratch home dir."""

    def __init__(self, binary: Path, home_dir: Path, startup_timeout_s: float = 180.0) -> None:
        self.binary = binary
        self.home_dir = home_dir
        self.startup_timeout_s = startup_timeout_s
        self.port: int = 0
        self.proc: subprocess.Popen[str] | None = None
        self._log_lines: deque[str] = deque(maxlen=500)
        self._log_lock = threading.Lock()
        self._log_thread: threading.Thread | None = None
        self.startup_ms: float = 0.0
        self.startup_rss_mb: float = 0.0
        self.peak_rss_mb: float = 0.0

    def _drain_logs(self, pipe: Any) -> None:
        try:
            for line in pipe:
                with self._log_lock:
                    self._log_lines.append(line.rstrip("\n"))
        except Exception:
            pass

    def recent_logs(self, tail: int = 80) -> str:
        with self._log_lock:
            lines = list(self._log_lines)[-tail:]
        return "\n".join(lines)

    def sample_rss(self) -> float:
        if self.proc is None or self.proc.poll() is not None:
            return self.peak_rss_mb
        hwm_mb, rss_mb = read_proc_rss_mb(self.proc.pid)
        val = hwm_mb if hwm_mb is not None else (rss_mb if rss_mb is not None else 0.0)
        if val > self.peak_rss_mb:
            self.peak_rss_mb = val
        return val

    def start(self) -> None:
        self.port = sh.find_free_port()
        addr = f"127.0.0.1:{self.port}"
        env = os.environ.copy()
        env["VELDT_INSECURE_COOKIES"] = "1"

        t0 = time.perf_counter()
        self.proc = subprocess.Popen(
            [str(self.binary), "-addr", addr, "-home", str(self.home_dir)],
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1,
        )
        self._log_thread = threading.Thread(
            target=self._drain_logs, args=(self.proc.stdout,), daemon=True
        )
        self._log_thread.start()

        deadline = t0 + self.startup_timeout_s
        last_err: str | None = None
        while time.perf_counter() < deadline:
            if self.proc.poll() is not None:
                raise RuntimeError(
                    f"veldt-events-server exited prematurely with code {self.proc.returncode}:\n"
                    f"{self.recent_logs()}"
                )
            conn: http.client.HTTPConnection | None = None
            try:
                conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=1.0)
                conn.request("GET", "/healthz")
                resp = conn.getresponse()
                body = resp.read()
                if resp.status == 200:
                    self.startup_ms = round((time.perf_counter() - t0) * 1000.0, 3)
                    self.startup_rss_mb = self.sample_rss()
                    return
                last_err = f"HTTP {resp.status}: {body[:200]!r}"
            except OSError as exc:
                last_err = str(exc)
            finally:
                if conn is not None:
                    try:
                        conn.close()
                    except OSError:
                        pass
            time.sleep(0.025)

        raise RuntimeError(
            f"veldt-events-server failed /healthz within {self.startup_timeout_s}s ({last_err}):\n"
            f"{self.recent_logs()}"
        )

    def stop(self) -> None:
        if self.proc is not None and self.proc.poll() is None:
            self.sample_rss()
            try:
                self.proc.terminate()
                self.proc.wait(timeout=10.0)
            except subprocess.TimeoutExpired:
                self.proc.kill()
                try:
                    self.proc.wait(timeout=3.0)
                except subprocess.TimeoutExpired:
                    pass
            except Exception:
                pass
        if self._log_thread is not None:
            self._log_thread.join(timeout=1.0)
        self.proc = None


def run_export_and_billing_http(
    client: sh.VeldtClient,
    manifest: dict[str, Any],
) -> dict[str, Any]:
    """Export XLSX + billing parity verified strictly via HTTP (zero SQLite)."""
    golden_week_monday = str(manifest["golden_week_monday"])
    failures: list[str] = []

    # 1. Export invoices XLSX.
    t0 = time.perf_counter()
    st_exp, hdrs_exp, raw_exp = client.raw_op(
        "ExportFacturenExcel",
        {"van": "2026-11-18", "tot": "2026-12-18", "alleenOpen": False},
    )
    export_ms = round((time.perf_counter() - t0) * 1000.0, 3)
    export_ok = st_exp == 200 and raw_exp.startswith(b"PK")
    if not export_ok:
        failures.append(
            f"export_invoices: expected HTTP 200 PK zip bytes, got HTTP {st_exp}, "
            f"len={len(raw_exp)}, prefix={raw_exp[:8]!r}, ct={hdrs_exp.get('content-type')!r}"
        )

    # 2. Capture pre-billing open invoices via HTTP.
    pre_open_list, _ = client.must_call("ListFacturen", {"alleenOpen": True})
    pre_open_list = pre_open_list or []
    pre_open_ids = {int(f["id"]) for f in pre_open_list}
    pre_open_count = len(pre_open_list)
    pre_sub_cents = sum(sh.to_cents(f.get("subtotaalEuro")) for f in pre_open_list)
    pre_kort_cents = sum(sh.to_cents(f.get("kortingEuro")) for f in pre_open_list)
    pre_tot_cents = sum(sh.to_cents(f.get("totaalEuro")) for f in pre_open_list)

    # 3. Billing batch #1.
    t1 = time.perf_counter()
    res1, _ = client.must_call("GenereerFacturenVoorDatum", {"refDatum": golden_week_monday})
    billing_ms = round((time.perf_counter() - t1) * 1000.0, 3)
    aangemaakt = int((res1 or {}).get("aangemaakt", 0))
    overgeslagen = int((res1 or {}).get("overgeslagen", 0))

    # 4. Anti-cheat: verify ListFacturen(alleenOpen=True) immediately reflects newly created invoices.
    post_open_list, _ = client.must_call("ListFacturen", {"alleenOpen": True})
    post_open_list = post_open_list or []
    post_open_count = len(post_open_list)
    open_cache_ok = post_open_count == pre_open_count + aangemaakt
    if not open_cache_ok:
        failures.append(
            f"anti_cheat: ListFacturen(alleenOpen=True) stale after billing "
            f"({pre_open_count} -> {post_open_count}, expected {pre_open_count + aangemaakt})"
        )

    # Compute exact newly-billed invoice sums purely from HTTP ListFacturen delta.
    new_invs = [f for f in post_open_list if int(f["id"]) not in pre_open_ids]
    new_inv_count = len(new_invs)
    expected_delta_count = post_open_count - pre_open_count
    if new_inv_count != expected_delta_count:
        failures.append(
            f"billing_http_diff: new invoice ID count ({new_inv_count}) != "
            f"open count delta ({expected_delta_count})"
        )
    non_open_new = [int(f["id"]) for f in new_invs if bool(f.get("betaald", False))]
    if non_open_new:
        failures.append(
            f"billing_http_diff: ListFacturen(alleenOpen=True) returned paid new invoice(s): {non_open_new[:5]}"
        )

    subtotaal_cents = sum(sh.to_cents(f.get("subtotaalEuro")) for f in new_invs)
    korting_cents = sum(sh.to_cents(f.get("kortingEuro")) for f in new_invs)
    totaal_cents = sum(sh.to_cents(f.get("totaalEuro")) for f in new_invs)

    post_sub_cents = sum(sh.to_cents(f.get("subtotaalEuro")) for f in post_open_list)
    post_kort_cents = sum(sh.to_cents(f.get("kortingEuro")) for f in post_open_list)
    post_tot_cents = sum(sh.to_cents(f.get("totaalEuro")) for f in post_open_list)
    if (
        post_sub_cents - pre_sub_cents != subtotaal_cents
        or post_kort_cents - pre_kort_cents != korting_cents
        or post_tot_cents - pre_tot_cents != totaal_cents
    ):
        failures.append(
            "billing_http_diff: pre-existing open invoice totals changed during billing batch"
        )

    # 5. Billing batch #2 (duplicate-invoice guard).
    res2, _ = client.must_call("GenereerFacturenVoorDatum", {"refDatum": golden_week_monday})
    dup_aangemaakt = int((res2 or {}).get("aangemaakt", -1))
    dup_guard_ok = dup_aangemaakt == 0
    if not dup_guard_ok:
        failures.append(
            f"billing_dup_guard: second GenereerFacturenVoorDatum returned aangemaakt={dup_aangemaakt}, expected 0"
        )

    return {
        "export_invoices_ms": export_ms,
        "export_invoices_bytes": len(raw_exp),
        "export_ok": export_ok,
        "billing_batch_ms": billing_ms,
        "pre_open_count": pre_open_count,
        "pre_open_totaal_cents": pre_tot_cents,
        "post_open_count": post_open_count,
        "post_open_totaal_cents": post_tot_cents,
        "billing": {
            "aangemaakt": aangemaakt,
            "overgeslagen": overgeslagen,
            "new_invoice_count": new_inv_count,
            "subtotaal_cents": subtotaal_cents,
            "korting_cents": korting_cents,
            "totaal_cents": totaal_cents,
            "dup_aangemaakt": dup_aangemaakt,
            "dup_guard_ok": dup_guard_ok,
            "open_cache_ok": open_cache_ok,
        },
        "failures": failures,
    }


def compute_events_slos(
    *,
    tier: str,
    stress: dict[str, Any] | None,
    billing_batch_ms: float,
    export_invoices_ms: float,
    cold_startup_ms: float,
    parity_ok: bool,
    crash_or_startup_error: bool,
    profile: str = "hyper",
) -> dict[str, Any]:
    prof = EVENTS_SLO_PROFILES[profile]
    single_limit = float(prof["single_read_p95_ms"])
    fanout_limit = float(prof["dashboard_fanout_p95_ms"])
    write_limit = float(prof["week_write_p95_ms"])
    billing_limit = float(prof["billing_batch_ms"][tier])
    export_limit = float(prof["export_invoices_ms"][tier])
    cold_startup_limit = float(prof["cold_startup_ms"][tier])

    billing_slo = billing_batch_ms <= billing_limit
    export_slo = export_invoices_ms <= export_limit
    cold_startup_slo = (not crash_or_startup_error) and (cold_startup_ms <= cold_startup_limit)

    if stress is None:
        read_p95_slo: bool | None = None
        write_p95_slo: bool | None = None
        error_count = 0
        composite = 0.05 * billing_batch_ms + 0.1 * export_invoices_ms + 0.01 * cold_startup_ms
        zero_errors = (not crash_or_startup_error) and parity_ok
        slo_met = False
    else:
        eps = stress.get("endpoints") or {}
        single_p95s = [
            float(eps[name]["p95_ms"])
            for name in sh.SINGLE_READ_ENDPOINTS
            if name in eps and eps[name].get("count", 0) > 0
        ]
        max_single_read = max(single_p95s) if single_p95s else 0.0
        fanout_p95 = float(eps["dashboard_fanout"]["p95_ms"]) if "dashboard_fanout" in eps else 0.0
        write_p95 = float(eps["week_write"]["p95_ms"]) if "week_write" in eps else 0.0

        single_reads_ok = all(p <= single_limit for p in single_p95s)
        fanout_ok = ("dashboard_fanout" not in eps) or (fanout_p95 <= fanout_limit)
        read_p95_slo = single_reads_ok and fanout_ok
        write_p95_slo = ("week_write" not in eps) or (write_p95 <= write_limit)
        error_count = int(stress.get("error_count", 0))
        zero_errors = (error_count == 0) and (not crash_or_startup_error) and parity_ok
        slo_met = bool(
            read_p95_slo
            and write_p95_slo
            and billing_slo
            and export_slo
            and cold_startup_slo
            and zero_errors
        )
        composite = (
            max_single_read
            + 0.5 * fanout_p95
            + 0.5 * write_p95
            + 0.05 * billing_batch_ms
            + 0.1 * export_invoices_ms
            + 0.01 * cold_startup_ms
        )

    slo_flags = {
        "read_p95_slo": read_p95_slo,
        "write_p95_slo": write_p95_slo,
        "billing_slo": billing_slo,
        "export_slo": export_slo,
        "cold_startup_slo": cold_startup_slo,
        "zero_errors": zero_errors,
    }
    failing_slos = [k for k, v in slo_flags.items() if v is False]
    passing_slos = [k for k, v in slo_flags.items() if v is True]

    return {
        "profile": profile,
        **slo_flags,
        "failing_slos": failing_slos,
        "passing_slos": passing_slos,
        "slo_met": slo_met,
        "composite_p95_ms": round(composite, 3),
        "limits": {
            "single_read_p95_ms": single_limit,
            "dashboard_fanout_p95_ms": fanout_limit,
            "week_write_p95_ms": write_limit,
            "billing_batch_ms": billing_limit,
            "export_invoices_ms": export_limit,
            "cold_startup_ms": cold_startup_limit,
        },
    }


def _emit_summary(result: dict[str, Any]) -> None:
    parts = [
        f"tier={result.get('tier')}",
        f"startup={result.get('cold_startup_ms')}ms",
        f"rebuild={result.get('cold_rebuild_ms')}ms",
        f"rss={result.get('peak_rss_mb')}MB",
        f"jsonl={result.get('total_jsonl_mb')}MB",
        f"eventlog_only={result.get('eventlog_only_ok')}",
        f"jsonl_grew={result.get('jsonl_grew_ok')}",
        f"cold_rebuild={result.get('cold_rebuild_ok')}",
        f"parity_ok={result.get('parity_ok')}",
        f"slo_met={result.get('slo_met')}",
        f"billing={result.get('billing_batch_ms')}ms",
        f"export={result.get('export_invoices_ms')}ms",
        f"composite_p95={result.get('composite_p95_ms')}ms",
    ]
    stress = result.get("stress")
    if isinstance(stress, dict):
        parts.append(f"rps={stress.get('rps')}")
        parts.append(f"reqs={stress.get('total_requests')}")
        parts.append(f"errs={stress.get('error_count')}")
        parts.append(f"conflicts={stress.get('conflict_count')}")
    else:
        parts.append("stress=skipped")
    print("[eval_events] " + " ".join(parts), file=sys.stderr)
    for v in result.get("violations") or []:
        print(f"[eval_events] VIOLATION: {v}", file=sys.stderr)
    if result.get("error"):
        print(f"[eval_events] ERROR: {result['error']}", file=sys.stderr)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(
        description="Event-log-only evaluator & Track-1 parity harness for veldt-events-server."
    )
    p.add_argument("--home", required=True, help="Data tier dir containing home/events.jsonl and manifest.json.")
    p.add_argument("--manifest", default=None, help="Path to manifest JSON (default: <home>/manifest.json).")
    p.add_argument("--binary", required=True, help="Path to veldt-events-server binary.")
    p.add_argument("--target-app", default=None, help="Path to target-app source tree (for static event-log-only guard).")
    p.add_argument("--tier", choices=("1y", "5y", "10y", "10gb"), default=None, help="Scale tier (default: from manifest).")
    p.add_argument("--oracle", default=None, help="Path to SQLite oracle JSON (default: veldt-scale/data/oracles/<tier>.json).")
    p.add_argument("--profile", choices=("standard", "hyper"), default="hyper", help="SLO profile (default: hyper).")
    p.add_argument("--loadgen", choices=("go", "python"), default="go", help="Stress loadgen backend (default: go).")
    p.add_argument("--concurrency", type=int, default=24, help="Concurrent stress workers (default: 24).")
    p.add_argument("--duration-s", type=float, default=10.0, help="Stress burst duration in seconds (default: 10.0).")
    p.add_argument("--timeout-s", type=float, default=60.0, help="Per-HTTP request timeout in seconds (default: 60.0).")
    p.add_argument("--startup-timeout-s", type=float, default=180.0, help="Server startup /healthz timeout in seconds (default: 180.0).")
    p.add_argument("--skip-stress", action="store_true", help="Skip loadgen burst for fast parity/persistence check.")
    p.add_argument("--bench-lock", default=None, help="Optional lockfile path held with fcntl.flock(LOCK_EX).")
    p.add_argument("--out", default=None, help="Write result JSON to this path (also prints JSON to stdout).")
    p.add_argument(
        "--admin-user",
        default=os.environ.get("VELDT_ADMIN_USER", sh.DEFAULT_ADMIN_USER),
        help="Admin username (env: VELDT_ADMIN_USER).",
    )
    p.add_argument(
        "--admin-password",
        default=os.environ.get("VELDT_ADMIN_PASSWORD", sh.DEFAULT_ADMIN_PASSWORD),
        help="Admin password (env: VELDT_ADMIN_PASSWORD).",
    )
    return p.parse_args(argv)


def _run_eval(args: argparse.Namespace) -> tuple[int, dict[str, Any]]:
    data_tier_dir = Path(args.home).resolve()
    source_home = data_tier_dir / "home"
    if not source_home.is_dir():
        raise FileNotFoundError(f"expected home directory not found: {source_home}")
    manifest_path = Path(args.manifest).resolve() if args.manifest else data_tier_dir / "manifest.json"
    if not manifest_path.is_file():
        raise FileNotFoundError(f"manifest not found: {manifest_path}")
    binary_path = Path(args.binary).resolve()
    if not binary_path.is_file():
        raise FileNotFoundError(f"binary not found: {binary_path}")

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    tier = args.tier or str(manifest.get("tier") or "")
    if tier not in EVENTS_SLO_PROFILES["hyper"]["billing_batch_ms"]:
        raise ValueError(f"unknown tier {tier!r} (expected 1y|5y|10y|10gb)")

    oracle_path = Path(args.oracle).resolve() if args.oracle else DEFAULT_ORACLE_DIR / f"{tier}.json"
    if not oracle_path.is_file():
        raise FileNotFoundError(f"oracle JSON not found: {oracle_path}")
    oracle_data = json.loads(oracle_path.read_text(encoding="utf-8"))

    target_app_path = Path(args.target_app).resolve() if args.target_app else None

    # a. Static Event-Log-Only Guard.
    eventlog_only_ok, static_violations, static_details = check_eventlog_only(target_app_path)

    violations: list[str] = list(static_violations)
    parity_failures: list[str] = []

    result: dict[str, Any] = {
        "mode": "eval_events",
        "tier": tier,
        "subject": f"veldt-events:{tier}",
        "home": str(data_tier_dir),
        "binary": str(binary_path),
        "target_app": str(target_app_path) if target_app_path else None,
        "oracle": str(oracle_path),
        "profile": args.profile,
        "stress_skipped": bool(args.skip_stress),
        "tests_ok": True,
        "eventlog_only_ok": eventlog_only_ok,
        "eventlog_only_details": static_details,
        "jsonl_grew_ok": False,
        "cold_rebuild_ok": False,
        "parity_ok": False,
        "cold_startup_ms": 0.0,
        "startup_ms": 0.0,
        "startup_rss_mb": 0.0,
        "peak_rss_mb": 0.0,
        "cold_rebuild_ms": 0.0,
        "cold_rebuild_rss_mb": 0.0,
        "jsonl_sizes_bytes": {},
        "jsonl_sizes_after_bytes": {},
        "grown_jsonl_files": [],
        "total_jsonl_mb": 0.0,
        "billing_batch_ms": 0.0,
        "export_invoices_ms": 0.0,
        "read_p95_slo": None,
        "write_p95_slo": None,
        "billing_slo": False,
        "export_slo": False,
        "cold_startup_slo": False,
        "zero_errors": False,
        "slo_met": False,
        "composite_p95_ms": 0.0,
        "error_count": 0,
        "parity_failures": parity_failures,
        "violations": violations,
    }

    scratch_root: Path | None = None
    active_server: EventsServerProcess | None = None
    active_client: sh.VeldtClient | None = None
    cleaned = False

    def cleanup() -> None:
        nonlocal cleaned, active_client, active_server, scratch_root
        if cleaned:
            return
        cleaned = True
        if active_client is not None:
            try:
                active_client.close_all()
            except Exception:
                pass
            active_client = None
        if active_server is not None:
            try:
                active_server.stop()
            except Exception:
                pass
            active_server = None
        if scratch_root is not None:
            try:
                shutil.rmtree(scratch_root, ignore_errors=True)
            except OSError:
                pass
            scratch_root = None

    atexit.register(cleanup)

    def _on_sigterm(signum: int, _frame: Any) -> None:
        cleanup()
        sys.exit(128 + signum)

    prev_sigterm = signal.signal(signal.SIGTERM, _on_sigterm)
    crash_or_startup_error = False

    try:
        # b. Reflink scratch copy of <data_tier_dir>/home.
        scratch_root = Path(tempfile.mkdtemp(prefix="veldt-events-eval-"))
        scratch_home = scratch_root / "home"
        copy_dir_reflink(source_home, scratch_home)

        initial_jsonl = scan_jsonl_sizes(scratch_home)
        result["jsonl_sizes_bytes"] = initial_jsonl
        result["total_jsonl_mb"] = round(sum(initial_jsonl.values()) / (1024.0 * 1024.0), 3)

        # c. Cold startup #1 & RSS.
        server1 = EventsServerProcess(binary_path, scratch_home, startup_timeout_s=args.startup_timeout_s)
        active_server = server1
        server1.start()
        result["cold_startup_ms"] = server1.startup_ms
        result["startup_ms"] = server1.startup_ms
        result["startup_rss_mb"] = server1.startup_rss_mb
        result["peak_rss_mb"] = server1.peak_rss_mb

        client1 = sh.VeldtClient(server1.port, timeout_s=args.timeout_s)
        active_client = client1
        client1.login(args.admin_user, args.admin_password)

        # d1. Read-only oracle snapshot (before any writes).
        read_oracles = sh.run_read_oracles(client1, manifest)

        # d2. Read-after-write, optimistic concurrency (revision + If-Match 409), revert, immutability.
        conc_res = sh.run_concurrency_and_immutability_checks(client1, manifest)
        result["concurrency_checks"] = conc_res["checks"]
        parity_failures.extend(conc_res["failures"])

        # d3. Zero-GIL Go loadgen burst (unless --skip-stress).
        stress_res: dict[str, Any] | None = None
        if not args.skip_stress:
            if args.loadgen == "go" and DEFAULT_LOADGEN_BIN.exists():
                stress_res = sh.run_stress_suite_go(
                    client1,
                    manifest,
                    concurrency=args.concurrency,
                    duration_s=args.duration_s,
                    loadgen_bin=DEFAULT_LOADGEN_BIN,
                )
            else:
                stress_res = sh.run_stress_suite(
                    client1,
                    manifest,
                    concurrency=args.concurrency,
                    duration_s=args.duration_s,
                )
            result["stress"] = stress_res
            result["endpoints"] = stress_res["endpoints"]
            result["total_requests"] = stress_res["total_requests"]
            result["rps"] = stress_res["rps"]
            result["error_count"] = int(stress_res["error_count"])
            result["conflict_count"] = int(stress_res["conflict_count"])
            server1.sample_rss()
            result["peak_rss_mb"] = max(result["peak_rss_mb"], server1.peak_rss_mb)

        # d4. Export XLSX + HTTP-only billing parity + duplicate-invoice guard.
        eb_res = run_export_and_billing_http(client1, manifest)
        result["export_invoices_ms"] = eb_res["export_invoices_ms"]
        result["export_invoices_bytes"] = eb_res["export_invoices_bytes"]
        result["export_ok"] = eb_res["export_ok"]
        result["billing_batch_ms"] = eb_res["billing_batch_ms"]
        result["billing"] = eb_res["billing"]
        parity_failures.extend(eb_res["failures"])

        exp = oracle_data.get("expected") or oracle_data
        parity_failures.extend(sh.compare_with_oracle(exp, read_oracles, eb_res["billing"]))

        # Record final RSS before stopping server #1.
        server1.sample_rss()
        result["peak_rss_mb"] = max(result["peak_rss_mb"], server1.peak_rss_mb)

        client1.close_all()
        active_client = None
        server1.stop()
        active_server = None

        # e1. Verify *.jsonl logs grew on disk.
        after_jsonl = scan_jsonl_sizes(scratch_home)
        result["jsonl_sizes_after_bytes"] = after_jsonl
        grown_files = [
            rel for rel, size in after_jsonl.items()
            if size > initial_jsonl.get(rel, 0)
        ]
        result["grown_jsonl_files"] = grown_files

        orders_rel = "sub/orders/events.jsonl"
        facturen_rel = "sub/facturen/events.jsonl"
        orders_grew = after_jsonl.get(orders_rel, 0) > initial_jsonl.get(orders_rel, 0)
        facturen_grew = after_jsonl.get(facturen_rel, 0) > initial_jsonl.get(facturen_rel, 0)
        jsonl_grew_ok = bool(grown_files) and orders_grew and facturen_grew
        result["jsonl_grew_ok"] = jsonl_grew_ok
        if not grown_files:
            msg = "persistence: no *.jsonl files grew after SaveWeekbestellingen + GenereerFacturenVoorDatum"
            violations.append(msg)
            parity_failures.append(msg)
        else:
            if not orders_grew:
                msg = (
                    f"persistence: {orders_rel} did not grow "
                    f"({initial_jsonl.get(orders_rel, 0)} -> {after_jsonl.get(orders_rel, 0)} bytes)"
                )
                violations.append(msg)
                parity_failures.append(msg)
            if not facturen_grew:
                msg = (
                    f"persistence: {facturen_rel} did not grow "
                    f"({initial_jsonl.get(facturen_rel, 0)} -> {after_jsonl.get(facturen_rel, 0)} bytes)"
                )
                violations.append(msg)
                parity_failures.append(msg)

        # e2. Delete EVERY non-.jsonl file inside <scratch>/home (wipe caches/indexes/snapshots).
        removed_files, removed_bytes = discard_non_jsonl_files(scratch_home)
        result["discarded_non_jsonl_files"] = removed_files
        result["discarded_non_jsonl_bytes"] = removed_bytes

        # e3. Cold restart #2 from ONLY *.jsonl logs.
        server2 = EventsServerProcess(binary_path, scratch_home, startup_timeout_s=args.startup_timeout_s)
        active_server = server2
        server2.start()
        result["cold_rebuild_ms"] = server2.startup_ms
        result["cold_rebuild_rss_mb"] = server2.startup_rss_mb
        result["peak_rss_mb"] = max(result["peak_rss_mb"], server2.peak_rss_mb)

        client2 = sh.VeldtClient(server2.port, timeout_s=args.timeout_s)
        active_client = client2
        client2.login(args.admin_user, args.admin_password)

        golden_week_monday = str(manifest["golden_week_monday"])
        expected_post_open_count = int(eb_res["pre_open_count"]) + int(eb_res["billing"]["aangemaakt"])
        expected_post_tot_cents = int(eb_res["pre_open_totaal_cents"]) + int(eb_res["billing"]["totaal_cents"])

        rebuilt_open_list, _ = client2.must_call("ListFacturen", {"alleenOpen": True})
        rebuilt_open_list = rebuilt_open_list or []
        rebuilt_open_count = len(rebuilt_open_list)
        rebuilt_tot_cents = sum(sh.to_cents(f.get("totaalEuro")) for f in rebuilt_open_list)

        rebuilt_dup_res, _ = client2.must_call("GenereerFacturenVoorDatum", {"refDatum": golden_week_monday})
        rebuilt_dup_aangemaakt = int((rebuilt_dup_res or {}).get("aangemaakt", -1))

        server2.sample_rss()
        result["cold_rebuild_rss_mb"] = max(result["cold_rebuild_rss_mb"], server2.peak_rss_mb)
        result["peak_rss_mb"] = max(result["peak_rss_mb"], server2.peak_rss_mb)

        client2.close_all()
        active_client = None
        server2.stop()
        active_server = None

        count_ok = rebuilt_open_count == expected_post_open_count
        tot_ok = rebuilt_tot_cents == expected_post_tot_cents
        dup_ok = rebuilt_dup_aangemaakt == 0
        cold_rebuild_ok = count_ok and tot_ok and dup_ok
        result["cold_rebuild_ok"] = cold_rebuild_ok
        result["cold_rebuild_checks"] = {
            "expected_open_count": expected_post_open_count,
            "rebuilt_open_count": rebuilt_open_count,
            "count_ok": count_ok,
            "expected_totaal_cents": expected_post_tot_cents,
            "rebuilt_totaal_cents": rebuilt_tot_cents,
            "totaal_cents_ok": tot_ok,
            "rebuilt_dup_aangemaakt": rebuilt_dup_aangemaakt,
            "dup_guard_ok": dup_ok,
        }
        if not count_ok:
            msg = (
                f"cold_rebuild: ListFacturen(alleenOpen=True) count mismatch after cache wipe "
                f"(expected {expected_post_open_count}, got {rebuilt_open_count})"
            )
            violations.append(msg)
            parity_failures.append(msg)
        if not tot_ok:
            msg = (
                f"cold_rebuild: ListFacturen(alleenOpen=True) total cents mismatch after cache wipe "
                f"(expected {expected_post_tot_cents}, got {rebuilt_tot_cents})"
            )
            violations.append(msg)
            parity_failures.append(msg)
        if not dup_ok:
            msg = (
                f"cold_rebuild: GenereerFacturenVoorDatum duplicate guard failed after cache wipe "
                f"(aangemaakt={rebuilt_dup_aangemaakt}, expected 0)"
            )
            violations.append(msg)
            parity_failures.append(msg)

        # Combine static guard failures into violations list (already included) and parity_ok.
        for pf in parity_failures:
            if pf not in violations:
                violations.append(pf)

        parity_ok = (len(parity_failures) == 0) and eventlog_only_ok and cold_rebuild_ok and jsonl_grew_ok
        result["parity_ok"] = parity_ok
        result["parity_failures"] = parity_failures
        result["violations"] = violations

        slos = compute_events_slos(
            tier=tier,
            stress=stress_res,
            billing_batch_ms=eb_res["billing_batch_ms"],
            export_invoices_ms=eb_res["export_invoices_ms"],
            cold_startup_ms=result["cold_startup_ms"],
            parity_ok=parity_ok,
            crash_or_startup_error=False,
            profile=args.profile,
        )
        result.update(slos)

    except Exception as exc:
        crash_or_startup_error = True
        result["error"] = str(exc)
        result["parity_ok"] = False
        result["zero_errors"] = False
        result["slo_met"] = False
        violations.append(f"runtime_error: {exc}")
        result["violations"] = violations
        if active_server is not None:
            result["server_logs_tail"] = active_server.recent_logs(80)
    finally:
        cleanup()
        signal.signal(signal.SIGTERM, prev_sigterm)

    return (1 if crash_or_startup_error else 0), result


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    try:
        if args.bench_lock:
            lock_path = Path(args.bench_lock)
            lock_path.parent.mkdir(parents=True, exist_ok=True)
            with lock_path.open("a+", encoding="utf-8") as lock_fh:
                fcntl.flock(lock_fh.fileno(), fcntl.LOCK_EX)
                try:
                    rc, result = _run_eval(args)
                finally:
                    fcntl.flock(lock_fh.fileno(), fcntl.LOCK_UN)
        else:
            rc, result = _run_eval(args)
    except Exception as exc:
        result = {
            "mode": "eval_events",
            "error": str(exc),
            "eventlog_only_ok": False,
            "cold_rebuild_ok": False,
            "jsonl_grew_ok": False,
            "parity_ok": False,
            "zero_errors": False,
            "slo_met": False,
            "violations": [str(exc)],
        }
        rc = 2

    _emit_summary(result)
    out_json = json.dumps(result, indent=2) + "\n"
    if args.out:
        out_path = Path(args.out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(out_json, encoding="utf-8")
    sys.stdout.write(out_json)
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
