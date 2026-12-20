"""Pure-Python Veldt projections and event-log store routed through self.py.

Optimized architecture:
- Single-pass zero-retention streaming JsonlHistory with persistent append fd,
  byte-cursor incremental folding, and multiprocessing chunked cold parsing for
  large logs (>= 32 MB).
- Compact packed tuples with integer date ordinals and interned strings for
  orders and invoices (low RAM, fast GC via gc.freeze()).
- Incremental secondary indexes (by day, by klant+week, by klant period,
  pre-lowercased customer/archive search blobs, sorted invoice caches).
- Fine-grained dependency-versioned pre-encoded JSON bytes LRU cache.
- Pure-Python RWLock for concurrent read throughput.
"""

from __future__ import annotations

import bisect
import calendar
import datetime as _dt
import gc
import hashlib
import hmac
import io
import json
import math
import multiprocessing as _mp
import os
from pathlib import Path
import secrets
import zipfile
from typing import Any

from self import Self, _META_ADD, _META_DEL, evolve, project
from tools import (
    ByteLRU,
    RWLock,
    date_ord,
    ord_to_iso,
    ord_to_rfc,
    ord_week_start,
    ord_weekday,
)

_WEEK_DAG_LABELS = ("Ma", "Di", "Wo", "Do", "Vr")
_WEEK_DAG_NAMEN = ("Maandag", "Dinsdag", "Woensdag", "Donderdag", "Vrijdag")
WEEK_OMZET_VENSTER = 12

_SLOT_A = frozenset(("a", "ap", "ga", "gap", "ka", "kap", "gka", "gkap"))
_SLOT_B = frozenset(("b", "bp", "gb", "gbp", "kb", "kbp", "gkb", "gkbp", "pf", "gpf"))
_SLOT_D = frozenset(("dag",))

_ZERO_DATE = ""
_MAX_BIG_INT = 1_000_000
_EMPTY = ""
_PARALLEL_PARSE_THRESHOLD = 32 * 1024 * 1024  # 32 MB (avoids fork overhead on 1y, accelerates 5y)

_JSON_DUMPS = json.dumps
_JSON_LOADS = json.loads

# Precomputed XML escape table + control char detection for fast xlsx output.
_XML_TRANS = str.maketrans({
    "&": "&amp;",
    "<": "&lt;",
    ">": "&gt;",
    '"': "&quot;",
    "'": "&apos;",
    **{chr(i): None for i in range(0x20) if i not in (0x09, 0x0A, 0x0D)},
})
_COL_LETTERS = ("A", "B", "C", "D", "E", "F", "G", "H", "I", "J", "K", "L", "M", "N", "O")


class VeldtError(Exception):
    def __init__(self, message: str, status: int = 400, code: str = "bad_request") -> None:
        super().__init__(message)
        self.message = message
        self.status = status
        self.code = code


class NotFoundError(VeldtError):
    def __init__(self, message: str = "not found") -> None:
        super().__init__(message, status=404, code="not_found")


# ---------- Order / Invoice compact tuple layouts ----------
# Order tuple (9 slots):
#   0: id (int)
#   1: klantId (int)
#   2: day_ord (int, 0 if empty)
#   3: producttypeId (int)
#   4: aantal (int)
#   5: prijsEuro (float)
#   6: boxTerug (bool)
#   7: opmerkingKeuken (str)
#   8: opmerkingBezorger (str)
O_ID, O_KID, O_DORD, O_PID, O_AANTAL, O_PRIJS, O_BOX, O_OK, O_OB = range(9)

# Invoice tuple (12 slots):
#   0: id (int)
#   1: jaarMaand (str)
#   2: klantId (int)
#   3: start_ord (int)
#   4: end_ord (int)
#   5: subtotaalEuro (float)
#   6: kortingEuro (float)
#   7: totaalEuro (float)
#   8: betaald (bool)
#   9: betaal_datum_ord (int, 0 if empty)
#  10: betaalmethode (str)
#  11: verstuurdPerEmail (bool)
(
    F_ID, F_JM, F_KID, F_SORD, F_EORD, F_SUB,
    F_KORT, F_TOT, F_BETAALD, F_BDORD, F_METH, F_EMAIL,
) = range(12)


# ---------- Numeric & Date helpers (matching Go domain exactly) ----------

def rond_euro(v: float) -> float:
    x = float(v) * 100.0
    if x >= 0.0:
        fl = math.floor(x)
        return (fl + 1.0 if (x - fl) >= 0.5 else fl) / 100.0
    fl = math.ceil(x)
    return (fl - 1.0 if (fl - x) >= 0.5 else fl) / 100.0


def regel_prijs(catalogus_prijs_euro: float, aantal: int) -> float:
    if aantal < 0:
        aantal = 0
    return rond_euro(catalogus_prijs_euro * float(aantal))


def prijs_uit_producttype(prod: dict[str, Any], aantal: int) -> float:
    if prod.get("isGratis"):
        return 0.0
    return regel_prijs(float(prod.get("prijsEuro", 0.0)), aantal)


def parse_datum(s: str) -> _dt.date:
    s = (s or "").strip()
    if len(s) != 10:
        raise VeldtError(f"ongeldige datum: {s!r}")
    try:
        return _dt.date.fromisoformat(s)
    except ValueError as exc:
        raise VeldtError(f"ongeldige datum: {exc}") from exc


def parse_datum_ord(s: str) -> int:
    s = (s or "").strip()
    if len(s) != 10:
        raise VeldtError(f"ongeldige datum: {s!r}")
    o = date_ord(s)
    if o <= 0:
        raise VeldtError(f"ongeldige datum: {s!r}")
    return o


def parse_flex_date_str(s: Any) -> str:
    if not s:
        return _EMPTY
    o = date_ord(s if type(s) is str else str(s))
    return ord_to_iso(o) if o > 0 else _EMPTY


def fmt_rfc3339(date_str: str) -> str:
    if not date_str:
        return "0001-01-01T00:00:00Z"
    return f"{date_str}T00:00:00Z"


def weekday_iso(d: _dt.date) -> int:
    return d.isoweekday()


def week_start_maandag(d: _dt.date) -> _dt.date:
    return d - _dt.timedelta(days=d.isoweekday() - 1)


def week_periode(d: _dt.date) -> tuple[_dt.date, _dt.date]:
    s = week_start_maandag(d)
    return s, s + _dt.timedelta(days=6)


def maand_periode(d: _dt.date) -> tuple[_dt.date, _dt.date]:
    s = _dt.date(d.year, d.month, 1)
    last_day = calendar.monthrange(d.year, d.month)[1]
    return s, _dt.date(d.year, d.month, last_day)


def periode_voor_betaaltype(betaaltype: str, ref: _dt.date) -> tuple[_dt.date, _dt.date]:
    if betaaltype and betaaltype[0] in ("M", "m"):
        return maand_periode(ref)
    return week_periode(ref)


def slot_van_product_code(code: str) -> str:
    c = (code or "").strip().lower()
    if c in _SLOT_A:
        return "A"
    if c in _SLOT_B:
        return "B"
    if c in _SLOT_D:
        return "D"
    return _EMPTY


def weergave_naam(obj: dict[str, Any]) -> str:
    aanhef = obj.get("aanhef", "")
    voornaam = obj.get("voornaam", "")
    achternaam = obj.get("achternaam", "")
    if voornaam:
        return f"{aanhef} {voornaam} {achternaam}"
    return f"{aanhef} {achternaam}"


def _go_num_json(v: float) -> str:
    f = float(v)
    if f.is_integer() and math.isfinite(f):
        return str(int(f))
    return _JSON_DUMPS(f)


def revision_bestellingen_tuples(rows: list[tuple]) -> str:
    """SHA-256 hex digest matching Go's json.Marshal([]domain.Bestelling)."""
    if not rows:
        return hashlib.sha256(b"[]").hexdigest()
    cp = sorted(rows, key=lambda r: (r[O_ID], ord_to_rfc(r[O_DORD])))
    parts: list[str] = []
    for r in cp:
        prijs = r[O_PRIJS]
        p_str = str(int(prijs)) if prijs.is_integer() and math.isfinite(prijs) else _JSON_DUMPS(prijs)
        ok = r[O_OK]
        ob = r[O_OB]
        parts.append(
            "{"
            f'"id":{r[O_ID]},'
            f'"klantId":{r[O_KID]},'
            f'"datum":"{ord_to_rfc(r[O_DORD])}",'
            f'"producttypeId":{r[O_PID]},'
            f'"aantal":{r[O_AANTAL]},'
            f'"prijsEuro":{p_str},'
            f'"boxTerug":{"true" if r[O_BOX] else "false"},'
            f'"opmerkingKeuken":{_JSON_DUMPS(ok, ensure_ascii=False) if ok else "\"\""},'
            f'"opmerkingBezorger":{_JSON_DUMPS(ob, ensure_ascii=False) if ob else "\"\""}'
            "}"
        )
    raw = ("[" + ",".join(parts) + "]").encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


# ---------- Append-only JSONL history compatible with self.py ----------

class InMemoryHistory:
    """Lightweight append-only history for Self's in-memory view/command router."""

    def __init__(self) -> None:
        self._events: list[dict[str, Any]] = []

    def __iter__(self):
        return iter(self._events)

    def __len__(self) -> int:
        return len(self._events)

    def append(self, batch: list[dict[str, Any]]) -> list[dict[str, Any]]:
        self._events.extend(batch)
        return list(batch)


class JsonlHistory:
    """Zero-retention durable append-only JSONL event log with byte-cursor streaming."""

    def __init__(self, path: Path, default_by: str = "server") -> None:
        self.path = path
        self.default_by = default_by
        self.seq = 0
        self.event_count = 0
        self.byte_offset = 0
        self._fd: int | None = None
        self._dir_ensured = False

    def _ensure_fd(self) -> int:
        fd = self._fd
        if fd is not None:
            return fd
        if not self._dir_ensured:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self._dir_ensured = True
        fd = os.open(str(self.path), os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o644)
        self._fd = fd
        return fd

    def close(self) -> None:
        fd = self._fd
        if fd is not None:
            self._fd = None
            try:
                os.close(fd)
            except OSError:
                pass

    def iter_from(self, byte_offset: int = 0):
        """Yield (event, new_byte_offset) starting at byte_offset."""
        if not self.path.exists():
            return
        with self.path.open("rb") as f:
            if byte_offset > 0:
                f.seek(byte_offset)
            off = byte_offset
            while True:
                line = f.readline()
                if not line:
                    break
                off += len(line)
                raw = line.strip()
                if not raw:
                    continue
                ev = _JSON_LOADS(raw)
                yield ev, off

    def __iter__(self):
        for ev, _ in self.iter_from(0):
            yield ev

    def __len__(self) -> int:
        return self.event_count

    def append(self, batch: list[dict[str, Any]]) -> list[dict[str, Any]]:
        if not batch:
            return []
        now = _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        next_seq = self.seq
        committed: list[dict[str, Any]] = []
        lines: list[str] = []
        for ev in batch:
            next_seq += 1
            env = {
                "id": secrets.token_hex(8),
                "seq": next_seq,
                "name": ev["name"],
                "occurred_at": now,
                "via": ev.get("via", "api"),
                "by": ev.get("by", self.default_by),
                "payload": ev["payload"],
            }
            lines.append(_JSON_DUMPS(env, separators=(",", ":"), ensure_ascii=False))
            committed.append(env)
        data = ("\n".join(lines) + "\n").encode("utf-8")
        fd = self._ensure_fd()
        view = memoryview(data)
        written = 0
        total = len(data)
        while written < total:
            n = os.write(fd, view[written:])
            if n <= 0:
                raise OSError("short write to jsonl event log")
            written += n
        os.fsync(fd)
        self.seq = next_seq
        self.event_count += len(committed)
        self.byte_offset += total
        return committed


# ---------- Normalization & tuple packing helpers ----------

def _norm_adres(a: Any) -> dict[str, str]:
    if not isinstance(a, dict):
        a = {}
    return {
        "straat": str(a.get("straat", "") or ""),
        "huisnummer": str(a.get("huisnummer", "") or ""),
        "postcode": str(a.get("postcode", "") or ""),
        "plaats": str(a.get("plaats", "") or ""),
    }


def _norm_klant(k: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": int(k.get("id", 0) or 0),
        "aanhef": str(k.get("aanhef", "") or ""),
        "voornaam": str(k.get("voornaam", "") or ""),
        "achternaam": str(k.get("achternaam", "") or ""),
        "telefoon": str(k.get("telefoon", "") or ""),
        "email": str(k.get("email", "") or ""),
        "bezorgAdres": _norm_adres(k.get("bezorgAdres")),
        "factuurAdres": _norm_adres(k.get("factuurAdres")),
        "betaaltype": str(k.get("betaaltype", "") or ""),
        "betaalmethodeDefaultId": int(k.get("betaalmethodeDefaultId", 0) or 0),
        "vasteKlant": bool(k.get("vasteKlant", False)),
        "menuElkeWeek": bool(k.get("menuElkeWeek", False)),
        "factuurPerEmail": bool(k.get("factuurPerEmail", False)),
        "bezorggebiedId": int(k.get("bezorggebiedId", 0) or 0),
        "volgordeRoute": int(k.get("volgordeRoute", 0) or 0),
        "opmerkingen": str(k.get("opmerkingen", "") or ""),
        "_startDatum": parse_flex_date_str(k.get("startDatum")),
        "actief": bool(k.get("actief", False)),
    }


