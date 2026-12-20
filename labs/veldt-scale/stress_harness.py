#!/usr/bin/env python3
"""Website stress & Track-1 parity harness for veldt-server.

Pure Python stdlib, zero external dependencies.
Measures realistic multi-operator latency over persistent HTTP/1.1 keep-alive
connections against an isolated btrfs-reflink scratch copy of the database,
and verifies Track-1 functional, concurrency, immutability, export, and
billing parity invariants.
"""

from __future__ import annotations

import argparse
import atexit
import concurrent.futures
import http.client
import json
import math
import os
import random
import shutil
import signal
import socket
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import urllib.parse
from collections import deque
from pathlib import Path
from typing import Any

DEFAULT_ADMIN_USER = "admin"
DEFAULT_ADMIN_PASSWORD = "veldt-stress-admin-pass-2026"

SINGLE_READ_ENDPOINTS = [
    "weekstat",
    "open_invoices",
    "customer_search",
    "archive_search",
    "order_history",
    "kitchen_week",
    "route_day",
]

BILLING_SLO_MS = {
    "1y": 1500.0,
    "5y": 3000.0,
    "10y": 5000.0,
    "10gb": 10000.0,
}

READ_SINGLE_P95_LIMIT_MS = 100.0
DASHBOARD_FANOUT_P95_LIMIT_MS = 180.0
WEEK_WRITE_P95_LIMIT_MS = 150.0
EXPORT_INVOICES_LIMIT_MS = 500.0

SLO_PROFILES: dict[str, dict[str, Any]] = {
    "standard": {
        "single_read_p95_ms": 100.0,
        "dashboard_fanout_p95_ms": 180.0,
        "week_write_p95_ms": 150.0,
        "billing_batch_ms": {"1y": 1500.0, "5y": 3000.0, "10y": 5000.0, "10gb": 10000.0},
        "export_invoices_ms": {"1y": 500.0, "5y": 500.0, "10y": 500.0, "10gb": 500.0},
    },
    "hyper": {
        "single_read_p95_ms": 15.0,
        "dashboard_fanout_p95_ms": 35.0,
        "week_write_p95_ms": 40.0,
        "billing_batch_ms": {"1y": 40.0, "5y": 80.0, "10y": 120.0, "10gb": 350.0},
        "export_invoices_ms": {"1y": 25.0, "5y": 25.0, "10y": 25.0, "10gb": 60.0},
    },
}

CUSTOMER_SEARCH_TERMS = ["Bakker", "Jansen", "de Vries", "van Dijk", "Smit", ""]
ARCHIVE_SEARCH_TERMS = ["Jansen", "Bakker", "Peeters", "Visser"]

REQUEST_MIX: list[tuple[str, int]] = [
    ("dashboard_fanout", 15),
    ("weekstat", 15),
    ("open_invoices", 15),
    ("customer_search", 15),
    ("archive_search", 10),
    ("order_history", 10),
    ("kitchen_week", 5),
    ("route_day", 5),
    ("week_write", 10),
]

EXPLAIN_QUERIES: list[tuple[str, str, str]] = [
    (
        "open_invoices",
        "SELECT id, jaar_maand, klant_id, start_date, end_date, subtotaal_euro, korting_euro, totaal_euro, "
        "betaald, betaal_datum, betaalmethode, verstuurd_per_email "
        "FROM facturen WHERE betaald=0 ORDER BY end_date DESC, id DESC",
        "none",
    ),
    (
        "heeft_factuur",
        "SELECT 1 FROM facturen WHERE klant_id=? AND start_date=? AND end_date=? LIMIT 1",
        "heeft_factuur",
    ),
    (
        "datum_gefactureerd",
        "SELECT 1 FROM facturen WHERE klant_id=? AND ? BETWEEN start_date AND end_date LIMIT 1",
        "datum_gefactureerd",
    ),
    (
        "bestellingen_klant_range",
        "SELECT id, klant_id, datum, producttype_id, aantal, prijs_euro, box_terug, opmerking_keuken, opmerking_bezorger "
        "FROM bestellingen WHERE datum>=? AND datum<=? AND klant_id=? ORDER BY datum, id",
        "bestellingen_klant_range",
    ),
    (
        "bestellingen_range",
        "SELECT id, klant_id, datum, producttype_id, aantal, prijs_euro, box_terug, opmerking_keuken, opmerking_bezorger "
        "FROM bestellingen WHERE datum>=? AND datum<=?",
        "bestellingen_range",
    ),
    (
        "klanten_actief",
        "SELECT id, achternaam, voornaam FROM klanten WHERE actief=1 ORDER BY achternaam, voornaam",
        "none",
    ),
    (
        "oude_klanten_zoek",
        "SELECT COUNT(*) FROM oude_klanten WHERE achternaam LIKE '%Jansen%'",
        "none",
    ),
    (
        "count_product",
        "SELECT COUNT(*) FROM bestellingen WHERE producttype_id=?",
        "count_product",
    ),
]


def to_cents(value: Any) -> int:
    if value is None:
        return 0
    return int(round(float(value) * 100.0))


def canonical_json(obj: Any) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def percentile(sorted_vals: list[float], pct: float) -> float:
    if not sorted_vals:
        return 0.0
    if len(sorted_vals) == 1:
        return round(sorted_vals[0], 3)
    k = (len(sorted_vals) - 1) * (pct / 100.0)
    f = math.floor(k)
    c = math.ceil(k)
    if f == c:
        return round(sorted_vals[int(k)], 3)
    d0 = sorted_vals[f] * (c - k)
    d1 = sorted_vals[c] * (k - f)
    return round(d0 + d1, 3)


def find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def copy_reflink(src: Path, dst: Path) -> None:
    """Copy src -> dst using cp --reflink=auto (instant on btrfs)."""
    res = subprocess.run(
        ["cp", "--reflink=auto", str(src), str(dst)],
        capture_output=True,
        text=True,
    )
    if res.returncode != 0:
        raise RuntimeError(f"cp --reflink=auto failed: {res.stderr.strip()}")


def remove_sqlite_files(db_path: Path) -> None:
    for suffix in ("", "-wal", "-shm", "-journal"):
        p = Path(f"{db_path}{suffix}")
        try:
            if p.exists() or p.is_symlink():
                p.unlink()
        except OSError:
            pass


def _bestelling_to_invoer(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": int(row["id"]),
        "klantId": int(row["klantId"]),
        "datum": str(row["datum"])[:10],
        "producttypeId": int(row["producttypeId"]),
        "aantal": int(row["aantal"]),
        "boxTerug": bool(row.get("boxTerug", False)),
        "opmerkingKeuken": str(row.get("opmerkingKeuken") or ""),
        "opmerkingBezorger": str(row.get("opmerkingBezorger") or ""),
    }


def _extract_session_cookie(set_cookie_headers: list[str]) -> str | None:
    for header in set_cookie_headers:
        parts = [p.strip() for p in header.split(";")]
        if not parts:
            continue
        name, sep, val = parts[0].partition("=")
        if sep and name == "veldt_session" and val:
            return val
    return None