def _klant_dto(k: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": k["id"],
        "aanhef": k["aanhef"],
        "voornaam": k["voornaam"],
        "achternaam": k["achternaam"],
        "telefoon": k["telefoon"],
        "email": k["email"],
        "bezorgAdres": k["bezorgAdres"],
        "factuurAdres": k["factuurAdres"],
        "betaaltype": k["betaaltype"],
        "betaalmethodeDefaultId": k["betaalmethodeDefaultId"],
        "vasteKlant": k["vasteKlant"],
        "menuElkeWeek": k["menuElkeWeek"],
        "factuurPerEmail": k["factuurPerEmail"],
        "bezorggebiedId": k["bezorggebiedId"],
        "volgordeRoute": k["volgordeRoute"],
        "opmerkingen": k["opmerkingen"],
        "startDatum": fmt_rfc3339(k["_startDatum"]),
        "actief": k["actief"],
    }


def _klant_event_map(k: dict[str, Any]) -> dict[str, Any]:
    d = _klant_dto(k)
    d["startDatum"] = k["_startDatum"]
    return d


def _pack_order(b: dict[str, Any]) -> tuple:
    raw_d = b.get("datum")
    d_ord = date_ord(raw_d) if type(raw_d) is str else (date_ord(str(raw_d)) if raw_d else 0)
    ok = b.get("opmerkingKeuken") or _EMPTY
    ob = b.get("opmerkingBezorger") or _EMPTY
    return (
        int(b.get("id", 0) or 0),
        int(b.get("klantId", 0) or 0),
        d_ord,
        int(b.get("producttypeId", 0) or 0),
        int(b.get("aantal", 0) or 0),
        float(b.get("prijsEuro", 0.0) or 0.0),
        bool(b.get("boxTerug", False)),
        ok if type(ok) is str else str(ok),
        ob if type(ob) is str else str(ob),
    )


def _order_dto(r: tuple) -> dict[str, Any]:
    return {
        "id": r[O_ID],
        "klantId": r[O_KID],
        "datum": ord_to_rfc(r[O_DORD]),
        "producttypeId": r[O_PID],
        "aantal": r[O_AANTAL],
        "prijsEuro": r[O_PRIJS],
        "boxTerug": r[O_BOX],
        "opmerkingKeuken": r[O_OK],
        "opmerkingBezorger": r[O_OB],
    }


def _order_event_map(r: tuple) -> dict[str, Any]:
    return {
        "id": r[O_ID],
        "klantId": r[O_KID],
        "datum": ord_to_iso(r[O_DORD]),
        "producttypeId": r[O_PID],
        "aantal": r[O_AANTAL],
        "prijsEuro": r[O_PRIJS],
        "boxTerug": r[O_BOX],
        "opmerkingKeuken": r[O_OK],
        "opmerkingBezorger": r[O_OB],
    }


def _pack_factuur(f: dict[str, Any], jm_intern: dict[str, str], meth_intern: dict[str, str]) -> tuple:
    jm_raw = f.get("jaarMaand") or _EMPTY
    jm = jm_raw if type(jm_raw) is str else str(jm_raw)
    jm = jm_intern.setdefault(jm, jm)
    meth_raw = f.get("betaalmethode") or _EMPTY
    meth = meth_raw if type(meth_raw) is str else str(meth_raw)
    meth = meth_intern.setdefault(meth, meth)
    sd = f.get("startDate")
    ed = f.get("endDate")
    bd = f.get("betaalDatum")
    return (
        int(f.get("id", 0) or 0),
        jm,
        int(f.get("klantId", 0) or 0),
        date_ord(sd) if type(sd) is str else (date_ord(str(sd)) if sd else 0),
        date_ord(ed) if type(ed) is str else (date_ord(str(ed)) if ed else 0),
        float(f.get("subtotaalEuro", 0.0) or 0.0),
        float(f.get("kortingEuro", 0.0) or 0.0),
        float(f.get("totaalEuro", 0.0) or 0.0),
        bool(f.get("betaald", False)),
        date_ord(bd) if type(bd) is str else (date_ord(str(bd)) if bd else 0),
        meth,
        bool(f.get("verstuurdPerEmail", False)),
    )


def _factuur_dto(f: tuple) -> dict[str, Any]:
    out: dict[str, Any] = {
        "id": f[F_ID],
        "jaarMaand": f[F_JM],
        "klantId": f[F_KID],
        "startDate": ord_to_rfc(f[F_SORD]),
        "endDate": ord_to_rfc(f[F_EORD]),
        "subtotaalEuro": f[F_SUB],
        "kortingEuro": f[F_KORT],
        "totaalEuro": f[F_TOT],
        "betaald": f[F_BETAALD],
        "betaalmethode": f[F_METH],
        "verstuurdPerEmail": f[F_EMAIL],
    }
    if f[F_BDORD] > 0:
        out["betaalDatum"] = ord_to_rfc(f[F_BDORD])
    return out


def _factuur_event_map(f: tuple) -> dict[str, Any]:
    return {
        "id": f[F_ID],
        "jaarMaand": f[F_JM],
        "klantId": f[F_KID],
        "startDate": ord_to_iso(f[F_SORD]),
        "endDate": ord_to_iso(f[F_EORD]),
        "subtotaalEuro": f[F_SUB],
        "kortingEuro": f[F_KORT],
        "totaalEuro": f[F_TOT],
        "betaald": f[F_BETAALD],
        "betaalDatum": ord_to_iso(f[F_BDORD]) if f[F_BDORD] > 0 else _EMPTY,
        "betaalmethode": f[F_METH],
        "verstuurdPerEmail": f[F_EMAIL],
    }


def _norm_product(p: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": int(p.get("id", 0) or 0),
        "code": str(p.get("code", "") or ""),
        "naam": str(p.get("naam", "") or ""),
        "prijsEuro": float(p.get("prijsEuro", 0.0) or 0.0),
        "isMenu": bool(p.get("isMenu", False)),
        "isKlein": bool(p.get("isKlein", False)),
        "isGratis": bool(p.get("isGratis", False)),
        "isBijgerecht": bool(p.get("isBijgerecht", False)),
        "actief": bool(p.get("actief", False)),
    }


def _norm_oude_klant(o: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": int(o.get("id", 0) or 0),
        "bronId": int(o.get("bronId", 0) or 0),
        "aanhef": str(o.get("aanhef", "") or ""),
        "voornaam": str(o.get("voornaam", "") or ""),
        "achternaam": str(o.get("achternaam", "") or ""),
        "telefoon": str(o.get("telefoon", "") or ""),
        "email": str(o.get("email", "") or ""),
        "startDatum": str(o.get("startDatum", "") or ""),
        "laatsteBestelling": str(o.get("laatsteBestelling", "") or ""),
        "opmerkingen": str(o.get("opmerkingen", "") or ""),
        "bezorgAdres": _norm_adres(o.get("bezorgAdres")),
        "factuurAdres": _norm_adres(o.get("factuurAdres")),
        "betaaltype": str(o.get("betaaltype", "") or ""),
        "factuurPerEmail": bool(o.get("factuurPerEmail", False)),
        "volgordeRoute": int(o.get("volgordeRoute", 0) or 0),
        "bezorggebiedNaam": str(o.get("bezorggebiedNaam", "") or ""),
        "menuElkeWeek": bool(o.get("menuElkeWeek", False)),
        "vasteKlant": bool(o.get("vasteKlant", False)),
        "geimporteerdKlantId": int(o.get("geimporteerdKlantId", 0) or 0),
    }


# ---------- Parallel chunked JSONL orders parser (for 5y+ 306MB logs) ----------

def _parse_orders_chunk_worker(args: tuple[str, int, int]) -> tuple[int, int, list[tuple], list[tuple]]:
    path_str, start, end = args
    seq_max = 0
    count = 0
    meta_events: list[tuple] = []
    ops: list[tuple] = []
    local_str_ord: dict[str, int] = {"": 0}
    from_iso = _dt.date.fromisoformat
    loads = _JSON_LOADS

    with open(path_str, "rb") as f:
        if start > 0:
            f.seek(start)
            f.readline()  # discard partial line straddling chunk boundary
        pos = f.tell()
        while pos < end:
            line = f.readline()
            if not line:
                break
            pos += len(line)
            raw = line.strip()
            if not raw:
                continue
            ev = loads(raw)
            count += 1
            ev_seq = ev.get("seq")
            if ev_seq:
                si = int(ev_seq)
                if si > seq_max:
                    seq_max = si
            name = ev["name"]
            if name == "bestelling.saved":
                b = ev["payload"]["b"]
                ds = b.get("datum") or ""
                d_ord = local_str_ord.get(ds)
                if d_ord is None:
                    try:
                        d_ord = from_iso(ds[:10]).toordinal() if len(ds) >= 10 else 0
                    except ValueError:
                        d_ord = 0
                    if len(local_str_ord) < 4096:
                        local_str_ord[ds] = d_ord
                ops.append((0, (
                    int(b.get("id", 0) or 0),
                    int(b.get("klantId", 0) or 0),
                    d_ord,
                    int(b.get("producttypeId", 0) or 0),
                    int(b.get("aantal", 0) or 0),
                    float(b.get("prijsEuro", 0.0) or 0.0),
                    bool(b.get("boxTerug", False)),
                    b.get("opmerkingKeuken") or _EMPTY,
                    b.get("opmerkingBezorger") or _EMPTY,
                )))
            elif name == "bestelling.removed":
                ops.append((1, int(ev["payload"]["id"])))
            elif name == "bestellingen.week":
                p = ev["payload"]
                dels = [int(x) for x in (p.get("verwijderd") or ())]
                rows = []
                for b in p.get("regels") or ():
                    ds = b.get("datum") or ""
                    d_ord = local_str_ord.get(ds)
                    if d_ord is None:
                        try:
                            d_ord = from_iso(ds[:10]).toordinal() if len(ds) >= 10 else 0
                        except ValueError:
                            d_ord = 0
                        if len(local_str_ord) < 4096:
                            local_str_ord[ds] = d_ord
                    rows.append((
                        int(b.get("id", 0) or 0),
                        int(b.get("klantId", 0) or 0),
                        d_ord,
                        int(b.get("producttypeId", 0) or 0),
                        int(b.get("aantal", 0) or 0),
                        float(b.get("prijsEuro", 0.0) or 0.0),
                        bool(b.get("boxTerug", False)),
                        b.get("opmerkingKeuken") or _EMPTY,
                        b.get("opmerkingBezorger") or _EMPTY,
                    ))
                ops.append((2, dels, rows))
            elif name in _META_ADD or name in _META_DEL:
                meta_events.append((ev,))
    return seq_max, count, meta_events, ops


# ---------- State containers & incremental reducers ----------

def _empty_root() -> dict[str, Any]:
    return {
        "bedrijf": {},
        "producten": {},
        "staffels": {},
        "gebieden": {},
        "bezorgers": {},
        "bezorgerGeb": {},
        "betaalmethoden": {},
        "klanten": {},
        "recepten": {},
        "weekmenus": {},
        "weekmenuFixed": {},
        "weekmenuDag": {},
        "weekmenuLegacy": {},
        "nextKlantID": 0,
    }


def _update_root(state: dict[str, Any], event: dict[str, Any]) -> tuple[bool, bool]:
    """Return (klanten_changed, meta_changed)."""
    name = event["name"]
    p = event["payload"]
    if name == "klant.saved":
        k = _norm_klant(p["k"])
        state["klanten"][k["id"]] = k
        if k["id"] > state["nextKlantID"]:
            state["nextKlantID"] = k["id"]
        return True, False
    if name == "klant.gearchiveerd":
        kid = int(p["id"])
        if kid in state["klanten"]:
            state["klanten"][kid]["actief"] = False
            return True, False
        return False, False
    if name == "bedrijf.saved":
        state["bedrijf"] = p.get("b", {})
        return False, True
    if name == "product.saved":
        prod = _norm_product(p["p"])
        state["producten"][prod["id"]] = prod
        return False, True
    if name == "product.removed":
        state["producten"].pop(int(p["id"]), None)
        return False, True
    if name == "staffel.saved":
        s = p["k"]
        sid = int(s["id"])
        state["staffels"][sid] = {
            "id": sid,
            "bestellingenPerMaand": int(s.get("bestellingenPerMaand", 0) or 0),
            "kortingEuro": float(s.get("kortingEuro", 0.0) or 0.0),
        }
        return False, True
    if name == "gebied.saved":
        g = p["g"]
        gid = int(g["id"])
        state["gebieden"][gid] = {
            "id": gid,
            "naam": str(g.get("naam", "") or ""),
            "volgordeGebied": int(g.get("volgordeGebied", 0) or 0),
        }
        return False, True
    if name == "bezorger.saved":
        b = p["b"]
        bid = int(b["id"])
        state["bezorgers"][bid] = {"id": bid, "naam": str(b.get("naam", "") or "")}
        return False, True
    if name == "bezorger.gebieden":
        state["bezorgerGeb"][int(p["bezorgerId"])] = [int(x) for x in (p.get("gebiedIds") or [])]
        return False, True
    if name == "betaalmethode.saved":
        b = p["b"]
        bid = int(b["id"])
        state["betaalmethoden"][bid] = {
            "id": bid,
            "naam": str(b.get("naam", "") or ""),
            "actief": bool(b.get("actief", False)),
        }
        return False, True
    if name == "recept.saved":
        r = p["r"]
        rid = int(r["id"])
        state["recepten"][rid] = {
            "id": rid,
            "naam": str(r.get("naam", "") or ""),
            "omschrijving": str(r.get("omschrijving", "") or ""),
            "actief": bool(r.get("actief", False)),
        }
        return False, True
    if name == "weekmenu.saved":
        ws = str(p.get("weekStart", ""))[:10]
        state["weekmenus"][ws] = str(p.get("notitie", "") or "")
        state["weekmenuFixed"][ws] = (int(p.get("a", 0) or 0), int(p.get("b", 0) or 0))
        dag_map: dict[int, int] = {}
        dag_raw = p.get("dag")
        if isinstance(dag_raw, dict):
            for k, rid in dag_raw.items():
                try:
                    wd = int(k)
                    rid_i = int(rid or 0)
                    if rid_i > 0:
                        dag_map[wd] = rid_i
                except (TypeError, ValueError):
                    pass
        elif isinstance(dag_raw, list):
            for x in dag_raw:
                wd = int(x.get("weekday", 0) or 0)
                rid_i = int(x.get("receptId", 0) or 0)
                if wd > 0 and rid_i > 0:
                    dag_map[wd] = rid_i
        state["weekmenuDag"][ws] = dag_map
        return False, True
    if name == "weekmenu.legacy":
        ws = str(p.get("weekStart", ""))[:10]
        wd = int(p.get("weekday", 0) or 0)
        slot = str(p.get("slot", "") or "").strip().upper()
        rid = int(p.get("receptId", 0) or 0)
        lst = state["weekmenuLegacy"].setdefault(ws, [])
        updated = False
        for i, item in enumerate(lst):
            if item["weekday"] == wd and item["slot"] == slot:
                if rid == 0:
                    lst.pop(i)
                else:
                    item["receptId"] = rid
                updated = True
                break
        if not updated and rid > 0:
            lst.append({"weekStart": ws, "weekday": wd, "slot": slot, "receptId": rid})
        return False, True
    if name == "weekmenu.cleared":
        ws = str(p.get("weekStart", ""))[:10]
        state["weekmenus"].pop(ws, None)
        state["weekmenuFixed"].pop(ws, None)
        state["weekmenuDag"].pop(ws, None)
        state["weekmenuLegacy"].pop(ws, None)
        return False, True
    return False, False


def _empty_auth() -> dict[str, Any]:
    return {"usersByName": {}, "usersByID": {}, "sessions": {}}


def _update_auth(state: dict[str, Any], event: dict[str, Any]) -> None:
    name = event["name"]
    p = event["payload"]
    if name == "auth.user_created":
        u = {
            "id": int(p["id"]),
            "username": str(p["username"]),
            "name": str(p.get("name", "")),
            "role": str(p.get("role", "")),
            "hash": str(p.get("hash", "")),
            "active": bool(p.get("active", True)),
        }
        state["usersByName"][u["username"]] = u
        state["usersByID"][u["id"]] = u
    elif name == "auth.session_started":
        tok = str(p.get("token", ""))
        uid = int(p.get("userId", 0) or 0)
        if tok and uid > 0:
            state["sessions"][tok] = uid
    elif name == "auth.session_ended":
        state["sessions"].pop(str(p.get("token", "")), None)


def _apply_meta(meta: dict[str, Any], event: dict[str, Any]) -> None:
    name = event["name"]
    if name in _META_ADD or name in _META_DEL:
        if event.get("via") == "account":
            return
        p = event.get("payload")
        if not isinstance(p, dict) or "name" not in p:
            return
        kind = _META_ADD.get(name)
        if kind:
            meta[kind][p["name"]] = p
        else:
            meta[_META_DEL[name]].pop(p["name"], None)


# ---------- Pure-Python OOXML .xlsx Writer (stdlib zipfile) ----------

_CONTENT_TYPES_XML = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
    '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
    '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
    '<Default Extension="xml" ContentType="application/xml"/>'
    '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
    '<Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
    '<Override PartName="/xl/worksheets/sheet2.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
    '<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>'
    '</Types>'
)

_ROOT_RELS_XML = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
    '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
    '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>'
    '</Relationships>'
)

_WORKBOOK_XML = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
    '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
    'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
    '<sheets>'
    '<sheet name="Facturen" sheetId="1" r:id="rId1"/>'
    '<sheet name="Export-info" sheetId="2" r:id="rId2"/>'
    '</sheets>'
    '</workbook>'
)

_WORKBOOK_RELS_XML = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
    '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
    '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>'
    '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet2.xml"/>'
    '<Relationship Id="rId3" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>'
    '</Relationships>'
)

_STYLES_XML = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
    '<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
    '<fonts count="2">'
    '<font><sz val="11"/><name val="Calibri"/></font>'
    '<font><b/><sz val="11"/><color rgb="FF1A1408"/><name val="Calibri"/></font>'
    '</fonts>'
    '<fills count="3">'
    '<fill><patternFill patternType="none"/></fill>'
    '<fill><patternFill patternType="gray125"/></fill>'
    '<fill><patternFill patternType="solid"><fgColor rgb="FFC4A35A"/></patternFill></fill>'
    '</fills>'
    '<borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders>'
    '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>'
    '<cellXfs count="3">'
    '<xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>'
    '<xf numFmtId="0" fontId="1" fillId="2" borderId="0" xfId="0" applyFont="1" applyFill="1"/>'
    '<xf numFmtId="4" fontId="0" fillId="0" borderId="0" xfId="0" applyNumberFormat="1"/>'
    '</cellXfs>'
    '</styleSheet>'
)


def _xml_esc(s: str) -> str:
    if not s:
        return ""
    if s.isascii() and s.isprintable() and "&" not in s and "<" not in s and ">" not in s and '"' not in s and "'" not in s:
        return s
    return s.translate(_XML_TRANS)


def _num_txt(val: float) -> str:
    return str(int(val)) if float(val).is_integer() else repr(val)


def _ja_nee(b: bool) -> str:
    return "ja" if b else "nee"


def build_facturen_xlsx(
    rijen: list[tuple[tuple, str, str, str]],
    van: str,
    tot: str,
    alleen_open: bool,
) -> bytes:
    headers = (
        "Factuur-ID", "Jaar-maand", "Klant-ID", "Klant", "Betaaltype", "Plaats",
        "Periode van", "Periode tot",
        "Subtotaal EUR", "Korting EUR", "Totaal EUR",
        "Betaald", "Betaaldatum", "Betaalmethode", "E-mail verstuurd",
    )
    parts: list[str] = [
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData><row r="1">'
    ]
    for c, h in enumerate(headers):
        parts.append(
            f'<c r="{_COL_LETTERS[c]}1" s="1" t="inlineStr"><is><t xml:space="preserve">{h}</t></is></c>'
        )
    parts.append("</row>")

    esc = _xml_esc
    append = parts.append
    som_open = 0.0
    som_totaal = 0.0
    som_korting = 0.0

    for i, (f, k_naam, bt, plaats) in enumerate(rijen, 2):
        rs = str(i)
        tot_v = f[F_TOT]
        kort_v = f[F_KORT]
        sub_v = f[F_SUB]
        bet = f[F_BETAALD]
        som_totaal += tot_v
        som_korting += kort_v
        if not bet:
            som_open += tot_v
        bd_str = ord_to_iso(f[F_BDORD]) if f[F_BDORD] > 0 else _EMPTY
        append(
            f'<row r="{rs}">'
            f'<c r="A{rs}"><v>{f[F_ID]}</v></c>'
            f'<c r="B{rs}" t="inlineStr"><is><t xml:space="preserve">{f[F_JM]}</t></is></c>'
            f'<c r="C{rs}"><v>{f[F_KID]}</v></c>'
            f'<c r="D{rs}" t="inlineStr"><is><t xml:space="preserve">{esc(k_naam)}</t></is></c>'
            f'<c r="E{rs}" t="inlineStr"><is><t xml:space="preserve">{esc(bt)}</t></is></c>'
            f'<c r="F{rs}" t="inlineStr"><is><t xml:space="preserve">{esc(plaats)}</t></is></c>'
            f'<c r="G{rs}" t="inlineStr"><is><t xml:space="preserve">{ord_to_iso(f[F_SORD])}</t></is></c>'
            f'<c r="H{rs}" t="inlineStr"><is><t xml:space="preserve">{ord_to_iso(f[F_EORD])}</t></is></c>'
            f'<c r="I{rs}" s="2"><v>{_num_txt(sub_v)}</v></c>'
            f'<c r="J{rs}" s="2"><v>{_num_txt(kort_v)}</v></c>'
            f'<c r="K{rs}" s="2"><v>{_num_txt(tot_v)}</v></c>'
            f'<c r="L{rs}" t="inlineStr"><is><t xml:space="preserve">{"ja" if bet else "nee"}</t></is></c>'
            f'<c r="M{rs}" t="inlineStr"><is><t xml:space="preserve">{bd_str}</t></is></c>'
            f'<c r="N{rs}" t="inlineStr"><is><t xml:space="preserve">{esc(f[F_METH])}</t></is></c>'
            f'<c r="O{rs}" t="inlineStr"><is><t xml:space="preserve">{"ja" if f[F_EMAIL] else "nee"}</t></is></c>'
            f'</row>'
        )

    tr = len(rijen) + 3
    for offset, (label, val) in enumerate((
        ("Som korting EUR", som_korting),
        ("Som totaal EUR", som_totaal),
        ("Som open EUR", som_open),
    )):
        rs = str(tr + offset)
        append(
            f'<row r="{rs}">'
            f'<c r="J{rs}" t="inlineStr"><is><t xml:space="preserve">{label}</t></is></c>'
            f'<c r="K{rs}" s="2"><v>{_num_txt(val)}</v></c>'
            f'</row>'
        )
    append("</sheetData></worksheet>")
    sheet1 = "".join(parts)

    meta_pairs = (
        ("Export", "Facturen"),
        ("Gegenereerd", _dt.datetime.now().strftime("%Y-%m-%d %H:%M")),
        ("Periode-filter van", van),
        ("Periode-filter tot", tot),
        ("Alleen open", _ja_nee(alleen_open)),
        ("Filter-logica", "Facturen waarvan de periode overlapt met [van, tot] (op einddatum in bereik als van/tot gezet)"),
        ("Aantal facturen", str(len(rijen))),
        ("Som totaal EUR", f"{som_totaal:.2f}"),
        ("Som open EUR", f"{som_open:.2f}"),
    )
    mparts = [
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData>'
    ]
    for i, (k, v) in enumerate(meta_pairs, 1):
        rs = str(i)
        mparts.append(
            f'<row r="{rs}">'
            f'<c r="A{rs}" s="1" t="inlineStr"><is><t xml:space="preserve">{esc(k)}</t></is></c>'
            f'<c r="B{rs}" t="inlineStr"><is><t xml:space="preserve">{esc(v)}</t></is></c>'
            f'</row>'
        )
    mparts.append("</sheetData></worksheet>")
    sheet2 = "".join(mparts)

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=1) as zf:
        zf.writestr("[Content_Types].xml", _CONTENT_TYPES_XML)
        zf.writestr("_rels/.rels", _ROOT_RELS_XML)
        zf.writestr("xl/workbook.xml", _WORKBOOK_XML)
        zf.writestr("xl/_rels/workbook.xml.rels", _WORKBOOK_RELS_XML)
        zf.writestr("xl/styles.xml", _STYLES_XML)
        zf.writestr("xl/worksheets/sheet1.xml", sheet1)
        zf.writestr("xl/worksheets/sheet2.xml", sheet2)
    return buf.getvalue()


# ---------- Home dir resolution & password check ----------

def resolve_home_dir(input_path: str | Path) -> Path:
    clean = Path(input_path).resolve()
    if (clean / "events.jsonl").exists() or (clean / "sub").is_dir():
        return clean
    nested = clean / "home"
    if (nested / "events.jsonl").exists() or (nested / "sub").is_dir():
        return nested
    return clean