class ServerLifecycle:
    """Manages scratch DB copy, veldt-server subprocess, logs, and cleanup."""

    def __init__(self, binary: Path, source_db: Path, timeout_s: float = 30.0) -> None:
        self.binary = binary
        self.source_db = source_db
        self.timeout_s = timeout_s
        self.tmp_dir: Path | None = None
        self.scratch_db: Path | None = None
        self.port: int = 0
        self.proc: subprocess.Popen[str] | None = None
        self._log_lines: deque[str] = deque(maxlen=500)
        self._log_lock = threading.Lock()
        self._log_thread: threading.Thread | None = None
        self.startup_ms: float = 0.0
        self._cleaned = False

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

    def start(self) -> None:
        self.tmp_dir = Path(tempfile.mkdtemp(prefix="veldt-stress-"))
        self.scratch_db = self.tmp_dir / "scratch.db"
        copy_reflink(self.source_db, self.scratch_db)
        # Copy WAL if source DB had one alongside it and non-empty.
        src_wal = Path(f"{self.source_db}-wal")
        if src_wal.exists() and src_wal.stat().st_size > 0:
            copy_reflink(src_wal, Path(f"{self.scratch_db}-wal"))

        self.port = find_free_port()
        addr = f"127.0.0.1:{self.port}"
        env = os.environ.copy()
        env["VELDT_INSECURE_COOKIES"] = "1"

        t0 = time.perf_counter()
        self.proc = subprocess.Popen(
            [str(self.binary), "-addr", addr, "-db", str(self.scratch_db)],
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

        deadline = t0 + self.timeout_s
        last_err: str | None = None
        while time.perf_counter() < deadline:
            if self.proc.poll() is not None:
                raise RuntimeError(
                    f"veldt-server exited prematurely with code {self.proc.returncode}:\n"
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
            time.sleep(0.05)

        raise RuntimeError(
            f"veldt-server failed /healthz within {self.timeout_s}s ({last_err}):\n"
            f"{self.recent_logs()}"
        )

    def stop(self) -> None:
        if self._cleaned:
            return
        self._cleaned = True
        if self.proc is not None and self.proc.poll() is None:
            try:
                self.proc.terminate()
                self.proc.wait(timeout=5.0)
            except subprocess.TimeoutExpired:
                self.proc.kill()
                try:
                    self.proc.wait(timeout=2.0)
                except subprocess.TimeoutExpired:
                    pass
            except Exception:
                pass
        if self._log_thread is not None:
            self._log_thread.join(timeout=1.0)
        if self.scratch_db is not None:
            remove_sqlite_files(self.scratch_db)
        if self.tmp_dir is not None:
            try:
                shutil.rmtree(self.tmp_dir, ignore_errors=True)
            except OSError:
                pass


class VeldtClient:
    """Thread-local persistent HTTP/1.1 keep-alive client for veldt-server."""

    def __init__(self, port: int, timeout_s: float = 30.0, session_cookie: str | None = None) -> None:
        self.port = port
        self.timeout_s = timeout_s
        self.origin = f"http://127.0.0.1:{port}"
        self.session_cookie = session_cookie
        self._local = threading.local()
        self._conns: list[http.client.HTTPConnection] = []
        self._conns_lock = threading.Lock()

    def _get_conn(self, force_new: bool = False) -> http.client.HTTPConnection:
        conn: http.client.HTTPConnection | None = getattr(self._local, "conn", None)
        if force_new and conn is not None:
            try:
                conn.close()
            except OSError:
                pass
            conn = None
        if conn is None:
            conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=self.timeout_s)
            self._local.conn = conn
            with self._conns_lock:
                self._conns.append(conn)
        return conn

    def _reset_conn(self) -> None:
        conn: http.client.HTTPConnection | None = getattr(self._local, "conn", None)
        if conn is not None:
            try:
                conn.close()
            except OSError:
                pass
            self._local.conn = None

    def close_all(self) -> None:
        with self._conns_lock:
            conns = list(self._conns)
            self._conns.clear()
        for c in conns:
            try:
                c.close()
            except OSError:
                pass

    def login(self, username: str, password: str) -> str:
        body = urllib.parse.urlencode({"username": username, "password": password}).encode("utf-8")
        headers = {
            "Content-Type": "application/x-www-form-urlencoded",
            "Origin": self.origin,
            "Content-Length": str(len(body)),
            "Connection": "keep-alive",
        }
        conn = self._get_conn()
        conn.request("POST", "/login", body=body, headers=headers)
        resp = conn.getresponse()
        _ = resp.read()
        set_cookies = resp.headers.get_all("Set-Cookie") or []
        token = _extract_session_cookie(set_cookies)
        loc = resp.getheader("Location") or ""
        if resp.status not in (200, 302, 303) or not token:
            raise RuntimeError(
                f"Login failed: HTTP {resp.status}, Location={loc!r}, "
                f"has_cookie={bool(token)}"
            )
        if "/login" in loc:
            raise RuntimeError(f"Login rejected: redirected to {loc!r}")
        self.session_cookie = token
        return token

    def raw_op(
        self,
        op: str,
        payload: dict[str, Any],
        if_match: str | None = None,
    ) -> tuple[int, dict[str, str], bytes]:
        if not self.session_cookie:
            raise RuntimeError("Client not logged in")
        body = json.dumps(payload, separators=(",", ":")).encode("utf-8")
        headers = {
            "Content-Type": "application/json",
            "X-Veldt-Request": "1",
            "Origin": self.origin,
            "Cookie": f"veldt_session={self.session_cookie}",
            "Content-Length": str(len(body)),
            "Connection": "keep-alive",
        }
        if if_match is not None:
            headers["If-Match"] = if_match
        path = f"/api/v1/operations/{op}"

        # Retry once if a reused keep-alive connection was closed by the server.
        for attempt in range(2):
            conn = self._get_conn(force_new=(attempt > 0))
            try:
                conn.request("POST", path, body=body, headers=headers)
                resp = conn.getresponse()
                data = resp.read()
                resp_headers = {k.lower(): v for k, v in resp.getheaders()}
                if resp.will_close:
                    self._reset_conn()
                return resp.status, resp_headers, data
            except (http.client.HTTPException, OSError):
                self._reset_conn()
                if attempt == 1:
                    raise
        raise RuntimeError("unreachable")

    def call_json(
        self,
        op: str,
        payload: dict[str, Any],
        if_match: str | None = None,
    ) -> tuple[int, dict[str, str], Any]:
        status, headers, raw = self.raw_op(op, payload, if_match=if_match)
        parsed: Any = None
        if raw:
            try:
                parsed = json.loads(raw.decode("utf-8"))
            except json.JSONDecodeError:
                parsed = {"raw": raw[:200].decode("utf-8", errors="replace")}
        return status, headers, parsed

    def must_call(self, op: str, payload: dict[str, Any]) -> tuple[Any, dict[str, str]]:
        status, headers, parsed = self.call_json(op, payload)
        if status < 200 or status >= 300:
            raise RuntimeError(f"{op} failed: HTTP {status} body={parsed}")
        if isinstance(parsed, dict) and "error" in parsed:
            raise RuntimeError(f"{op} returned error: {parsed}")
        data = parsed.get("data") if isinstance(parsed, dict) else parsed
        return data, headers


def normalize_weekstat(ws: dict[str, Any]) -> dict[str, Any]:
    return {
        "weekStart": ws.get("weekStart"),
        "weekEind": ws.get("weekEind"),
        "menuA": ws.get("menuA"),
        "menuB": ws.get("menuB"),
        "daggerecht": ws.get("daggerecht"),
        "overig": ws.get("overig"),
        "gerechten": ws.get("gerechten"),
        "extra": ws.get("extra"),
        "klanten": ws.get("klanten"),
        "omzetCents": to_cents(ws.get("omzetEuro")),
        "dagen": [
            {
                "datum": d.get("datum"),
                "weekday": d.get("weekday"),
                "menuA": d.get("menuA"),
                "menuB": d.get("menuB"),
                "daggerecht": d.get("daggerecht"),
                "overig": d.get("overig"),
                "gerechten": d.get("gerechten"),
                "extra": d.get("extra"),
                "klanten": d.get("klanten"),
                "omzetCents": to_cents(d.get("omzetEuro")),
            }
            for d in (ws.get("dagen") or [])
        ],
        "omzetReeks": [
            {
                "weekStart": p.get("weekStart"),
                "weekEind": p.get("weekEind"),
                "omzetCents": to_cents(p.get("omzetEuro")),
            }
            for p in (ws.get("omzetReeks") or [])
        ],
    }


def collect_db_diagnostics(scratch_db: Path, manifest: dict[str, Any]) -> dict[str, Any]:
    wal_path = Path(f"{scratch_db}-wal")
    scratch_db_bytes = scratch_db.stat().st_size if scratch_db.exists() else 0
    wal_bytes = wal_path.stat().st_size if wal_path.exists() else 0

    golden_klant_id = int(manifest["golden_klant_id"])
    golden_week_monday = str(manifest["golden_week_monday"])
    golden_week_end = _add_days_iso(golden_week_monday, 4)

    conn = sqlite3.connect(str(scratch_db), timeout=10.0)
    try:
        cur = conn.cursor()
        tables = [
            row[0]
            for row in cur.execute(
                "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"
            ).fetchall()
        ]
        indexes = [
            {"name": row[0], "tbl_name": row[1], "sql": row[2]}
            for row in cur.execute(
                "SELECT name, tbl_name, sql FROM sqlite_master WHERE type='index' ORDER BY tbl_name, name"
            ).fetchall()
        ]
        prod_row = cur.execute("SELECT id FROM producttypen ORDER BY id LIMIT 1").fetchone()
        sample_pid = int(prod_row[0]) if prod_row else 1

        param_map: dict[str, tuple[Any, ...]] = {
            "none": (),
            "heeft_factuur": (golden_klant_id, golden_week_monday, golden_week_end),
            "datum_gefactureerd": (golden_klant_id, golden_week_monday),
            "bestellingen_klant_range": ("2026-09-21", "2026-12-18", golden_klant_id),
            "bestellingen_range": (golden_week_monday, golden_week_end),
            "count_product": (sample_pid,),
        }

        explain_plans: dict[str, list[dict[str, Any]]] = {}
        for qname, sql_text, pkey in EXPLAIN_QUERIES:
            try:
                rows = cur.execute(f"EXPLAIN QUERY PLAN {sql_text}", param_map[pkey]).fetchall()
                explain_plans[qname] = [
                    {"id": r[0], "parent": r[1], "notused": r[2], "detail": r[3]}
                    for r in rows
                ]
            except sqlite3.Error as exc:
                explain_plans[qname] = [{"error": str(exc)}]
    finally:
        conn.close()

    return {
        "scratch_db_bytes": scratch_db_bytes,
        "wal_bytes": wal_bytes,
        "total_db_bytes": scratch_db_bytes + wal_bytes,
        "tables": tables,
        "indexes": indexes,
        "explain_plans": explain_plans,
    }


def _add_days_iso(date_str: str, days: int) -> str:
    import datetime as dt

    return (dt.date.fromisoformat(date_str[:10]) + dt.timedelta(days=days)).isoformat()


def run_read_oracles(client: VeldtClient, manifest: dict[str, Any]) -> dict[str, Any]:
    golden_week_monday = str(manifest["golden_week_monday"])
    golden_klant_id = int(manifest["golden_klant_id"])

    kook_dag, _ = client.must_call("KookLijst", {"datum": golden_week_monday, "modus": "dag"})
    kook_week, _ = client.must_call("KookLijst", {"datum": golden_week_monday, "modus": "week"})
    route_lijst, _ = client.must_call("RouteLijst", {"datum": golden_week_monday})
    weekstat, _ = client.must_call("GetWeekstatistiek", {"refDatum": golden_week_monday})
    open_facturen, _ = client.must_call("ListFacturen", {"alleenOpen": True})
    klanten_bakker, _ = client.must_call("ListKlanten", {"zoek": "Bakker", "alleenActief": True})
    oude_jansen, _ = client.must_call(
        "ListOudeKlanten", {"f": {"zoek": "Jansen", "limit": 50, "offset": 0}}
    )
    bestellingen_hist, _ = client.must_call(
        "ListBestellingen",
        {"van": "2026-09-21", "tot": "2026-12-18", "klantID": golden_klant_id},
    )

    open_facturen = open_facturen or []
    klanten_bakker = klanten_bakker or []
    bestellingen_hist = bestellingen_hist or []
    oude_items = (oude_jansen or {}).get("items") or []

    return {
        "kook_dag": canonical_json(kook_dag or []),
        "kook_week": canonical_json(kook_week or []),
        "route_lijst": canonical_json(route_lijst or []),
        "weekstat": normalize_weekstat(weekstat or {}),
        "open_facturen": {
            "count": len(open_facturen),
            "sorted_ids": sorted(int(f["id"]) for f in open_facturen),
            "subtotaal_cents": sum(to_cents(f.get("subtotaalEuro")) for f in open_facturen),
            "korting_cents": sum(to_cents(f.get("kortingEuro")) for f in open_facturen),
            "totaal_cents": sum(to_cents(f.get("totaalEuro")) for f in open_facturen),
        },
        "klanten_bakker": {
            "count": len(klanten_bakker),
            "sorted_ids": sorted(int(k["id"]) for k in klanten_bakker),
        },
        "oude_klanten_jansen": {
            "totaal": int((oude_jansen or {}).get("totaal", 0)),
            "page_ids": [int(o["id"]) for o in oude_items],
        },
        "bestellingen_hist": {
            "count": len(bestellingen_hist),
            "sum_cents": sum(to_cents(b.get("prijsEuro")) for b in bestellingen_hist),
        },
    }


def run_concurrency_and_immutability_checks(
    client: VeldtClient,
    manifest: dict[str, Any],
) -> dict[str, Any]:
    golden_week_monday = str(manifest["golden_week_monday"])
    golden_klant_id = int(manifest["golden_klant_id"])
    billed_order_id = int(manifest["billed_order_id"])
    billed_week_monday = str(manifest["billed_week_monday"])
    billed_klant_id = int(manifest["billed_klant_id"])

    checks: dict[str, Any] = {}
    failures: list[str] = []

    # 1. Read-after-write & Optimistic Concurrency on golden_klant_id (reverted cleanly).
    wb_before, hdrs_before = client.must_call(
        "GetWeekbestellingen", {"refDatum": golden_week_monday, "klantID": golden_klant_id}
    )
    pre_rev = str(wb_before["revision"])
    pre_etag = hdrs_before.get("etag")
    orig_regels = wb_before.get("regels") or []

    if not orig_regels:
        failures.append("concurrency: golden_klant_id has no orders in golden_week_monday")
        checks["raw_update_ok"] = False
    else:
        target_id = int(orig_regels[0]["id"])
        orig_aantal = int(orig_regels[0]["aantal"])
        orig_prijs_cents = to_cents(orig_regels[0].get("prijsEuro"))

        mod_regels = [_bestelling_to_invoer(r) for r in orig_regels]
        mod_regels[0]["aantal"] = orig_aantal + 1
        target_datum = str(orig_regels[0]["datum"])[:10]

        # Capture pre-edit aggregate totals for anti-cheat read-after-write cache checks.
        kook_pre, _ = client.must_call("KookLijst", {"datum": golden_week_monday, "modus": "week"})
        kook_pre_sum = sum(int(x.get("aantal", 0)) for x in (kook_pre or []))
        ws_pre, _ = client.must_call("GetWeekstatistiek", {"refDatum": golden_week_monday})
        ws_pre_total = int((ws_pre or {}).get("gerechten", 0)) + int((ws_pre or {}).get("extra", 0))
        route_pre, _ = client.must_call("RouteLijst", {"datum": target_datum})
        route_pre_stop = next(
            (s for s in (route_pre or []) if int(s.get("klantId", -1)) == golden_klant_id),
            None,
        )
        route_pre_sum = sum(int(p.get("aantal", 0)) for p in ((route_pre_stop or {}).get("producten") or []))

        st_a, _, body_a = client.call_json(
            "SaveWeekbestellingen",
            {
                "in": {
                    "klantId": golden_klant_id,
                    "refDatum": golden_week_monday,
                    "revision": pre_rev,
                    "regels": mod_regels,
                }
            },
        )
        ok_a = 200 <= st_a < 300 and isinstance(body_a, dict) and "error" not in body_a
        checks["op_a_save_status"] = st_a
        if not ok_a:
            failures.append(f"concurrency: Op A SaveWeekbestellingen failed: HTTP {st_a} {body_a}")

        wb_after, _ = client.must_call(
            "GetWeekbestellingen", {"refDatum": golden_week_monday, "klantID": golden_klant_id}
        )
        new_rev = str(wb_after["revision"])
        after_regels = wb_after.get("regels") or []
        after_row = next((r for r in after_regels if int(r["id"]) == target_id), None)
        raw_ok = (
            ok_a
            and after_row is not None
            and int(after_row["aantal"]) == orig_aantal + 1
            and new_rev != pre_rev
        )
        checks["raw_update_ok"] = raw_ok
        if not raw_ok:
            failures.append(
                f"concurrency: read-after-write mismatch (expected aantal={orig_aantal + 1}, "
                f"got {after_row and after_row.get('aantal')}, rev_changed={new_rev != pre_rev})"
            )

        # Anti-cheat: verify derived report endpoints immediately reflect the +1 edit.
        kook_post, _ = client.must_call("KookLijst", {"datum": golden_week_monday, "modus": "week"})
        kook_post_sum = sum(int(x.get("aantal", 0)) for x in (kook_post or []))
        ws_post, _ = client.must_call("GetWeekstatistiek", {"refDatum": golden_week_monday})
        ws_post_total = int((ws_post or {}).get("gerechten", 0)) + int((ws_post or {}).get("extra", 0))
        route_post, _ = client.must_call("RouteLijst", {"datum": target_datum})
        route_post_stop = next(
            (s for s in (route_post or []) if int(s.get("klantId", -1)) == golden_klant_id),
            None,
        )
        route_post_sum = sum(int(p.get("aantal", 0)) for p in ((route_post_stop or {}).get("producten") or []))
        checks["raw_kooklijst_delta_ok"] = (kook_post_sum == kook_pre_sum + 1)
        checks["raw_weekstat_delta_ok"] = (ws_post_total == ws_pre_total + 1)
        checks["raw_routelijst_delta_ok"] = (route_post_sum == route_pre_sum + 1)
        if not checks["raw_kooklijst_delta_ok"]:
            failures.append(
                f"anti_cheat: KookLijst stale after SaveWeekbestellingen ({kook_pre_sum} -> {kook_post_sum}, expected +1)"
            )
        if not checks["raw_weekstat_delta_ok"]:
            failures.append(
                f"anti_cheat: GetWeekstatistiek stale after SaveWeekbestellingen ({ws_pre_total} -> {ws_post_total}, expected +1)"
            )
        if not checks["raw_routelijst_delta_ok"]:
            failures.append(
                f"anti_cheat: RouteLijst({target_datum}) stale after SaveWeekbestellingen ({route_pre_sum} -> {route_post_sum}, expected +1)"
            )

        # Op B: stale revision in body MUST fail.
        st_b_rev, _, body_b_rev = client.call_json(
            "SaveWeekbestellingen",
            {
                "in": {
                    "klantId": golden_klant_id,
                    "refDatum": golden_week_monday,
                    "revision": pre_rev,
                    "regels": mod_regels,
                }
            },
        )
        stale_rev_rejected = st_b_rev >= 400 or (isinstance(body_b_rev, dict) and "error" in body_b_rev)
        checks["stale_revision_status"] = st_b_rev
        checks["stale_revision_rejected"] = stale_rev_rejected
        if not stale_rev_rejected:
            failures.append(f"concurrency: stale revision was NOT rejected: HTTP {st_b_rev} {body_b_rev}")

        # Op B: stale If-Match header MUST return HTTP 409.
        if pre_etag is None:
            checks["stale_if_match_status"] = None
            checks["stale_if_match_409"] = False
            failures.append("concurrency: missing ETag header on GetWeekbestellingen response")
        else:
            st_b_etag, _, body_b_etag = client.call_json(
                "SaveWeekbestellingen",
                {
                    "in": {
                        "klantId": golden_klant_id,
                        "refDatum": golden_week_monday,
                        "revision": new_rev,
                        "regels": mod_regels,
                    }
                },
                if_match=pre_etag,
            )
            checks["stale_if_match_status"] = st_b_etag
            checks["stale_if_match_409"] = st_b_etag == 409
            if st_b_etag != 409:
                failures.append(
                    f"concurrency: stale If-Match ({pre_etag}) returned HTTP {st_b_etag}, expected 409 ({body_b_etag})"
                )

        # Revert Op A's edit cleanly using the new revision.
        rev_regels = [_bestelling_to_invoer(r) for r in orig_regels]
        st_rev, _, body_rev = client.call_json(
            "SaveWeekbestellingen",
            {
                "in": {
                    "klantId": golden_klant_id,
                    "refDatum": golden_week_monday,
                    "revision": new_rev,
                    "regels": rev_regels,
                }
            },
        )
        ok_rev = 200 <= st_rev < 300 and isinstance(body_rev, dict) and "error" not in body_rev
        wb_reverted, _ = client.must_call(
            "GetWeekbestellingen", {"refDatum": golden_week_monday, "klantID": golden_klant_id}
        )
        rev_after = next(
            (r for r in (wb_reverted.get("regels") or []) if int(r["id"]) == target_id), None
        )
        revert_ok = (
            ok_rev
            and rev_after is not None
            and int(rev_after["aantal"]) == orig_aantal
            and to_cents(rev_after.get("prijsEuro")) == orig_prijs_cents
            and len(wb_reverted.get("regels") or []) == len(orig_regels)
        )
        checks["revert_ok"] = revert_ok
        if not revert_ok:
            failures.append(
                f"concurrency: revert failed (status={st_rev}, orig_aantal={orig_aantal}, "
                f"got={rev_after and rev_after.get('aantal')}, "
                f"orig_cents={orig_prijs_cents}, got_cents={rev_after and to_cents(rev_after.get('prijsEuro'))})"
            )

    # 2. Billed-order immutability checks.
    st_del, _, body_del = client.call_json("DeleteBestelling", {"id": billed_order_id})
    del_rejected = st_del >= 400 or (isinstance(body_del, dict) and "error" in body_del)
    checks["billed_delete_status"] = st_del
    checks["billed_delete_rejected"] = del_rejected
    if not del_rejected:
        failures.append(
            f"immutability: DeleteBestelling({billed_order_id}) was NOT rejected: HTTP {st_del} {body_del}"
        )

    # Use a producttypeId known to exist (first active product).
    prods, _ = client.must_call("ListProducttypen", {"alleenActief": True})
    prod_id = int(prods[0]["id"]) if prods else 1
    st_ins, _, body_ins = client.call_json(
        "SaveBestelling",
        {
            "in": {
                "id": 0,
                "klantId": billed_klant_id,
                "datum": billed_week_monday,
                "producttypeId": prod_id,
                "aantal": 1,
                "boxTerug": False,
                "opmerkingKeuken": "",
                "opmerkingBezorger": "",
            }
        },
    )
    ins_rejected = st_ins >= 400 or (isinstance(body_ins, dict) and "error" in body_ins)
    checks["billed_insert_status"] = st_ins
    checks["billed_insert_rejected"] = ins_rejected
    if not ins_rejected:
        failures.append(
            f"immutability: SaveBestelling onto billed date {billed_week_monday} for klant {billed_klant_id} "
            f"was NOT rejected: HTTP {st_ins} {body_ins}"
        )

    return {"checks": checks, "failures": failures}


def _weighted_choice(rng: random.Random, weights: list[tuple[str, int]]) -> str:
    total = sum(w for _, w in weights)
    pick = rng.randrange(total)
    acc = 0
    for name, w in weights:
        acc += w
        if pick < acc:
            return name
    return weights[-1][0]


def run_stress_suite_go(
    client: VeldtClient,
    manifest: dict[str, Any],
    concurrency: int,
    duration_s: float,
    loadgen_bin: Path,
) -> dict[str, Any]:
    golden_week_monday = str(manifest["golden_week_monday"])
    golden_klant_id = int(manifest["golden_klant_id"])
    raw_sample = [int(x) for x in (manifest.get("active_klant_ids_sample") or [])]
    distinct_cids = [cid for cid in dict.fromkeys(raw_sample) if cid != golden_klant_id]
    if not distinct_cids:
        distinct_cids = [golden_klant_id]
    cmd = [
        str(loadgen_bin),
        "-port", str(client.port),
        "-cookie", str(client.session_cookie or ""),
        "-concurrency", str(concurrency),
        "-duration-s", str(duration_s),
        "-timeout-s", str(client.timeout_s),
        "-golden-monday", golden_week_monday,
        "-cids", ",".join(str(x) for x in distinct_cids),
    ]
    proc = subprocess.run(cmd, text=True, capture_output=True, check=False)
    if proc.returncode != 0:
        raise RuntimeError(
            f"veldt-loadgen failed (rc={proc.returncode}): {proc.stderr.strip() or proc.stdout.strip()}"
        )
    return json.loads(proc.stdout)


def run_stress_suite(
    client: VeldtClient,
    manifest: dict[str, Any],
    concurrency: int,
    duration_s: float,
) -> dict[str, Any]:
    golden_week_monday = str(manifest["golden_week_monday"])
    golden_klant_id = int(manifest["golden_klant_id"])
    raw_sample = [int(x) for x in (manifest.get("active_klant_ids_sample") or [])]
    # Keep golden_klant_id isolated from worker writes.
    distinct_cids = [cid for cid in dict.fromkeys(raw_sample) if cid != golden_klant_id]
    if not distinct_cids:
        distinct_cids = [golden_klant_id]

    stop_time = time.perf_counter() + duration_s
    lock = threading.Lock()
    latencies: dict[str, list[float]] = {}
    counts: dict[str, int] = {}
    errors: dict[str, int] = {}
    conflicts: dict[str, int] = {}

    def record(ep: str, elapsed_ms: float, is_error: bool = False, is_conflict: bool = False) -> None:
        with lock:
            counts[ep] = counts.get(ep, 0) + 1
            if is_error:
                errors[ep] = errors.get(ep, 0) + 1
            elif is_conflict:
                conflicts[ep] = conflicts.get(ep, 0) + 1
            else:
                latencies.setdefault(ep, []).append(elapsed_ms)

    def do_dashboard_fanout(pool: concurrent.futures.ThreadPoolExecutor) -> tuple[bool, bool]:
        calls = [
            ("ListKlanten", {"zoek": "", "alleenActief": True}),
            ("ListFacturen", {"alleenOpen": True}),
            ("ListProducttypen", {"alleenActief": True}),
            ("RouteLijst", {"datum": golden_week_monday}),
            ("GetWeekstatistiek", {"refDatum": golden_week_monday}),
        ]
        futs = [pool.submit(client.call_json, op, payload) for op, payload in calls]
        any_err = False
        any_conflict = False
        for fut in futs:
            st, _, parsed = fut.result()
            if st == 409:
                any_conflict = True
            elif st < 200 or st >= 300 or (isinstance(parsed, dict) and "error" in parsed):
                any_err = True
        return any_err, any_conflict

    def do_week_write(cid: int, rng: random.Random) -> tuple[bool, bool]:
        st_g, _, body_g = client.call_json(
            "GetWeekbestellingen", {"refDatum": golden_week_monday, "klantID": cid}
        )
        if st_g == 409:
            return False, True
        if st_g < 200 or st_g >= 300 or not isinstance(body_g, dict) or "error" in body_g:
            return True, False
        data = body_g.get("data") or {}
        regels = data.get("regels") or []
        rev = str(data.get("revision") or "")
        if not regels or not rev:
            # No rows to toggle on this customer week; treat as harmless read-only op.
            return False, False
        invoer_rows = [_bestelling_to_invoer(r) for r in regels]
        # Toggle boxTerug only — leaves prijs_euro, aantal, producttype_id, and invoice totals untouched.
        invoer_rows[0]["boxTerug"] = not invoer_rows[0]["boxTerug"]
        st_s, _, body_s = client.call_json(
            "SaveWeekbestellingen",
            {
                "in": {
                    "klantId": cid,
                    "refDatum": golden_week_monday,
                    "revision": rev,
                    "regels": invoer_rows,
                }
            },
        )
        if st_s == 409:
            return False, True
        if st_s < 200 or st_s >= 300 or (isinstance(body_s, dict) and "error" in body_s):
            msg = str((body_s or {}).get("error", {}).get("message", "")).lower()
            if "gewijzigd" in msg or "conflict" in msg:
                return False, True
            return True, False
        return False, False

    def worker(wid: int) -> None:
        rng = random.Random(10007 + wid * 7919)
        write_cid = distinct_cids[wid % len(distinct_cids)]
        cust_idx = wid % len(CUSTOMER_SEARCH_TERMS)
        arch_idx = wid % len(ARCHIVE_SEARCH_TERMS)
        hist_idx = wid % len(distinct_cids)

        with concurrent.futures.ThreadPoolExecutor(max_workers=5) as fanout_pool:
            while time.perf_counter() < stop_time:
                ep = _weighted_choice(rng, REQUEST_MIX)
                t0 = time.perf_counter()
                is_err = False
                is_conflict = False
                try:
                    if ep == "dashboard_fanout":
                        is_err, is_conflict = do_dashboard_fanout(fanout_pool)
                    elif ep == "weekstat":
                        st, _, parsed = client.call_json(
                            "GetWeekstatistiek", {"refDatum": golden_week_monday}
                        )
                        is_conflict = st == 409
                        is_err = not is_conflict and (st < 200 or st >= 300 or (isinstance(parsed, dict) and "error" in parsed))
                    elif ep == "open_invoices":
                        st, _, parsed = client.call_json("ListFacturen", {"alleenOpen": True})
                        is_conflict = st == 409
                        is_err = not is_conflict and (st < 200 or st >= 300 or (isinstance(parsed, dict) and "error" in parsed))
                    elif ep == "customer_search":
                        term = CUSTOMER_SEARCH_TERMS[cust_idx % len(CUSTOMER_SEARCH_TERMS)]
                        cust_idx += 1
                        st, _, parsed = client.call_json(
                            "ListKlanten", {"zoek": term, "alleenActief": True}
                        )
                        is_conflict = st == 409
                        is_err = not is_conflict and (st < 200 or st >= 300 or (isinstance(parsed, dict) and "error" in parsed))
                    elif ep == "archive_search":
                        term = ARCHIVE_SEARCH_TERMS[arch_idx % len(ARCHIVE_SEARCH_TERMS)]
                        arch_idx += 1
                        st, _, parsed = client.call_json(
                            "ListOudeKlanten", {"f": {"zoek": term, "limit": 50, "offset": 0}}
                        )
                        is_conflict = st == 409
                        is_err = not is_conflict and (st < 200 or st >= 300 or (isinstance(parsed, dict) and "error" in parsed))
                    elif ep == "order_history":
                        cid = distinct_cids[hist_idx % len(distinct_cids)]
                        hist_idx += 1
                        st, _, parsed = client.call_json(
                            "ListBestellingen",
                            {"van": "2026-09-21", "tot": "2026-12-18", "klantID": cid},
                        )
                        is_conflict = st == 409
                        is_err = not is_conflict and (st < 200 or st >= 300 or (isinstance(parsed, dict) and "error" in parsed))
                    elif ep == "kitchen_week":
                        st, _, parsed = client.call_json(
                            "KookLijst", {"datum": golden_week_monday, "modus": "week"}
                        )
                        is_conflict = st == 409
                        is_err = not is_conflict and (st < 200 or st >= 300 or (isinstance(parsed, dict) and "error" in parsed))
                    elif ep == "route_day":
                        st, _, parsed = client.call_json(
                            "RouteLijst", {"datum": golden_week_monday}
                        )
                        is_conflict = st == 409
                        is_err = not is_conflict and (st < 200 or st >= 300 or (isinstance(parsed, dict) and "error" in parsed))
                    elif ep == "week_write":
                        is_err, is_conflict = do_week_write(write_cid, rng)
                except Exception:
                    is_err = True
                elapsed_ms = (time.perf_counter() - t0) * 1000.0
                record(ep, elapsed_ms, is_error=is_err, is_conflict=is_conflict)

    wall_start = time.perf_counter()
    threads = [threading.Thread(target=worker, args=(i,), daemon=True) for i in range(concurrency)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    wall_elapsed_s = max(time.perf_counter() - wall_start, 1e-6)

    endpoints: dict[str, dict[str, Any]] = {}
    all_eps = sorted(counts.keys())
    for ep in all_eps:
        vals = sorted(latencies.get(ep, []))
        mean_ms = round(sum(vals) / len(vals), 3) if vals else 0.0
        endpoints[ep] = {
            "count": counts.get(ep, 0),
            "errors": errors.get(ep, 0),
            "conflicts": conflicts.get(ep, 0),
            "p50_ms": percentile(vals, 50),
            "p95_ms": percentile(vals, 95),
            "p99_ms": percentile(vals, 99),
            "max_ms": round(vals[-1], 3) if vals else 0.0,
            "mean_ms": mean_ms,
        }

    total_requests = sum(counts.values())
    total_errors = sum(errors.values())
    total_conflicts = sum(conflicts.values())

    return {
        "concurrency": concurrency,
        "duration_s": round(wall_elapsed_s, 3),
        "total_requests": total_requests,
        "rps": round(total_requests / wall_elapsed_s, 2),
        "error_count": total_errors,
        "conflict_count": total_conflicts,
        "endpoints": endpoints,
    }


def run_export_and_billing(
    client: VeldtClient,
    scratch_db: Path,
    manifest: dict[str, Any],
) -> dict[str, Any]:
    golden_week_monday = str(manifest["golden_week_monday"])
    failures: list[str] = []

    # Export invoices XLSX.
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

    # Record max factuur id & open invoice count before billing batch.
    pre_open_list, _ = client.must_call("ListFacturen", {"alleenOpen": True})
    pre_open_count = len(pre_open_list or [])
    conn = sqlite3.connect(str(scratch_db), timeout=10.0)
    try:
        row = conn.execute("SELECT COALESCE(MAX(id), 0) FROM facturen").fetchone()
        pre_max_factuur_id = int(row[0]) if row else 0
    finally:
        conn.close()

    # Billing batch #1.
    t1 = time.perf_counter()
    res1, _ = client.must_call("GenereerFacturenVoorDatum", {"refDatum": golden_week_monday})
    billing_ms = round((time.perf_counter() - t1) * 1000.0, 3)
    aangemaakt = int((res1 or {}).get("aangemaakt", 0))
    overgeslagen = int((res1 or {}).get("overgeslagen", 0))

    # Anti-cheat: verify ListFacturen(alleenOpen=True) immediately reflects newly created invoices.
    post_open_list, _ = client.must_call("ListFacturen", {"alleenOpen": True})
    post_open_count = len(post_open_list or [])
    open_cache_ok = post_open_count == pre_open_count + aangemaakt
    if not open_cache_ok:
        failures.append(
            f"anti_cheat: ListFacturen(alleenOpen=True) stale after billing "
            f"({pre_open_count} -> {post_open_count}, expected {pre_open_count + aangemaakt})"
        )

    # Query newly created invoices via sqlite3 on scratch DB.
    conn = sqlite3.connect(str(scratch_db), timeout=10.0)
    try:
        frow = conn.execute(
            "SELECT COUNT(*), "
            "COALESCE(SUM(CAST(ROUND(subtotaal_euro * 100) AS INTEGER)), 0), "
            "COALESCE(SUM(CAST(ROUND(korting_euro * 100) AS INTEGER)), 0), "
            "COALESCE(SUM(CAST(ROUND(totaal_euro * 100) AS INTEGER)), 0) "
            "FROM facturen WHERE start_date >= '2026-12-01' AND id > ?",
            (pre_max_factuur_id,),
        ).fetchone()
        new_inv_count = int(frow[0])
        subtotaal_cents = int(frow[1])
        korting_cents = int(frow[2])
        totaal_cents = int(frow[3])
    finally:
        conn.close()

    # Billing batch #2 (duplicate-invoice guard).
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


def compare_with_oracle(
    oracle_expected: dict[str, Any],
    read_actual: dict[str, Any],
    billing_actual: dict[str, Any],
) -> list[str]:
    failures: list[str] = []

    for key in ("kook_dag", "kook_week", "route_lijst"):
        if oracle_expected.get(key) != read_actual.get(key):
            failures.append(f"oracle_mismatch:{key}: canonical JSON differs")

    if canonical_json(oracle_expected.get("weekstat")) != canonical_json(read_actual.get("weekstat")):
        failures.append("oracle_mismatch:weekstat: daily counts or omzetReeks differs")

    for key in ("open_facturen", "klanten_bakker", "oude_klanten_jansen", "bestellingen_hist"):
        if oracle_expected.get(key) != read_actual.get(key):
            failures.append(
                f"oracle_mismatch:{key}: expected={oracle_expected.get(key)} actual={read_actual.get(key)}"
            )

    exp_b = oracle_expected.get("billing") or {}
    for field in (
        "aangemaakt",
        "overgeslagen",
        "new_invoice_count",
        "subtotaal_cents",
        "korting_cents",
        "totaal_cents",
    ):
        if exp_b.get(field) != billing_actual.get(field):
            failures.append(
                f"oracle_mismatch:billing.{field}: expected={exp_b.get(field)} actual={billing_actual.get(field)}"
            )

    return failures


def compute_slos(
    tier: str,
    stress: dict[str, Any] | None,
    billing_batch_ms: float,
    export_invoices_ms: float,
    parity_ok: bool,
    crash_or_startup_error: bool,
    profile: str = "standard",
) -> dict[str, Any]:
    prof = SLO_PROFILES[profile]
    single_limit = float(prof["single_read_p95_ms"])
    fanout_limit = float(prof["dashboard_fanout_p95_ms"])
    write_limit = float(prof["week_write_p95_ms"])
    billing_limit = float(prof["billing_batch_ms"][tier])
    export_limit = float(prof["export_invoices_ms"][tier])
    billing_slo = billing_batch_ms <= billing_limit
    export_slo = export_invoices_ms <= export_limit

    if stress is None:
        read_p95_slo: bool | None = None
        write_p95_slo: bool | None = None
        error_count = 0
        composite = 0.05 * billing_batch_ms + 0.1 * export_invoices_ms
        zero_errors = (not crash_or_startup_error) and parity_ok
        slo_met = False
    else:
        eps = stress.get("endpoints") or {}
        single_p95s = [
            float(eps[name]["p95_ms"])
            for name in SINGLE_READ_ENDPOINTS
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
        slo_met = bool(read_p95_slo and write_p95_slo and billing_slo and export_slo and zero_errors)
        composite = (
            max_single_read
            + 0.5 * fanout_p95
            + 0.5 * write_p95
            + 0.05 * billing_batch_ms
            + 0.1 * export_invoices_ms
        )

    return {
        "profile": profile,
        "read_p95_slo": read_p95_slo,
        "write_p95_slo": write_p95_slo,
        "billing_slo": billing_slo,
        "export_slo": export_slo,
        "zero_errors": zero_errors,
        "slo_met": slo_met,
        "composite_p95_ms": round(composite, 3),
        "limits": {
            "single_read_p95_ms": single_limit,
            "dashboard_fanout_p95_ms": fanout_limit,
            "week_write_p95_ms": write_limit,
            "billing_batch_ms": billing_limit,
            "export_invoices_ms": export_limit,
        },
    }


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(
        description="Veldt website stress & Track-1 parity harness (pure Python stdlib)."
    )
    p.add_argument("--db", required=True, help="Path to source SQLite database.")
    p.add_argument("--manifest", default=None, help="Path to manifest JSON (default: <db>.manifest.json).")
    p.add_argument("--binary", required=True, help="Path to veldt-server binary.")
    p.add_argument("--tier", choices=("1y", "5y", "10y", "10gb"), default=None, help="Scale tier (default: from manifest).")
    p.add_argument("--profile", choices=("standard", "hyper"), default="standard", help="SLO threshold profile (default: standard).")
    p.add_argument("--loadgen", choices=("go", "python"), default="go", help="Stress load generator backend (default: go).")

    mode = p.add_mutually_exclusive_group(required=True)
    mode.add_argument("--record-oracle", default=None, help="Record parity oracle & baseline metrics to JSON file.")
    mode.add_argument("--eval", action="store_true", help="Evaluate against an existing oracle JSON file.")

    p.add_argument("--oracle", default=None, help="Path to oracle JSON file (required with --eval).")
    p.add_argument("--concurrency", type=int, default=12, help="Concurrent stress workers (default: 12).")
    p.add_argument("--duration-s", type=float, default=8.0, help="Stress burst duration in seconds (default: 8.0).")
    p.add_argument("--out", default=None, help="Write result JSON to this file (always also prints JSON to stdout).")
    p.add_argument("--skip-stress", action="store_true", help="Skip stress burst for fast parity-only check.")
    p.add_argument("--cold-rebuild-check", action="store_true", help="Record DB size, tables, and indexes cleanly.")
    p.add_argument("--timeout-s", type=float, default=30.0, help="Per-HTTP request timeout in seconds (default: 30.0).")
    p.add_argument(
        "--admin-user",
        default=os.environ.get("VELDT_ADMIN_USER", DEFAULT_ADMIN_USER),
        help="Admin username (env: VELDT_ADMIN_USER).",
    )
    p.add_argument(
        "--admin-password",
        default=os.environ.get("VELDT_ADMIN_PASSWORD", DEFAULT_ADMIN_PASSWORD),
        help="Admin password (env: VELDT_ADMIN_PASSWORD).",
    )
    args = p.parse_args(argv)
    if args.eval and not args.oracle:
        p.error("--eval requires --oracle <in.json>")
    return args


def _emit_summary(result: dict[str, Any]) -> None:
    tier = result.get("tier")
    parity_ok = result.get("parity_ok")
    slo_met = result.get("slo_met")
    comp = result.get("composite_p95_ms")
    billing_ms = result.get("billing_batch_ms")
    export_ms = result.get("export_invoices_ms")
    startup_ms = result.get("startup_ms")
    parts = [
        f"tier={tier}",
        f"startup={startup_ms}ms",
        f"parity_ok={parity_ok}",
        f"slo_met={slo_met}",
        f"billing={billing_ms}ms",
        f"export={export_ms}ms",
        f"composite_p95={comp}ms",
    ]
    stress = result.get("stress")
    if isinstance(stress, dict):
        parts.append(f"rps={stress.get('rps')}")
        parts.append(f"reqs={stress.get('total_requests')}")
        parts.append(f"errs={stress.get('error_count')}")
        parts.append(f"conflicts={stress.get('conflict_count')}")
    else:
        parts.append("stress=skipped")
    print("[stress_harness] " + " ".join(parts), file=sys.stderr)
    for fail in (result.get("parity_failures") or []):
        print(f"[stress_harness] FAIL: {fail}", file=sys.stderr)
    if result.get("error"):
        print(f"[stress_harness] ERROR: {result['error']}", file=sys.stderr)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    db_path = Path(args.db).resolve()
    binary_path = Path(args.binary).resolve()
    manifest_path = Path(args.manifest).resolve() if args.manifest else Path(f"{db_path}.manifest.json")

    if not db_path.exists():
        print(f"[stress_harness] ERROR: db not found: {db_path}", file=sys.stderr)
        return 2
    if not binary_path.exists():
        print(f"[stress_harness] ERROR: binary not found: {binary_path}", file=sys.stderr)
        return 2
    if not manifest_path.exists():
        print(f"[stress_harness] ERROR: manifest not found: {manifest_path}", file=sys.stderr)
        return 2

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    tier = args.tier or str(manifest.get("tier") or "")
    if tier not in BILLING_SLO_MS:
        print(f"[stress_harness] ERROR: unknown tier {tier!r} (expected 1y|5y|10y)", file=sys.stderr)
        return 2

    oracle_data: dict[str, Any] | None = None
    if args.eval:
        oracle_data = json.loads(Path(args.oracle).read_text(encoding="utf-8"))

    server = ServerLifecycle(binary_path, db_path, timeout_s=max(args.timeout_s, 30.0))
    client: VeldtClient | None = None
    atexit.register(server.stop)

    def _on_sigterm(signum: int, _frame: Any) -> None:
        server.stop()
        sys.exit(128 + signum)

    prev_sigterm = signal.signal(signal.SIGTERM, _on_sigterm)

    result: dict[str, Any] = {
        "mode": "record_oracle" if args.record_oracle else "eval",
        "tier": tier,
        "db": str(db_path),
        "binary": str(binary_path),
        "startup_ms": 0.0,
        "stress_skipped": bool(args.skip_stress),
        "cold_rebuild_check": bool(args.cold_rebuild_check),
        "tests_ok": True,
        "parity_ok": False,
        "parity_failures": [],
        "read_p95_slo": None,
        "write_p95_slo": None,
        "billing_slo": False,
        "export_slo": False,
        "zero_errors": False,
        "slo_met": False,
        "composite_p95_ms": 0.0,
        "billing_batch_ms": 0.0,
        "export_invoices_ms": 0.0,
    }

    crash_or_startup_error = False
    try:
        server.start()
        result["startup_ms"] = server.startup_ms
        assert server.scratch_db is not None

        # Collect DB diagnostics & EXPLAIN QUERY PLAN after server startup migrations.
        db_diag = collect_db_diagnostics(server.scratch_db, manifest)
        result["db_diagnostics"] = db_diag
        if args.cold_rebuild_check:
            result["cold_rebuild"] = {
                "scratch_db_bytes": db_diag["scratch_db_bytes"],
                "wal_bytes": db_diag["wal_bytes"],
                "total_db_bytes": db_diag["total_db_bytes"],
                "table_count": len(db_diag["tables"]),
                "index_count": len(db_diag["indexes"]),
                "index_names": [idx["name"] for idx in db_diag["indexes"]],
            }

        client = VeldtClient(server.port, timeout_s=args.timeout_s)
        client.login(args.admin_user, args.admin_password)

        # Step 4a: Read-only oracle snapshot (before any writes!).
        read_oracles = run_read_oracles(client, manifest)

        # Step 4b: Read-after-write, optimistic concurrency (revision + If-Match 409), revert, immutability.
        conc_res = run_concurrency_and_immutability_checks(client, manifest)
        result["concurrency_checks"] = conc_res["checks"]
        parity_failures = list(conc_res["failures"])

        # Step 5: Multi-operator latency stress burst (leaves invoices open & totals unchanged).
        stress_res: dict[str, Any] | None = None
        if not args.skip_stress:
            go_loadgen_bin = Path(__file__).resolve().parent / "veldt-loadgen"
            if args.loadgen == "go" and go_loadgen_bin.exists():
                stress_res = run_stress_suite_go(
                    client,
                    manifest,
                    concurrency=args.concurrency,
                    duration_s=args.duration_s,
                    loadgen_bin=go_loadgen_bin,
                )
            else:
                stress_res = run_stress_suite(
                    client,
                    manifest,
                    concurrency=args.concurrency,
                    duration_s=args.duration_s,
                )
            result["stress"] = stress_res
            result["endpoints"] = stress_res["endpoints"]
            result["total_requests"] = stress_res["total_requests"]
            result["rps"] = stress_res["rps"]
            result["error_count"] = stress_res["error_count"]
            result["conflict_count"] = stress_res["conflict_count"]

        # Step 4c: Export & billing batch + duplicate-invoice guard (after stress!).
        eb_res = run_export_and_billing(client, server.scratch_db, manifest)
        result["export_invoices_ms"] = eb_res["export_invoices_ms"]
        result["export_invoices_bytes"] = eb_res["export_invoices_bytes"]
        result["export_ok"] = eb_res["export_ok"]
        result["billing_batch_ms"] = eb_res["billing_batch_ms"]
        result["billing"] = eb_res["billing"]
        parity_failures.extend(eb_res["failures"])

        # Record or compare oracle.
        expected_bundle = dict(read_oracles)
        expected_bundle["billing"] = {
            k: eb_res["billing"][k]
            for k in (
                "aangemaakt",
                "overgeslagen",
                "new_invoice_count",
                "subtotaal_cents",
                "korting_cents",
                "totaal_cents",
            )
        }

        if args.record_oracle:
            oracle_payload = {
                "tier": tier,
                "golden_week_monday": manifest["golden_week_monday"],
                "golden_klant_id": manifest["golden_klant_id"],
                "expected": expected_bundle,
                "baseline_metrics": {
                    "startup_ms": server.startup_ms,
                    "billing_batch_ms": eb_res["billing_batch_ms"],
                    "export_invoices_ms": eb_res["export_invoices_ms"],
                    "stress": stress_res,
                },
            }
            out_oracle_path = Path(args.record_oracle)
            out_oracle_path.parent.mkdir(parents=True, exist_ok=True)
            out_oracle_path.write_text(json.dumps(oracle_payload, indent=2) + "\n", encoding="utf-8")
            result["oracle_written"] = str(out_oracle_path)
        else:
            assert oracle_data is not None
            exp = oracle_data.get("expected") or oracle_data
            parity_failures.extend(compare_with_oracle(exp, read_oracles, eb_res["billing"]))

        parity_ok = len(parity_failures) == 0
        result["parity_ok"] = parity_ok
        result["parity_failures"] = parity_failures

        slos = compute_slos(
            tier=tier,
            stress=stress_res,
            billing_batch_ms=eb_res["billing_batch_ms"],
            export_invoices_ms=eb_res["export_invoices_ms"],
            parity_ok=parity_ok,
            crash_or_startup_error=False,
            profile=args.profile,
        )
        result.update(slos)
        startup_warn_limit = 45000.0 if tier == "10gb" else (20000.0 if tier == "10y" else 10000.0)
        if server.startup_ms > startup_warn_limit:
            result["startup_warning"] = f"startup_ms={server.startup_ms:.1f}ms exceeds {startup_warn_limit:.0f}ms"

    except Exception as exc:
        crash_or_startup_error = True
        result["error"] = str(exc)
        result["parity_ok"] = False
        result["zero_errors"] = False
        result["slo_met"] = False
        result["server_logs_tail"] = server.recent_logs(60)
    finally:
        if client is not None:
            client.close_all()
        server.stop()
        signal.signal(signal.SIGTERM, prev_sigterm)

    _emit_summary(result)
    out_json = json.dumps(result, indent=2) + "\n"
    if args.out:
        out_path = Path(args.out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(out_json, encoding="utf-8")
    sys.stdout.write(out_json)
    return 1 if crash_or_startup_error else 0


if __name__ == "__main__":
    raise SystemExit(main())