def verify_password_hash(stored: str, password: str) -> bool:
    parts = (stored or "").split("$")
    if len(parts) != 3 or parts[0] != "sha256":
        return False
    salt = parts[1]
    want_hex = parts[2].lower()
    got_hex = hashlib.sha256((salt + password).encode("utf-8")).hexdigest()
    return hmac.compare_digest(got_hex, want_hex)


# ---------- self.py Executor & VeldtStore ----------

class _VeldtExecutor:
    def __init__(self, store: "VeldtStore") -> None:
        self.store = store

    def read(self, spec: dict[str, Any], _history: Any, args: tuple[Any, ...]) -> Any:
        op_name = spec["name"]
        payload = args[0] if args else {}
        return self.store._exec_read(op_name, payload)

    def act(self, spec: dict[str, Any], _history: Any, args: tuple[Any, ...]) -> tuple[Any, list[dict[str, Any]]]:
        op_name = spec["name"]
        payload = args[0] if args else {}
        return self.store._exec_write(op_name, payload)


READ_OPS = (
    "ListProducttypen",
    "ListKlanten",
    "GetKlant",
    "ListOudeKlanten",
    "ListBestellingen",
    "GetWeekbestellingen",
    "GetWeekstatistiek",
    "KookLijst",
    "RouteLijst",
    "ListFacturen",
    "ExportFacturenExcel",
)

WRITE_OPS = (
    "SaveBestelling",
    "DeleteBestelling",
    "SaveWeekbestellingen",
    "GenereerFacturenVoorDatum",
    "MarkeerFactuurBetaald",
    "SaveKlant",
)


def _wrap_data_json(result: Any) -> bytes:
    return (
        b'{"data":'
        + _JSON_DUMPS(result, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
        + b"}"
    )


class VeldtStore:
    """High-performance pure-Python event-log store routed through self.py."""

    def __init__(self, home_input: str | Path) -> None:
        self.home_dir = resolve_home_dir(home_input)
        self.lock = RWLock()

        self.root_hist = JsonlHistory(self.home_dir / "events.jsonl", default_by="server")
        self.auth_hist = JsonlHistory(self.home_dir / "sub" / "auth" / "events.jsonl", default_by="auth")
        self.archive_hist = JsonlHistory(self.home_dir / "sub" / "archive" / "events.jsonl", default_by="server")
        self.orders_hist = JsonlHistory(self.home_dir / "sub" / "orders" / "events.jsonl", default_by="server")
        self.facturen_hist = JsonlHistory(self.home_dir / "sub" / "facturen" / "events.jsonl", default_by="server")

        # Domain state + compact secondary indexes.
        self.root = _empty_root()
        self.auth = _empty_auth()
        self.oude_klanten: dict[int, dict[str, Any]] = {}
        self.next_archive_id = 0

        self.orders_by_id: dict[int, tuple] = {}
        self.orders_by_day: dict[int, dict[int, tuple]] = {}
        self.orders_by_klant_week: dict[tuple[int, int], dict[int, tuple]] = {}
        self.klant_weeks: dict[int, set[int]] = {}
        self.next_order_id = 0

        self.facturen_by_id: dict[int, tuple] = {}
        self.facturen_by_klant_period: set[tuple[int, int, int]] = set()
        self.facturen_by_klant: dict[int, list[tuple[int, int]]] = {}
        self.next_factuur_id = 0
        self._jm_intern: dict[str, str] = {"": ""}
        self._meth_intern: dict[str, str] = {"": ""}

        # Fine-grained dependency version counters.
        self._root_meta_ver = 0
        self._klanten_ver = 0
        self._archive_ver = 0
        self._orders_ver = 0
        self._orders_day_ver: dict[int, int] = {}
        self._orders_week_ver: dict[int, int] = {}
        self._orders_kw_ver: dict[tuple[int, int], int] = {}
        self._facturen_ver = 0

        # Lazy derived caches.
        self._klanten_cache_ver = -1
        self._klanten_all_idx: list[tuple[dict[str, Any], dict[str, Any], str]] = []
        self._klanten_active_idx: list[tuple[dict[str, Any], dict[str, Any], str]] = []
        self._klanten_active_raw: list[dict[str, Any]] = []

        self._archive_cache_ver = -1
        self._archive_idx: list[tuple[dict[str, Any], str, str, str, bool, int, str]] = []

        self._facturen_cache_ver = -1
        self._facturen_all_sorted: list[tuple] = []
        self._facturen_open_sorted: list[tuple] = []
        self._facturen_export_sorted: list[tuple] = []
        self._facturen_export_eords: list[int] = []

        self._weekmenu_cache_ver = -1
        self._weekmenu_tw_cache: dict[str, list[dict[str, Any]]] = {}
        self._week_omzet_cache: dict[int, tuple[int, float]] = {}

        # Pre-encoded response byte LRU cache.
        self._resp_cache = ByteLRU(max_entries=2048)

        # Single-pass cold load + fold for all 5 streams.
        self.root_self = self._load_root()
        self.auth_self = self._load_auth()
        self.archive_self = self._load_archive()
        self.facturen_self = self._load_facturen()
        self.orders_self = self._load_orders()

        # In-memory Self router registering all views & commands without writing to events.jsonl.
        self._router = Self(InMemoryHistory(), execute=_VeldtExecutor(self), by="server")
        for op in READ_OPS:
            self._router.make("view", op, f"Veldt read view {op}", f"veldt_views:{op}")
        for op in WRITE_OPS:
            self._router.make("command", op, f"Veldt write command {op}", f"veldt_views:{op}")

        # Freeze long-lived initial tuples/dicts out of cyclic GC scans.
        gc.collect()
        if hasattr(gc, "freeze"):
            gc.freeze()

    def close(self) -> None:
        for h in (self.root_hist, self.auth_hist, self.archive_hist, self.orders_hist, self.facturen_hist):
            h.close()

    # ---------- Single-pass cold loaders ----------

    def _load_root(self) -> Self:
        meta = {"commands": {}, "views": {}, "intents": {}}
        seq = 0
        count = 0
        off = 0
        for ev, new_off in self.root_hist.iter_from(0):
            count += 1
            off = new_off
            ev_seq = ev.get("seq")
            if ev_seq:
                si = int(ev_seq)
                if si > seq:
                    seq = si
            _apply_meta(meta, ev)
            _update_root(self.root, ev)
        self.root_hist.seq = seq
        self.root_hist.event_count = count
        self.root_hist.byte_offset = off
        state = {"events": count, **meta}
        return Self(self.root_hist, by="server", _precomputed_state=state, _cursor=off)

    def _load_auth(self) -> Self:
        meta = {"commands": {}, "views": {}, "intents": {}}
        seq = 0
        count = 0
        off = 0
        for ev, new_off in self.auth_hist.iter_from(0):
            count += 1
            off = new_off
            ev_seq = ev.get("seq")
            if ev_seq:
                si = int(ev_seq)
                if si > seq:
                    seq = si
            _apply_meta(meta, ev)
            _update_auth(self.auth, ev)
        self.auth_hist.seq = seq
        self.auth_hist.event_count = count
        self.auth_hist.byte_offset = off
        state = {"events": count, **meta}
        return Self(self.auth_hist, by="auth", _precomputed_state=state, _cursor=off)

    def _load_archive(self) -> Self:
        meta = {"commands": {}, "views": {}, "intents": {}}
        seq = 0
        count = 0
        off = 0
        oude = self.oude_klanten
        max_id = 0
        for ev, new_off in self.archive_hist.iter_from(0):
            count += 1
            off = new_off
            ev_seq = ev.get("seq")
            if ev_seq:
                si = int(ev_seq)
                if si > seq:
                    seq = si
            _apply_meta(meta, ev)
            if ev["name"] == "oudeklant.saved":
                o = _norm_oude_klant(ev["payload"]["o"])
                oude[o["id"]] = o
                if o["id"] > max_id:
                    max_id = o["id"]
        self.next_archive_id = max_id
        self.archive_hist.seq = seq
        self.archive_hist.event_count = count
        self.archive_hist.byte_offset = off
        state = {"events": count, **meta}
        return Self(self.archive_hist, by="server", _precomputed_state=state, _cursor=off)

    def _load_facturen(self) -> Self:
        meta = {"commands": {}, "views": {}, "intents": {}}
        seq = 0
        count = 0
        off = 0
        jm_i = self._jm_intern
        m_i = self._meth_intern
        for ev, new_off in self.facturen_hist.iter_from(0):
            count += 1
            off = new_off
            ev_seq = ev.get("seq")
            if ev_seq:
                si = int(ev_seq)
                if si > seq:
                    seq = si
            _apply_meta(meta, ev)
            name = ev["name"]
            if name == "factuur.made":
                ft = _pack_factuur(ev["payload"]["f"], jm_i, m_i)
                self._index_factuur_put(ft, rebuild_period=True)
            elif name == "factuur.paid":
                p = ev["payload"]
                self._index_factuur_pay(int(p["id"]), str(p.get("methode", "") or ""), p.get("datum"))
            elif name == "factuur.email":
                p = ev["payload"]
                self._index_factuur_email(int(p["id"]), bool(p.get("verstuurd", False)))
        self.facturen_hist.seq = seq
        self.facturen_hist.event_count = count
        self.facturen_hist.byte_offset = off
        state = {"events": count, **meta}
        return Self(self.facturen_hist, by="server", _precomputed_state=state, _cursor=off)

    def _load_orders(self) -> Self:
        path = self.orders_hist.path
        meta = {"commands": {}, "views": {}, "intents": {}}
        if not path.exists():
            return Self(self.orders_hist, by="server", _precomputed_state={"events": 0, **meta}, _cursor=0)

        fsize = path.stat().st_size
        if fsize >= _PARALLEL_PARSE_THRESHOLD and os.name == "posix":
            return self._load_orders_parallel(path, fsize, meta)

        seq = 0
        count = 0
        off = 0
        by_id = self.orders_by_id
        by_day = self.orders_by_day
        by_kw = self.orders_by_klant_week
        kw_sets = self.klant_weeks
        max_id = 0
        pack = _pack_order
        ws_fn = ord_week_start

        for ev, new_off in self.orders_hist.iter_from(0):
            count += 1
            off = new_off
            ev_seq = ev.get("seq")
            if ev_seq:
                si = int(ev_seq)
                if si > seq:
                    seq = si
            name = ev["name"]
            if name == "bestelling.saved":
                r = pack(ev["payload"]["b"])
                oid = r[O_ID]
                old = by_id.get(oid)
                if old is not None:
                    self._remove_order_from_indexes(old)
                by_id[oid] = r
                if oid > max_id:
                    max_id = oid
                d_ord = r[O_DORD]
                db = by_day.get(d_ord)
                if db is None:
                    by_day[d_ord] = {oid: r}
                else:
                    db[oid] = r
                kid = r[O_KID]
                ws_ord = ws_fn(d_ord) if d_ord > 0 else 0
                kw = (kid, ws_ord)
                kb = by_kw.get(kw)
                if kb is None:
                    by_kw[kw] = {oid: r}
                    ks = kw_sets.get(kid)
                    if ks is None:
                        kw_sets[kid] = {ws_ord}
                    else:
                        ks.add(ws_ord)
                else:
                    kb[oid] = r
            elif name == "bestelling.removed":
                oid = int(ev["payload"]["id"])
                old = by_id.pop(oid, None)
                if old is not None:
                    self._remove_order_from_indexes(old)
            elif name == "bestellingen.week":
                p = ev["payload"]
                for oid_raw in p.get("verwijderd") or ():
                    oid = int(oid_raw)
                    old = by_id.pop(oid, None)
                    if old is not None:
                        self._remove_order_from_indexes(old)
                for rj in p.get("regels") or ():
                    r = pack(rj)
                    oid = r[O_ID]
                    old = by_id.get(oid)
                    if old is not None:
                        self._remove_order_from_indexes(old)
                    by_id[oid] = r
                    if oid > max_id:
                        max_id = oid
                    d_ord = r[O_DORD]
                    db = by_day.get(d_ord)
                    if db is None:
                        by_day[d_ord] = {oid: r}
                    else:
                        db[oid] = r
                    kid = r[O_KID]
                    ws_ord = ws_fn(d_ord) if d_ord > 0 else 0
                    kw = (kid, ws_ord)
                    kb = by_kw.get(kw)
                    if kb is None:
                        by_kw[kw] = {oid: r}
                        ks = kw_sets.get(kid)
                        if ks is None:
                            kw_sets[kid] = {ws_ord}
                        else:
                            ks.add(ws_ord)
                    else:
                        kb[oid] = r
            else:
                _apply_meta(meta, ev)

        self.next_order_id = max_id
        self.orders_hist.seq = seq
        self.orders_hist.event_count = count
        self.orders_hist.byte_offset = off
        state = {"events": count, **meta}
        return Self(self.orders_hist, by="server", _precomputed_state=state, _cursor=off)

    def _load_orders_parallel(self, path: Path, fsize: int, meta: dict[str, Any]) -> Self:
        ncpu = os.cpu_count() or 4
        workers = min(8, max(2, ncpu // 2))
        chunk = (fsize + workers - 1) // workers
        tasks = []
        path_str = str(path)
        for i in range(workers):
            s = i * chunk
            e = min(fsize, s + chunk)
            if s < e:
                tasks.append((path_str, s, e))

        ctx = _mp.get_context("fork")
        with ctx.Pool(processes=len(tasks)) as pool:
            results = pool.map(_parse_orders_chunk_worker, tasks)

        seq = 0
        count = 0
        by_id = self.orders_by_id
        by_day = self.orders_by_day
        by_kw = self.orders_by_klant_week
        kw_sets = self.klant_weeks
        max_id = 0
        ws_fn = ord_week_start

        for s_max, c_part, m_evs, ops in results:
            if s_max > seq:
                seq = s_max
            count += c_part
            for (ev,) in m_evs:
                _apply_meta(meta, ev)
            for op in ops:
                kind = op[0]
                if kind == 0:
                    r = op[1]
                    oid = r[O_ID]
                    old = by_id.get(oid)
                    if old is not None:
                        self._remove_order_from_indexes(old)
                    by_id[oid] = r
                    if oid > max_id:
                        max_id = oid
                    d_ord = r[O_DORD]
                    db = by_day.get(d_ord)
                    if db is None:
                        by_day[d_ord] = {oid: r}
                    else:
                        db[oid] = r
                    kid = r[O_KID]
                    ws_ord = ws_fn(d_ord) if d_ord > 0 else 0
                    kw = (kid, ws_ord)
                    kb = by_kw.get(kw)
                    if kb is None:
                        by_kw[kw] = {oid: r}
                        ks = kw_sets.get(kid)
                        if ks is None:
                            kw_sets[kid] = {ws_ord}
                        else:
                            ks.add(ws_ord)
                    else:
                        kb[oid] = r
                elif kind == 1:
                    old = by_id.pop(op[1], None)
                    if old is not None:
                        self._remove_order_from_indexes(old)
                else:
                    for oid in op[1]:
                        old = by_id.pop(oid, None)
                        if old is not None:
                            self._remove_order_from_indexes(old)
                    for r in op[2]:
                        oid = r[O_ID]
                        old = by_id.get(oid)
                        if old is not None:
                            self._remove_order_from_indexes(old)
                        by_id[oid] = r
                        if oid > max_id:
                            max_id = oid
                        d_ord = r[O_DORD]
                        db = by_day.get(d_ord)
                        if db is None:
                            by_day[d_ord] = {oid: r}
                        else:
                            db[oid] = r
                        kid = r[O_KID]
                        ws_ord = ws_fn(d_ord) if d_ord > 0 else 0
                        kw = (kid, ws_ord)
                        kb = by_kw.get(kw)
                        if kb is None:
                            by_kw[kw] = {oid: r}
                            ks = kw_sets.get(kid)
                            if ks is None:
                                kw_sets[kid] = {ws_ord}
                            else:
                                ks.add(ws_ord)
                        else:
                            kb[oid] = r

        self.next_order_id = max_id
        self.orders_hist.seq = seq
        self.orders_hist.event_count = count
        self.orders_hist.byte_offset = fsize
        state = {"events": count, **meta}
        return Self(self.orders_hist, by="server", _precomputed_state=state, _cursor=fsize)

    # ---------- Incremental index maintenance ----------

    def _remove_order_from_indexes(self, old: tuple) -> None:
        oid = old[O_ID]
        d_ord = old[O_DORD]
        db = self.orders_by_day.get(d_ord)
        if db is not None:
            db.pop(oid, None)
        kid = old[O_KID]
        ws_ord = ord_week_start(d_ord) if d_ord > 0 else 0
        kb = self.orders_by_klant_week.get((kid, ws_ord))
        if kb is not None:
            kb.pop(oid, None)

    def _put_order(self, r: tuple, bump_versions: bool = True) -> None:
        oid = r[O_ID]
        old = self.orders_by_id.get(oid)
        if old is not None:
            self._remove_order_from_indexes(old)
            if bump_versions:
                self._bump_order_loc(old[O_KID], old[O_DORD])
        self.orders_by_id[oid] = r
        if oid > self.next_order_id:
            self.next_order_id = oid
        d_ord = r[O_DORD]
        db = self.orders_by_day.get(d_ord)
        if db is None:
            self.orders_by_day[d_ord] = {oid: r}
        else:
            db[oid] = r
        kid = r[O_KID]
        ws_ord = ord_week_start(d_ord) if d_ord > 0 else 0
        kw = (kid, ws_ord)
        kb = self.orders_by_klant_week.get(kw)
        if kb is None:
            self.orders_by_klant_week[kw] = {oid: r}
            ks = self.klant_weeks.get(kid)
            if ks is None:
                self.klant_weeks[kid] = {ws_ord}
            else:
                ks.add(ws_ord)
        else:
            kb[oid] = r
        if bump_versions:
            self._bump_order_loc(kid, d_ord)
            self._orders_ver += 1

    def _del_order(self, oid: int, bump_versions: bool = True) -> None:
        old = self.orders_by_id.pop(oid, None)
        if old is not None:
            self._remove_order_from_indexes(old)
            if bump_versions:
                self._bump_order_loc(old[O_KID], old[O_DORD])
                self._orders_ver += 1

    def _bump_order_loc(self, kid: int, d_ord: int) -> None:
        self._orders_day_ver[d_ord] = self._orders_day_ver.get(d_ord, 0) + 1
        ws_ord = ord_week_start(d_ord) if d_ord > 0 else 0
        self._orders_week_ver[ws_ord] = self._orders_week_ver.get(ws_ord, 0) + 1
        kw = (kid, ws_ord)
        self._orders_kw_ver[kw] = self._orders_kw_ver.get(kw, 0) + 1

    def _index_factuur_put(self, ft: tuple, rebuild_period: bool = True) -> None:
        fid = ft[F_ID]
        self.facturen_by_id[fid] = ft
        if fid > self.next_factuur_id:
            self.next_factuur_id = fid
        if rebuild_period:
            kid = ft[F_KID]
            s_ord = ft[F_SORD]
            e_ord = ft[F_EORD]
            self.facturen_by_klant_period.add((kid, s_ord, e_ord))
            lst = self.facturen_by_klant.get(kid)
            pair = (s_ord, e_ord)
            if lst is None:
                self.facturen_by_klant[kid] = [pair]
            else:
                lst.append(pair)

    def _index_factuur_pay(self, fid: int, methode: str, datum_raw: Any) -> None:
        old = self.facturen_by_id.get(fid)
        if old is None:
            return
        meth = self._meth_intern.setdefault(methode, methode)
        bd_ord = date_ord(datum_raw) if type(datum_raw) is str else (date_ord(str(datum_raw)) if datum_raw else 0)
        if bd_ord <= 0:
            bd_ord = old[F_BDORD]
        self.facturen_by_id[fid] = (
            old[F_ID], old[F_JM], old[F_KID], old[F_SORD], old[F_EORD],
            old[F_SUB], old[F_KORT], old[F_TOT], True, bd_ord, meth, old[F_EMAIL],
        )

    def _index_factuur_email(self, fid: int, verstuurd: bool) -> None:
        old = self.facturen_by_id.get(fid)
        if old is None:
            return
        self.facturen_by_id[fid] = (
            old[F_ID], old[F_JM], old[F_KID], old[F_SORD], old[F_EORD],
            old[F_SUB], old[F_KORT], old[F_TOT], old[F_BETAALD], old[F_BDORD], old[F_METH], verstuurd,
        )

    # ---------- Derived sorted caches ----------

    def _ensure_klanten_cache(self) -> None:
        if self._klanten_cache_ver == self._klanten_ver:
            return
        rows = sorted(
            self.root["klanten"].values(),
            key=lambda r: (r["achternaam"], r["voornaam"], r["id"]),
        )
        all_idx: list[tuple[dict[str, Any], dict[str, Any], str]] = []
        act_idx: list[tuple[dict[str, Any], dict[str, Any], str]] = []
        act_raw: list[dict[str, Any]] = []
        for k in rows:
            dto = _klant_dto(k)
            blob = f"{k['achternaam']}\x00{k['voornaam']}\x00{k['telefoon']}\x00{k['bezorgAdres']['plaats']}".lower()
            entry = (k, dto, blob)
            all_idx.append(entry)
            if k["actief"]:
                act_idx.append(entry)
                act_raw.append(k)
        self._klanten_all_idx = all_idx
        self._klanten_active_idx = act_idx
        self._klanten_active_raw = act_raw
        self._klanten_cache_ver = self._klanten_ver

    def _ensure_archive_cache(self) -> None:
        if self._archive_cache_ver == self._archive_ver:
            return
        rows = sorted(
            self.oude_klanten.values(),
            key=lambda r: (r["achternaam"], r["voornaam"], r["id"]),
        )
        idx: list[tuple[dict[str, Any], str, str, str, bool, int, str]] = []
        for o in rows:
            ba = o["bezorgAdres"]
            blob = (
                f"{o['achternaam']}\x00{o['voornaam']}\x00{o['telefoon']}\x00"
                f"{ba['postcode']}\x00{ba['straat']}\x00{o['email']}"
            ).lower()
            idx.append((
                o,
                blob,
                ba["plaats"],
                o["betaaltype"].upper(),
                o["vasteKlant"],
                o["geimporteerdKlantId"],
                o["laatsteBestelling"],
            ))
        self._archive_idx = idx
        self._archive_cache_ver = self._archive_ver

    def _ensure_facturen_cache(self) -> None:
        if self._facturen_cache_ver == self._facturen_ver:
            return
        asc = sorted(self.facturen_by_id.values(), key=lambda f: (f[F_EORD], f[F_ID]))
        desc = asc[::-1]
        self._facturen_export_sorted = asc
        self._facturen_export_eords = [f[F_EORD] for f in asc]
        self._facturen_all_sorted = desc
        self._facturen_open_sorted = [f for f in desc if not f[F_BETAALD]]
        self._facturen_cache_ver = self._facturen_ver

    # ---------- Global revision ----------

    def global_rev(self) -> int:
        return (
            self.root_hist.seq
            + self.orders_hist.seq
            + self.facturen_hist.seq
            + self.archive_hist.seq
        )

    # ---------- Auth ----------

    def authenticate(self, username: str, password: str) -> dict[str, Any]:
        u = self.auth["usersByName"].get(username)
        if not u or not u.get("active"):
            raise NotFoundError("invalid credentials")
        if not verify_password_hash(u["hash"], password):
            raise NotFoundError("invalid credentials")
        return u

    def create_session(self, user: dict[str, Any]) -> str:
        token = secrets.token_hex(32)
        now = _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        committed = self.auth_self.hear(
            {
                "name": "auth.session_started",
                "payload": {
                    "token": token,
                    "userId": user["id"],
                    "username": user["username"],
                    "createdAt": now,
                },
            },
            via="auth",
        )
        for ev in committed:
            _update_auth(self.auth, ev)
        return token

    def lookup_session(self, token: str) -> dict[str, Any] | None:
        if not token:
            return None
        uid = self.auth["sessions"].get(token)
        if uid is None:
            return None
        u = self.auth["usersByID"].get(uid)
        if not u or not u.get("active"):
            return None
        return u

    def end_session(self, token: str) -> None:
        if not token or token not in self.auth["sessions"]:
            return
        committed = self.auth_self.hear(
            {"name": "auth.session_ended", "payload": {"token": token}},
            via="auth",
        )
        for ev in committed:
            _update_auth(self.auth, ev)

    # ---------- Public dispatch routed through Self ----------

    def call_read(self, op: str, payload: dict[str, Any]) -> Any:
        return self._router.view(op, payload)

    def call_read_bytes(self, op: str, payload: dict[str, Any]) -> bytes:
        """Fast path returning pre-encoded JSON bytes (or xlsx bytes) via dependency-versioned LRU."""
        key = self._cache_key(op, payload)
        if key is not None:
            cached = self._resp_cache.get(key)
            if cached is not None:
                return cached
        result = self._router.view(op, payload)
        if op == "ExportFacturenExcel" and isinstance(result, (bytes, bytearray)):
            raw = bytes(result)
            if key is not None:
                self._resp_cache.put(key, raw)
            return raw
        raw = _wrap_data_json(result)
        if key is not None:
            self._resp_cache.put(key, raw)
        return raw

    def call_write(self, op: str, payload: dict[str, Any]) -> Any:
        return self._router.run(op, payload)

    def _cache_key(self, op: str, payload: dict[str, Any]) -> Any:
        if op == "ListProducttypen":
            return (op, bool(payload.get("alleenActief", False)), self._root_meta_ver)
        if op == "ListKlanten":
            return (
                op,
                str(payload.get("zoek", "") or "").strip().lower(),
                bool(payload.get("alleenActief", False)),
                self._klanten_ver,
            )
        if op == "GetKlant":
            return (op, int(payload.get("id", 0) or 0), self._klanten_ver)
        if op == "ListOudeKlanten":
            f = payload.get("f") or {}
            return (
                op,
                str(f.get("zoek", "") or "").strip().lower(),
                str(f.get("plaats", "") or "").strip(),
                str(f.get("betaaltype", "") or "").strip().upper(),
                bool(f.get("alleenVaste", False)),
                bool(f.get("alleenNietGeimp", False)),
                str(f.get("laatsteNa", "") or ""),
                str(f.get("laatsteVoor", "") or ""),
                int(f.get("limit", 0) or 0),
                int(f.get("offset", 0) or 0),
                self._archive_ver,
            )
        if op == "ListFacturen":
            return (op, bool(payload.get("alleenOpen", False)), self._facturen_ver)
        if op == "ExportFacturenExcel":
            van = str(payload.get("van", "") or "")
            tot = str(payload.get("tot", "") or "")
            if van:
                parse_datum_ord(van)
            if tot:
                parse_datum_ord(tot)
            return (op, van, tot, bool(payload.get("alleenOpen", False)), self._facturen_ver, self._klanten_ver)
        if op == "GetWeekbestellingen":
            ref_datum = str(payload.get("refDatum", "") or "")
            kid = int(payload.get("klantID", 0) or 0)
            if kid <= 0:
                return None
            try:
                d_ord = parse_datum_ord(ref_datum)
            except VeldtError:
                return None
            ws_ord = ord_week_start(d_ord)
            return (op, kid, ws_ord, self._orders_kw_ver.get((kid, ws_ord), 0))
        if op == "GetWeekstatistiek":
            ref_datum = str(payload.get("refDatum", "") or "")
            try:
                d_ord = parse_datum_ord(ref_datum)
            except VeldtError:
                return None
            ws_ord = ord_week_start(d_ord)
            owv = self._orders_week_ver
            wvers = tuple(owv.get(ws_ord - 7 * i, 0) for i in range(WEEK_OMZET_VENSTER))
            return (op, ws_ord, self._root_meta_ver, wvers)
        if op == "KookLijst":
            datum = str(payload.get("datum", "") or "")
            modus = str(payload.get("modus", "") or "").strip().lower()
            try:
                d_ord = parse_datum_ord(datum)
            except VeldtError:
                return None
            if modus == "week":
                ws_ord = ord_week_start(d_ord)
                return (op, ws_ord, "week", self._root_meta_ver, self._orders_week_ver.get(ws_ord, 0))
            return (op, d_ord, "dag", self._root_meta_ver, self._orders_day_ver.get(d_ord, 0))
        if op == "RouteLijst":
            datum = str(payload.get("datum", "") or "")
            try:
                d_ord = parse_datum_ord(datum)
            except VeldtError:
                return None
            return (op, d_ord, self._root_meta_ver, self._klanten_ver, self._orders_day_ver.get(d_ord, 0))
        if op == "ListBestellingen":
            van = str(payload.get("van", "") or "")
            tot = str(payload.get("tot", "") or "")
            kid = int(payload.get("klantID", 0) or 0)
            if van and tot:
                van_ord = date_ord(van)
                tot_ord = date_ord(tot)
                if van_ord > 0 and tot_ord >= van_ord:
                    ws0 = ord_week_start(van_ord)
                    ws1 = ord_week_start(tot_ord)
                    if (ws1 - ws0) <= 7 * 16:
                        if kid > 0:
                            okv = self._orders_kw_ver
                            vers = tuple(okv.get((kid, w), 0) for w in range(ws0, ws1 + 1, 7))
                        else:
                            owv = self._orders_week_ver
                            vers = tuple(owv.get(w, 0) for w in range(ws0, ws1 + 1, 7))
                        return (op, van_ord, tot_ord, kid, vers)
            return (op, van, tot, kid, self._orders_ver)
        return None

    # ---------- Indexed lookup helpers ----------

    def _orders_in_klant_period(self, kid: int, s_ord: int, e_ord: int) -> list[tuple]:
        out: list[tuple] = []
        ws_start = ord_week_start(s_ord)
        ws_end = ord_week_start(e_ord)
        by_kw = self.orders_by_klant_week
        ws = ws_start
        while ws <= ws_end:
            bucket = by_kw.get((kid, ws))
            if bucket:
                for r in bucket.values():
                    d_ord = r[O_DORD]
                    if s_ord <= d_ord <= e_ord:
                        out.append(r)
            ws += 7
        return out

    def _list_orders_indexed(self, van: str, tot: str, klant_id: int) -> list[tuple]:
        van_ord = date_ord(van) if van else 0
        tot_ord = date_ord(tot) if tot else 0
        out: list[tuple] = []
        if klant_id > 0:
            if van_ord > 0 and tot_ord > 0:
                if van_ord <= tot_ord:
                    out = self._orders_in_klant_period(klant_id, van_ord, tot_ord)
            else:
                weeks = self.klant_weeks.get(klant_id)
                if weeks:
                    by_kw = self.orders_by_klant_week
                    for ws in weeks:
                        if van_ord > 0 and ws + 6 < van_ord:
                            continue
                        if tot_ord > 0 and ws > tot_ord:
                            continue
                        bucket = by_kw.get((klant_id, ws))
                        if bucket:
                            for r in bucket.values():
                                d_ord = r[O_DORD]
                                if van_ord > 0 and d_ord < van_ord:
                                    continue
                                if tot_ord > 0 and d_ord > tot_ord:
                                    continue
                                out.append(r)
        elif van_ord > 0 and tot_ord > 0:
            by_day = self.orders_by_day
            for d_ord in range(van_ord, tot_ord + 1):
                db = by_day.get(d_ord)
                if db:
                    out.extend(db.values())
        else:
            for d_ord, db in self.orders_by_day.items():
                if van_ord > 0 and d_ord < van_ord:
                    continue
                if tot_ord > 0 and d_ord > tot_ord:
                    continue
                out.extend(db.values())
        out.sort(key=lambda r: (r[O_DORD], r[O_ID]), reverse=True)
        return out

    def _orders_range_asc(self, s_ord: int, e_ord: int) -> list[tuple]:
        out: list[tuple] = []
        by_day = self.orders_by_day
        for d_ord in range(s_ord, e_ord + 1):
            db = by_day.get(d_ord)
            if db:
                out.extend(db.values())
        out.sort(key=lambda r: (r[O_DORD], r[O_ID]))
        return out

    def _heeft_factuur_voor(self, klant_id: int, s_ord: int, e_ord: int) -> bool:
        return (klant_id, s_ord, e_ord) in self.facturen_by_klant_period

    def _datum_gefactureerd(self, klant_id: int, d_ord: int) -> bool:
        periods = self.facturen_by_klant.get(klant_id)
        if not periods:
            return False
        for s_ord, e_ord in periods:
            if s_ord <= d_ord <= e_ord:
                return True
        return False

    def _bestelling_gefactureerd(self, order_id: int) -> bool:
        r = self.orders_by_id.get(order_id)
        if r is None:
            return False
        return self._datum_gefactureerd(r[O_KID], r[O_DORD])

    def _weekmenu_toewijzingen(self, ws_str: str) -> list[dict[str, Any]]:
        if self._weekmenu_cache_ver != self._root_meta_ver:
            self._weekmenu_tw_cache.clear()
            self._weekmenu_cache_ver = self._root_meta_ver
        cached = self._weekmenu_tw_cache.get(ws_str)
        if cached is not None:
            return cached
        recepten = self.root["recepten"]
        out: list[dict[str, Any]] = []
        for t in self.root["weekmenuLegacy"].get(ws_str, ()):
            item = dict(t)
            r = recepten.get(item["receptId"])
            if r is not None:
                item["recept"] = r
            out.append(item)
        fixed = self.root["weekmenuFixed"].get(ws_str)
        if fixed:
            ra, rb = fixed
            if ra > 0:
                item = {"weekStart": ws_str, "weekday": 0, "slot": "A", "receptId": ra}
                if ra in recepten:
                    item["recept"] = recepten[ra]
                out.append(item)
            if rb > 0:
                item = {"weekStart": ws_str, "weekday": 0, "slot": "B", "receptId": rb}
                if rb in recepten:
                    item["recept"] = recepten[rb]
                out.append(item)
        dag_map = self.root["weekmenuDag"].get(ws_str)
        if dag_map:
            for wd in sorted(dag_map):
                rid = dag_map[wd]
                item = {"weekStart": ws_str, "weekday": wd, "slot": "D", "receptId": rid}
                if rid in recepten:
                    item["recept"] = recepten[rid]
                out.append(item)
        self._weekmenu_tw_cache[ws_str] = out
        return out

    def _resolve_recept_voor_dag(self, tw: list[dict[str, Any]], d_ord: int, ws_str: str, slot: str) -> dict[str, Any] | None:
        if slot not in ("A", "B", "D"):
            return None
        wd = ord_weekday(d_ord)
        hit = None
        for t in tw:
            if t["weekStart"] == ws_str and t["weekday"] == wd and t["slot"] == slot:
                hit = t
                break
        if hit is None and slot in ("A", "B"):
            for t in tw:
                if t["weekStart"] == ws_str and t["weekday"] == 0 and t["slot"] == slot:
                    hit = t
                    break
        if hit is None or not hit.get("receptId") or "recept" not in hit:
            return None
        return hit["recept"]

    # ---------- Read View Execution ----------

    def _exec_read(self, op: str, payload: dict[str, Any]) -> Any:
        if op == "ListProducttypen":
            alleen_actief = bool(payload.get("alleenActief", False))
            items = [
                p for p in self.root["producten"].values()
                if not (alleen_actief and not p["actief"])
            ]
            items.sort(key=lambda p: (not p["isMenu"], p["isBijgerecht"], p["naam"]))
            return items

        if op == "ListKlanten":
            zoek = str(payload.get("zoek", "") or "").strip().lower()
            alleen_actief = bool(payload.get("alleenActief", False))
            self._ensure_klanten_cache()
            src = self._klanten_active_idx if alleen_actief else self._klanten_all_idx
            if not zoek:
                return [entry[1] for entry in src]
            return [entry[1] for entry in src if zoek in entry[2]]

        if op == "GetKlant":
            kid = int(payload.get("id", 0) or 0)
            k = self.root["klanten"].get(kid)
            if not k:
                raise NotFoundError("not found")
            return _klant_dto(k)

        if op == "ListOudeKlanten":
            f = payload.get("f") or {}
            zoek = str(f.get("zoek", "") or "").strip().lower()
            plaats = str(f.get("plaats", "") or "").strip()
            bt_upper = str(f.get("betaaltype", "") or "").strip().upper()
            alleen_vaste = bool(f.get("alleenVaste", False))
            alleen_niet_geimp = bool(f.get("alleenNietGeimp", False))
            laatste_na = str(f.get("laatsteNa", "") or "")
            laatste_voor = str(f.get("laatsteVoor", "") or "")
            self._ensure_archive_cache()
            matched: list[dict[str, Any]] = []
            for o, blob, o_plaats, o_bt, o_vaste, o_geimp, o_laatste in self._archive_idx:
                if zoek and zoek not in blob:
                    continue
                if plaats and o_plaats != plaats:
                    continue
                if bt_upper and o_bt != bt_upper:
                    continue
                if alleen_vaste and not o_vaste:
                    continue
                if alleen_niet_geimp and o_geimp != 0:
                    continue
                if laatste_na and (not o_laatste or o_laatste < laatste_na):
                    continue
                if laatste_voor and (not o_laatste or o_laatste > laatste_voor):
                    continue
                matched.append(o)
            total = len(matched)
            limit = int(f.get("limit", 0) or 0)
            if limit <= 0 or limit > 500:
                limit = 100
            offset = max(0, int(f.get("offset", 0) or 0))
            if offset >= total:
                return {"items": [], "totaal": total}
            return {"items": matched[offset : offset + limit], "totaal": total}

        if op == "ListBestellingen":
            van = str(payload.get("van", "") or "")
            tot = str(payload.get("tot", "") or "")
            klant_id = int(payload.get("klantID", 0) or 0)
            rows = self._list_orders_indexed(van, tot, klant_id)
            return [_order_dto(r) for r in rows]

        if op == "GetWeekbestellingen":
            ref_datum = str(payload.get("refDatum", "") or "")
            klant_id = int(payload.get("klantID", 0) or 0)
            d_ord = parse_datum_ord(ref_datum)
            ws_ord = ord_week_start(d_ord)
            ws_str = ord_to_iso(ws_ord)
            if klant_id <= 0:
                raise VeldtError("klant is verplicht")
            end_ord = ws_ord + 4
            bucket = self.orders_by_klant_week.get((klant_id, ws_ord))
            if bucket:
                rows = [r for r in bucket.values() if ws_ord <= r[O_DORD] <= end_ord]
                rows.sort(key=lambda r: (r[O_DORD], r[O_ID]), reverse=True)
            else:
                rows = []
            dtos = [_order_dto(r) for r in rows]
            return {"weekStart": ws_str, "regels": dtos, "revision": revision_bestellingen_tuples(rows)}

        if op == "GetWeekstatistiek":
            ref_datum = str(payload.get("refDatum", "") or "")
            d_ord = parse_datum_ord(ref_datum)
            ws_ord = ord_week_start(d_ord)
            ws_str = ord_to_iso(ws_ord)
            end_ord = ws_ord + 4
            end_str = ord_to_iso(end_ord)
            producten = self.root["producten"]
            by_day = self.orders_by_day

            dagen = []
            seen_day: list[set[int]] = []
            for i in range(5):
                dagen.append({
                    "datum": ord_to_iso(ws_ord + i),
                    "weekday": i + 1,
                    "label": _WEEK_DAG_LABELS[i],
                    "naam": _WEEK_DAG_NAMEN[i],
                    "menuA": 0,
                    "menuB": 0,
                    "daggerecht": 0,
                    "overig": 0,
                    "gerechten": 0,
                    "extra": 0,
                    "klanten": 0,
                    "omzetEuro": 0.0,
                })
                seen_day.append(set())
            seen_week: set[int] = set()
            omzet_total = 0.0
            menu_a = menu_b = dag_g = overig = gerechten = extra = 0

            for i in range(5):
                db = by_day.get(ws_ord + i)
                if not db:
                    continue
                dag = dagen[i]
                sd = seen_day[i]
                dag_omzet = dag["omzetEuro"]
                rows_sorted = sorted(db.values(), key=lambda r: r[O_ID])
                for r in rows_sorted:
                    n = r[O_AANTAL]
                    if n <= 0:
                        continue
                    omzet = rond_euro(r[O_PRIJS])
                    dag_omzet = rond_euro(dag_omzet + omzet)
                    omzet_total = rond_euro(omzet_total + omzet)
                    kid = r[O_KID]
                    if kid:
                        sd.add(kid)
                        seen_week.add(kid)
                    prod = producten.get(r[O_PID])
                    if prod is not None:
                        code = prod["code"] or prod["naam"]
                        slot = slot_van_product_code(code)
                        if slot == "A":
                            dag["menuA"] += n
                            menu_a += n
                            dag["gerechten"] += n
                            gerechten += n
                        elif slot == "B":
                            dag["menuB"] += n
                            menu_b += n
                            dag["gerechten"] += n
                            gerechten += n
                        elif slot == "D":
                            dag["daggerecht"] += n
                            dag_g += n
                            dag["gerechten"] += n
                            gerechten += n
                        elif prod["isMenu"]:
                            dag["overig"] += n
                            overig += n
                            dag["gerechten"] += n
                            gerechten += n
                        else:
                            dag["extra"] += n
                            extra += n
                    else:
                        dag["extra"] += n
                        extra += n
                dag["omzetEuro"] = dag_omzet
                dag["klanten"] = len(sd)

            # 12-week revenue series using per-week versioned cache (exact descending-order rond_euro sum).
            omzet_reeks = []
            owv = self._orders_week_ver
            woc = self._week_omzet_cache
            for i in range(WEEK_OMZET_VENSTER):
                s_i = ws_ord - 7 * (WEEK_OMZET_VENSTER - 1 - i)
                wv = owv.get(s_i, 0)
                cached_w = woc.get(s_i)
                if cached_w is not None and cached_w[0] == wv:
                    w_omzet = cached_w[1]
                else:
                    w_omzet = 0.0
                    for d_off in (4, 3, 2, 1, 0):
                        db = by_day.get(s_i + d_off)
                        if not db:
                            continue
                        for r in sorted(db.values(), key=lambda x: x[O_ID], reverse=True):
                            if r[O_AANTAL] > 0:
                                w_omzet = rond_euro(w_omzet + r[O_PRIJS])
                    woc[s_i] = (wv, w_omzet)
                omzet_reeks.append({
                    "weekStart": ord_to_iso(s_i),
                    "weekEind": ord_to_iso(s_i + 4),
                    "omzetEuro": w_omzet,
                })

            return {
                "weekStart": ws_str,
                "weekEind": end_str,
                "dagen": dagen,
                "menuA": menu_a,
                "menuB": menu_b,
                "daggerecht": dag_g,
                "overig": overig,
                "gerechten": gerechten,
                "extra": extra,
                "klanten": len(seen_week),
                "omzetEuro": omzet_total,
                "omzetReeks": omzet_reeks,
            }

        if op == "KookLijst":
            datum = str(payload.get("datum", "") or "")
            modus = str(payload.get("modus", "") or "").strip().lower()
            d_ord = parse_datum_ord(datum)
            per_dag = modus == "week"
            if per_dag:
                ws_ord = ord_week_start(d_ord)
                rows = self._orders_range_asc(ws_ord, ws_ord + 6)
                ws_str = ord_to_iso(ws_ord)
            else:
                ws_ord = ord_week_start(d_ord)
                rows = self._orders_range_asc(d_ord, d_ord)
                ws_str = ord_to_iso(ws_ord)

            producten = self.root["producten"]
            acc: dict[tuple[int, int], dict[str, Any]] = {}
            for r in rows:
                n = r[O_AANTAL]
                if n <= 0:
                    continue
                prod = producten.get(r[O_PID]) or {}
                pid = int(prod.get("id", 0) or 0) or r[O_PID]
                dag_ord_key = r[O_DORD] if per_dag else 0
                key = (dag_ord_key, pid)
                entry = acc.get(key)
                if entry is None:
                    naam = prod.get("naam") or prod.get("code") or _EMPTY
                    if prod.get("isKlein") and naam and "klein" not in naam.lower():
                        naam = naam + " Klein"
                    acc[key] = {
                        "_dord": dag_ord_key,
                        "producttypeId": pid,
                        "code": prod.get("code", _EMPTY),
                        "naam": naam,
                        "aantal": n,
                        "isMenu": bool(prod.get("isMenu", False)),
                        "isKlein": bool(prod.get("isKlein", False)),
                        "isBijgerecht": bool(prod.get("isBijgerecht", False)),
                        "isGratis": bool(prod.get("isGratis", False)),
                    }
                else:
                    entry["aantal"] += n

            regels = list(acc.values())

            def _prio(r: dict[str, Any]) -> int:
                if r["isMenu"] and not r["isKlein"]:
                    return 1
                if r["isMenu"] and r["isKlein"]:
                    return 2
                if r["isBijgerecht"]:
                    return 3
                return 4

            regels.sort(key=lambda r: (r["_dord"] == 0, ord_to_iso(r["_dord"]), _prio(r), r["naam"], r["code"]))
            if not per_dag:
                for r in regels:
                    if r["_dord"] == 0:
                        r["_dord"] = d_ord

            tw = self._weekmenu_toewijzingen(ws_str)
            out_regels: list[dict[str, Any]] = []
            for r in regels:
                naam = r["naam"]
                ro = r["_dord"]
                if tw and ro > 0:
                    slot = slot_van_product_code(r["code"])
                    if slot:
                        rec = self._resolve_recept_voor_dag(tw, ro, ws_str, slot)
                        if rec is not None and rec.get("naam", "").strip():
                            base = naam.strip() or r["code"]
                            naam = f"{base} \u2014 {rec['naam'].strip()}"
                out_regels.append({
                    "datum": ord_to_rfc(ro),
                    "producttypeId": r["producttypeId"],
                    "code": r["code"],
                    "naam": naam,
                    "aantal": r["aantal"],
                    "isMenu": r["isMenu"],
                    "isKlein": r["isKlein"],
                    "isBijgerecht": r["isBijgerecht"],
                    "isGratis": r["isGratis"],
                })
            return out_regels

        if op == "RouteLijst":
            datum = str(payload.get("datum", "") or "")
            d_ord = parse_datum_ord(datum)
            rows = self._orders_range_asc(d_ord, d_ord)
            klanten = self.root["klanten"]
            producten = self.root["producten"]
            gebieden = self.root["gebieden"]

            m: dict[int, dict[str, Any]] = {}
            order: list[int] = []
            for r in rows:
                kid = r[O_KID]
                p = producten.get(r[O_PID]) or {}
                a = m.get(kid)
                if a is None:
                    k = klanten.get(kid) or {}
                    g = gebieden.get(k.get("bezorggebiedId", 0)) or {} if k else {}
                    a = {
                        "klant": k,
                        "gebied": g,
                        "producten": [],
                        "printProducten": [],
                        "opm": [],
                        "box": False,
                        "aantal": 0,
                    }
                    m[kid] = a
                    order.append(kid)
                pnaam = p.get("naam", _EMPTY)
                n = r[O_AANTAL]
                label = f"{n}x {pnaam}" if n != 1 else pnaam
                a["producten"].append(label)
                a["printProducten"].append({
                    "code": p.get("code", _EMPTY),
                    "naam": pnaam,
                    "aantal": n,
                })
                ob = r[O_OB]
                if ob:
                    a["opm"].append(ob)
                if r[O_BOX]:
                    a["box"] = True
                a["aantal"] += 1

            def _route_key(kid: int) -> tuple[int, int, str]:
                a = m[kid]
                vg = int(a["gebied"].get("volgordeGebied", 0) or 0) or _MAX_BIG_INT
                vr = int(a["klant"].get("volgordeRoute", 0) or 0)
                return (vg, vr, a["klant"].get("achternaam", _EMPTY))

            order.sort(key=_route_key)
            out_routes: list[dict[str, Any]] = []
            for kid in order:
                a = m[kid]
                k = a["klant"]
                g = a["gebied"]
                ba = k.get("bezorgAdres") or {"straat": "", "huisnummer": "", "postcode": "", "plaats": ""}
                adres = f"{ba['straat']} {ba['huisnummer']}, {ba['postcode']} {ba['plaats']}".strip()
                seen_opm: set[str] = set()
                uniq_opm: list[str] = []
                for s in a["opm"]:
                    if s and s not in seen_opm:
                        seen_opm.add(s)
                        uniq_opm.append(s)
                entry: dict[str, Any] = {
                    "volgordeGebied": int(g.get("volgordeGebied", 0) or 0),
                    "gebiedId": int(g.get("id", 0) or 0),
                    "gebiedNaam": g.get("naam", _EMPTY),
                    "volgordeRoute": int(k.get("volgordeRoute", 0) or 0),
                    "klantId": int(k.get("id", 0) or 0),
                    "klantNaam": weergave_naam(k).strip(),
                    "adres": adres,
                    "telefoon": k.get("telefoon", _EMPTY),
                    "productenSamenvatting": ", ".join(a["producten"]),
                    "opmerkingBezorger": "; ".join(uniq_opm),
                    "boxTerug": a["box"],
                    "aantalRegels": a["aantal"],
                }
                if a["printProducten"]:
                    entry["producten"] = a["printProducten"]
                out_routes.append(entry)
            return out_routes

        if op == "ListFacturen":
            alleen_open = bool(payload.get("alleenOpen", False))
            self._ensure_facturen_cache()
            src = self._facturen_open_sorted if alleen_open else self._facturen_all_sorted
            return [_factuur_dto(f) for f in src]

        if op == "ExportFacturenExcel":
            van = str(payload.get("van", "") or "")
            tot = str(payload.get("tot", "") or "")
            alleen_open = bool(payload.get("alleenOpen", False))
            van_ord = parse_datum_ord(van) if van else 0
            tot_ord = parse_datum_ord(tot) if tot else 0
            self._ensure_facturen_cache()
            asc = self._facturen_export_sorted
            eords = self._facturen_export_eords
            lo = bisect.bisect_left(eords, van_ord) if van_ord > 0 else 0
            hi = bisect.bisect_right(eords, tot_ord) if tot_ord > 0 else len(asc)
            kmap = self.root["klanten"]
            rijen: list[tuple[tuple, str, str, str]] = []
            for f in asc[lo:hi]:
                if alleen_open and f[F_BETAALD]:
                    continue
                k = kmap.get(f[F_KID])
                if k is not None:
                    plaats = k["factuurAdres"]["plaats"] or k["bezorgAdres"]["plaats"]
                    rijen.append((f, weergave_naam(k).strip(), k["betaaltype"], plaats))
                else:
                    rijen.append((f, _EMPTY, _EMPTY, _EMPTY))
            return build_facturen_xlsx(rijen, van, tot, alleen_open)

        raise NotFoundError(f"unknown operation: {op}")

    # ---------- Write Command Execution ----------

    def _exec_write(self, op: str, payload: dict[str, Any]) -> tuple[Any, list[dict[str, Any]]]:
        if op == "SaveKlant":
            k_in = payload.get("k") or {}
            if not k_in.get("achternaam"):
                raise VeldtError("achternaam is verplicht")
            k = _norm_klant(k_in)
            bt = (k["betaaltype"] or "").strip()
            if len(bt) == 2:
                k["betaaltype"] = bt.upper()
            elif not bt:
                k["betaaltype"] = "WB"
            if not k["factuurAdres"]["straat"]:
                k["factuurAdres"] = dict(k["bezorgAdres"])
            if k["id"] == 0:
                k["actief"] = True
                if not k["_startDatum"]:
                    k["_startDatum"] = _dt.datetime.now(_dt.timezone.utc).date().isoformat()
                k["id"] = self.root["nextKlantID"] + 1
            else:
                prev = self.root["klanten"].get(k["id"])
                if prev:
                    if prev["bezorggebiedId"] != k["bezorggebiedId"] and k["volgordeRoute"] == prev["volgordeRoute"]:
                        k["volgordeRoute"] = 0
                    if not k["_startDatum"]:
                        k["_startDatum"] = prev["_startDatum"]
            committed = self.root_self.hear(
                {"name": "klant.saved", "payload": {"k": _klant_event_map(k)}},
                via="api",
            )
            for ev in committed:
                kc, mc = _update_root(self.root, ev)
                if kc:
                    self._klanten_ver += 1
                if mc:
                    self._root_meta_ver += 1
            return k["id"], []

        if op == "SaveBestelling":
            inp = payload.get("in") or {}
            bid = int(inp.get("id", 0) or 0)
            kid = int(inp.get("klantId", 0) or 0)
            pid = int(inp.get("producttypeId", 0) or 0)
            aantal = int(inp.get("aantal", 0) or 0)
            if kid == 0:
                raise VeldtError("klant is verplicht")
            if pid == 0:
                raise VeldtError("product is verplicht")
            if aantal <= 0:
                aantal = 1
            datum_str = str(inp.get("datum", "") or "")
            d_ord = parse_datum_ord(datum_str)
            if ord_weekday(d_ord) > 5:
                raise VeldtError("bestellingen zijn alleen toegestaan van maandag t/m vrijdag")
            if bid > 0:
                old = self.orders_by_id.get(bid)
                if old is None:
                    raise VeldtError("bestelling niet gevonden")
                if self._datum_gefactureerd(old[O_KID], old[O_DORD]):
                    raise VeldtError("bestelling is al gefactureerd")
                if self._datum_gefactureerd(kid, d_ord):
                    raise VeldtError("doeldatum is al gefactureerd")
            elif self._datum_gefactureerd(kid, d_ord):
                raise VeldtError("datum is al gefactureerd")
            prod = self.root["producten"].get(pid)
            if not prod:
                raise VeldtError("product niet gevonden")
            prijs = prijs_uit_producttype(prod, aantal)
            if inp.get("prijsEuro") is not None:
                prijs = float(inp["prijsEuro"])
            if bid == 0:
                bid = self.next_order_id + 1
            r = (
                bid,
                kid,
                d_ord,
                pid,
                aantal,
                prijs,
                bool(inp.get("boxTerug", False)),
                str(inp.get("opmerkingKeuken", "") or ""),
                str(inp.get("opmerkingBezorger", "") or ""),
            )
            self.orders_self.hear(
                {"name": "bestelling.saved", "payload": {"b": _order_event_map(r)}},
                via="api",
            )
            self._put_order(r, bump_versions=True)
            return bid, []

        if op == "DeleteBestelling":
            bid = int(payload.get("id", 0) or 0)
            if self._bestelling_gefactureerd(bid):
                raise VeldtError("bestelling is al gefactureerd")
            self.orders_self.hear(
                {"name": "bestelling.removed", "payload": {"id": bid}},
                via="api",
            )
            self._del_order(bid, bump_versions=True)
            return None, []

        if op == "SaveWeekbestellingen":
            inp = payload.get("in") or {}
            ref_datum = str(inp.get("refDatum", "") or "")
            klant_id = int(inp.get("klantId", 0) or 0)
            revision = str(inp.get("revision", "") or "")
            regels_in = inp.get("regels") or []
            d_ref_ord = parse_datum_ord(ref_datum)
            ws_ord = ord_week_start(d_ref_ord)
            ws_str = ord_to_iso(ws_ord)
            end_ord = ws_ord + 4
            if klant_id <= 0:
                raise VeldtError("klant is verplicht")
            if not revision.strip():
                raise VeldtError("revision is verplicht")
            if klant_id not in self.root["klanten"]:
                raise VeldtError("klant niet gevonden")

            bucket = self.orders_by_klant_week.get((klant_id, ws_ord))
            if bucket:
                current = [r for r in bucket.values() if ws_ord <= r[O_DORD] <= end_ord]
            else:
                current = []
            if revision_bestellingen_tuples(current) != revision:
                raise VeldtError("weekbestellingen zijn intussen gewijzigd; laad opnieuw")

            current_by_id = {r[O_ID]: r for r in current}
            producten = self.root["producten"]
            seen: set[int] = set()
            rows: list[tuple] = []

            for r_in in regels_in:
                rkid = int(r_in.get("klantId", 0) or 0)
                if rkid != 0 and rkid != klant_id:
                    raise VeldtError("regel hoort bij een andere klant")
                rd_str = str(r_in.get("datum", "") or "")
                rd_ord = parse_datum_ord(rd_str)
                if rd_ord < ws_ord or rd_ord > end_ord or ord_weekday(rd_ord) > 5:
                    raise VeldtError("weekbestellingen mogen alleen maandag t/m vrijdag van dezelfde week bevatten")
                pid = int(r_in.get("producttypeId", 0) or 0)
                if pid <= 0:
                    raise VeldtError("product is verplicht")
                prod = producten.get(pid)
                if not prod:
                    raise VeldtError("product niet gevonden")
                aantal = int(r_in.get("aantal", 0) or 0)
                if aantal <= 0:
                    raise VeldtError("aantal moet groter dan nul zijn")
                rid = int(r_in.get("id", 0) or 0)
                box = bool(r_in.get("boxTerug", False))
                ok = str(r_in.get("opmerkingKeuken", "") or "")
                ob = str(r_in.get("opmerkingBezorger", "") or "")

                if rid > 0:
                    old = current_by_id.get(rid)
                    if old is None:
                        raise VeldtError(f"bestelling {rid} hoort niet bij deze week")
                    if rid in seen:
                        raise VeldtError(f"bestelling {rid} staat dubbel")
                    seen.add(rid)
                    if not prod["actief"] and old[O_PID] != pid:
                        raise VeldtError("product is niet actief")
                    if self._datum_gefactureerd(old[O_KID], old[O_DORD]):
                        if (
                            old[O_DORD] != rd_ord
                            or old[O_PID] != pid
                            or old[O_AANTAL] != aantal
                            or old[O_BOX] != box
                            or old[O_OK] != ok
                            or old[O_OB] != ob
                        ):
                            raise VeldtError(f"bestelling {rid} is al gefactureerd")
                        rows.append(old)
                        continue
                    if self._datum_gefactureerd(klant_id, rd_ord):
                        raise VeldtError(f"datum {rd_str} is al gefactureerd")
                    if old[O_PID] == pid:
                        unit = old[O_PRIJS] / float(max(old[O_AANTAL], 1))
                        prijs = regel_prijs(unit, aantal)
                    else:
                        prijs = prijs_uit_producttype(prod, aantal)
                else:
                    if not prod["actief"]:
                        raise VeldtError("product is niet actief")
                    if self._datum_gefactureerd(klant_id, rd_ord):
                        raise VeldtError(f"datum {rd_str} is al gefactureerd")
                    prijs = prijs_uit_producttype(prod, aantal)
                rows.append((rid, klant_id, rd_ord, pid, aantal, prijs, box, ok, ob))

            deletes: list[int] = []
            for old in current:
                oid = old[O_ID]
                if oid in seen:
                    continue
                if self._datum_gefactureerd(old[O_KID], old[O_DORD]):
                    raise VeldtError(f"bestelling {oid} is al gefactureerd en mag niet verwijderd worden")
                deletes.append(oid)

            next_id = self.next_order_id
            final_rows: list[tuple] = []
            event_rows: list[dict[str, Any]] = []
            for r in rows:
                if r[O_ID] == 0:
                    next_id += 1
                    r = (next_id, r[1], r[2], r[3], r[4], r[5], r[6], r[7], r[8])
                final_rows.append(r)
                event_rows.append(_order_event_map(r))

            self.orders_self.hear(
                {
                    "name": "bestellingen.week",
                    "payload": {
                        "klantId": klant_id,
                        "weekStart": ws_str,
                        "regels": event_rows,
                        "verwijderd": deletes,
                    },
                },
                via="api",
            )
            for oid in deletes:
                self._del_order(oid, bump_versions=False)
            for r in final_rows:
                self._put_order(r, bump_versions=False)

            # Bump fine-grained versions for all affected days + week + klant-week.
            for d_ord in range(ws_ord, end_ord + 1):
                self._orders_day_ver[d_ord] = self._orders_day_ver.get(d_ord, 0) + 1
            self._orders_week_ver[ws_ord] = self._orders_week_ver.get(ws_ord, 0) + 1
            kw = (klant_id, ws_ord)
            self._orders_kw_ver[kw] = self._orders_kw_ver.get(kw, 0) + 1
            self._orders_ver += 1

            return {"weekStart": ws_str, "revision": revision_bestellingen_tuples(final_rows)}, []

        if op == "GenereerFacturenVoorDatum":
            ref_datum = str(payload.get("refDatum", "") or "")
            ref = parse_datum(ref_datum)
            staffels = sorted(
                self.root["staffels"].values(),
                key=lambda s: s["bestellingenPerMaand"],
            )
            producten = self.root["producten"]
            self._ensure_klanten_cache()
            klanten = self._klanten_active_raw

            aangemaakt = 0
            overgeslagen = 0
            factuur_ids: list[int] = []
            meldingen: list[str] = []
            new_events: list[dict[str, Any]] = []
            new_tuples: list[tuple] = []
            next_fid = self.next_factuur_id
            jm_i = self._jm_intern
            m_empty = self._meth_intern.setdefault(_EMPTY, _EMPTY)

            for k in klanten:
                ps, pe = periode_voor_betaaltype(k["betaaltype"], ref)
                s_ord = ps.toordinal()
                e_ord = pe.toordinal()
                kid = k["id"]
                if self._heeft_factuur_voor(kid, s_ord, e_ord):
                    overgeslagen += 1
                    continue
                regels = self._orders_in_klant_period(kid, s_ord, e_ord)
                if not regels:
                    continue
                menu_aantal = 0
                sub_sum = 0.0
                for r in regels:
                    p = producten.get(r[O_PID])
                    if p and p["isMenu"] and r[O_AANTAL] > 0:
                        menu_aantal += r[O_AANTAL]
                    sub_sum += r[O_PRIJS]
                korting = 0.0
                if k["vasteKlant"] and menu_aantal > 0 and staffels:
                    for s in staffels:
                        if menu_aantal >= s["bestellingenPerMaand"]:
                            korting = s["kortingEuro"]
                    korting = rond_euro(korting)
                sub = rond_euro(sub_sum)
                kort = rond_euro(max(0.0, korting))
                tot = max(0.0, rond_euro(sub - kort))
                next_fid += 1
                jm_raw = f"{pe.year:04d}{pe.month:02d}"
                jm = jm_i.setdefault(jm_raw, jm_raw)
                ft = (next_fid, jm, kid, s_ord, e_ord, sub, kort, tot, False, 0, m_empty, False)
                new_tuples.append(ft)
                new_events.append({"name": "factuur.made", "payload": {"f": _factuur_event_map(ft)}})
                aangemaakt += 1
                factuur_ids.append(next_fid)
                meldingen.append(
                    f"Factuur #{next_fid} voor {weergave_naam(k)}: \u20ac{tot:.2f} (korting \u20ac{kort:.2f})"
                )

            if new_events:
                self.facturen_self.hear(*new_events, via="api")
                for ft in new_tuples:
                    self._index_factuur_put(ft, rebuild_period=True)
                self._facturen_ver += 1
            return {
                "aangemaakt": aangemaakt,
                "overgeslagen": overgeslagen,
                "factuurIds": factuur_ids,
                "meldingen": meldingen,
            }, []

        if op == "MarkeerFactuurBetaald":
            fid = int(payload.get("id", 0) or 0)
            methode = str(payload.get("methode", "") or "")
            datum_str = str(payload.get("datum", "") or "")
            f = self.facturen_by_id.get(fid)
            if f is None:
                raise NotFoundError("not found")
            if not methode and f[F_KID] > 0:
                k = self.root["klanten"].get(f[F_KID])
                if k and k["betaalmethodeDefaultId"] > 0:
                    bm = self.root["betaalmethoden"].get(k["betaalmethodeDefaultId"])
                    if bm and bm["naam"]:
                        methode = bm["naam"]
            if not methode:
                methode = "bank"
            if datum_str:
                d = parse_datum(datum_str)
                d_str = d.isoformat()
            else:
                d_str = _dt.datetime.now(_dt.timezone.utc).date().isoformat()
            self.facturen_self.hear(
                {
                    "name": "factuur.paid",
                    "payload": {"id": fid, "methode": methode, "datum": d_str},
                },
                via="api",
            )
            self._index_factuur_pay(fid, methode, d_str)
            self._facturen_ver += 1
            return None, []

        raise NotFoundError(f"unknown operation: {op}")
