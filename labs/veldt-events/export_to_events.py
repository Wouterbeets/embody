#!/usr/bin/env python3
"""Export a veldt-scale SQLite DB snapshot into a veldt-v2-style multi-subsystem JSONL home.

Usage:
    python3 -B export_to_events.py --tier 1y|5y|10y|10gb [--out <dir>]

Writes pure self-envelope JSONL files under <out>/home/:
    home/events.jsonl               (bedrijf, product, staffel, gebied, bezorger, betaalmethode, klant, recept, weekmenu)
    home/sub/auth/events.jsonl      (deterministic admin user with sha256 salted hash)
    home/sub/archive/events.jsonl   (oudeklant.saved)
    home/sub/orders/events.jsonl    (bestelling.saved)
    home/sub/facturen/events.jsonl  (factuur.made)
and <out>/manifest.json.
"""
from __future__ import annotations

import argparse
import collections
import hashlib
import json
import re
import sqlite3
import sys
import time
from pathlib import Path

SOURCE_DATA_DIR = Path("/home/wouter/embody/labs/veldt-scale/data")
DEFAULT_OUT_BASE = Path("/home/wouter/embody/labs/veldt-events/data")

OCCURRED_AT = "2026-12-18T12:00:00Z"
VIA = "export"
BY = "export"

ADMIN_PASSWORD = "veldt-stress-admin-pass-2026"
ADMIN_SALT = "veldt_events_salt_2026"

WRITE_BUFFER = 4 * 1024 * 1024
CHUNK_SIZE = 50_000

_CLEAN_JSON_RE = re.compile(r'["\\\x00-\x1f]')
_jdumps = json.dumps


def _jstr(val: str | None) -> str:
    if not val:
        return '""'
    if _CLEAN_JSON_RE.search(val) is None:
        return f'"{val}"'
    return _jdumps(val, ensure_ascii=False)


def _date10(val: str | None) -> str:
    if not val:
        return ""
    return val[:10] if isinstance(val, str) else str(val)[:10]


def _dump_envelope(stream_tag: str, seq: int, name: str, payload: dict) -> str:
    return _jdumps(
        {
            "id": f"{stream_tag}{seq:014x}",
            "seq": seq,
            "name": name,
            "occurred_at": OCCURRED_AT,
            "via": VIA,
            "by": BY,
            "payload": payload,
        },
        separators=(",", ":"),
        ensure_ascii=False,
    ) + "\n"


def _open_ro_sqlite(db_path: Path) -> sqlite3.Connection:
    con = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    con.execute("PRAGMA cache_size = -131072")
    con.execute("PRAGMA mmap_size = 268435456")
    con.execute("PRAGMA temp_store = MEMORY")
    return con


def _export_root(con: sqlite3.Connection, path: Path) -> tuple[int, int]:
    path.parent.mkdir(parents=True, exist_ok=True)
    seq = 0
    tag = "00"
    with path.open("w", encoding="utf-8", buffering=WRITE_BUFFER) as f:
        def emit(name: str, payload: dict) -> None:
            nonlocal seq
            seq += 1
            f.write(_dump_envelope(tag, seq, name, payload))

        row = con.execute(
            "SELECT naam, adres, postcode, plaats, telefoon, email, website, kvk, btw, iban "
            "FROM bedrijf WHERE id = 1"
        ).fetchone()
        if row:
            emit("bedrijf.saved", {
                "b": {
                    "naam": row[0] or "",
                    "adres": row[1] or "",
                    "postcode": row[2] or "",
                    "plaats": row[3] or "",
                    "telefoon": row[4] or "",
                    "email": row[5] or "",
                    "website": row[6] or "",
                    "kvk": row[7] or "",
                    "btw": row[8] or "",
                    "iban": row[9] or "",
                }
            })

        for r in con.execute(
            "SELECT id, code, naam, prijs_euro, is_menu, is_klein, is_gratis, is_bijgerecht, actief "
            "FROM producttypen ORDER BY id"
        ):
            emit("product.saved", {
                "p": {
                    "id": int(r[0]),
                    "code": r[1] or "",
                    "naam": r[2] or "",
                    "prijsEuro": float(r[3]),
                    "isMenu": bool(r[4]),
                    "isKlein": bool(r[5]),
                    "isGratis": bool(r[6]),
                    "isBijgerecht": bool(r[7]),
                    "actief": bool(r[8]),
                }
            })

        for r in con.execute(
            "SELECT id, bestellingen_per_maand, korting_euro FROM korting_staffels ORDER BY id"
        ):
            emit("staffel.saved", {
                "k": {
                    "id": int(r[0]),
                    "bestellingenPerMaand": int(r[1]),
                    "kortingEuro": float(r[2]),
                }
            })

        for r in con.execute(
            "SELECT id, naam, volgorde_gebied FROM bezorggebieden ORDER BY id"
        ):
            emit("gebied.saved", {
                "g": {
                    "id": int(r[0]),
                    "naam": r[1] or "",
                    "volgordeGebied": int(r[2]),
                }
            })

        for r in con.execute("SELECT id, naam FROM bezorgers ORDER BY id"):
            emit("bezorger.saved", {
                "b": {
                    "id": int(r[0]),
                    "naam": r[1] or "",
                }
            })

        links_by_b: dict[int, list[int]] = collections.defaultdict(list)
        for bid, gid in con.execute("SELECT bezorger_id, gebied_id FROM bezorger_gebieden"):
            links_by_b[int(bid)].append(int(gid))
        for bid in sorted(links_by_b):
            emit("bezorger.gebieden", {
                "bezorgerId": bid,
                "gebiedIds": sorted(links_by_b[bid]),
            })

        for r in con.execute("SELECT id, naam, actief FROM betaalmethoden ORDER BY id"):
            emit("betaalmethode.saved", {
                "b": {
                    "id": int(r[0]),
                    "naam": r[1] or "",
                    "actief": bool(r[2]),
                }
            })

        cur = con.execute(
            "SELECT id, aanhef, voornaam, achternaam, telefoon, email, "
            "bezorg_straat, bezorg_huisnummer, bezorg_postcode, bezorg_plaats, "
            "factuur_straat, factuur_huisnummer, factuur_postcode, factuur_plaats, "
            "betaaltype, betaalmethode_default_id, vaste_klant, menu_elke_week, "
            "factuur_per_email, bezorggebied_id, volgorde_route, opmerkingen, "
            "start_datum, actief "
            "FROM klanten ORDER BY id"
        )
        while True:
            rows = cur.fetchmany(CHUNK_SIZE)
            if not rows:
                break
            for r in rows:
                emit("klant.saved", {
                    "k": {
                        "id": int(r[0]),
                        "aanhef": r[1] or "",
                        "voornaam": r[2] or "",
                        "achternaam": r[3] or "",
                        "telefoon": r[4] or "",
                        "email": r[5] or "",
                        "bezorgAdres": {
                            "straat": r[6] or "",
                            "huisnummer": r[7] or "",
                            "postcode": r[8] or "",
                            "plaats": r[9] or "",
                        },
                        "factuurAdres": {
                            "straat": r[10] or "",
                            "huisnummer": r[11] or "",
                            "postcode": r[12] or "",
                            "plaats": r[13] or "",
                        },
                        "betaaltype": r[14] or "WB",
                        "betaalmethodeDefaultId": int(r[15] or 0),
                        "vasteKlant": bool(r[16]),
                        "menuElkeWeek": bool(r[17]),
                        "factuurPerEmail": bool(r[18]),
                        "bezorggebiedId": int(r[19] or 0),
                        "volgordeRoute": int(r[20] or 0),
                        "opmerkingen": r[21] or "",
                        "startDatum": _date10(r[22]),
                        "actief": bool(r[23]),
                    }
                })

        for r in con.execute("SELECT id, naam, omschrijving, actief FROM recepten ORDER BY id"):
            emit("recept.saved", {
                "r": {
                    "id": int(r[0]),
                    "naam": r[1] or "",
                    "omschrijving": r[2] or "",
                    "actief": bool(r[3]),
                }
            })

        week_ab = {
            ws: (int(a or 0), int(b or 0))
            for ws, a, b in con.execute(
                "SELECT week_start, a_recept_id, b_recept_id FROM weekmenu_weekgerechten"
            )
        }
        week_dag: dict[str, dict[str, int]] = collections.defaultdict(dict)
        for ws, weekday, rid in con.execute(
            "SELECT week_start, weekday, recept_id FROM weekmenu_daggerechten ORDER BY week_start, weekday"
        ):
            week_dag[ws][str(int(weekday))] = int(rid)

        for ws, notitie in con.execute("SELECT week_start, notitie FROM weekmenus ORDER BY week_start"):
            a_id, b_id = week_ab.get(ws, (0, 0))
            emit("weekmenu.saved", {
                "weekStart": ws,
                "a": a_id,
                "b": b_id,
                "dag": dict(sorted(week_dag.get(ws, {}).items(), key=lambda kv: int(kv[0]))),
                "notitie": notitie or "",
            })

        for ws, weekday, slot, rid in con.execute(
            "SELECT week_start, weekday, slot, recept_id FROM weekmenu_toewijzingen "
            "ORDER BY week_start, weekday, slot"
        ):
            emit("weekmenu.legacy", {
                "weekStart": ws,
                "weekday": int(weekday),
                "slot": slot,
                "receptId": int(rid),
            })

    return seq, path.stat().st_size


def _export_auth(path: Path) -> tuple[int, int]:
    path.parent.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256((ADMIN_SALT + ADMIN_PASSWORD).encode("utf-8")).hexdigest()
    pw_hash = f"sha256${ADMIN_SALT}${digest}"
    line = _dump_envelope(
        "01",
        1,
        "auth.user_created",
        {
            "id": 1,
            "username": "admin",
            "name": "Admin",
            "role": "eigenaar",
            "hash": pw_hash,
            "active": True,
        },
    )
    with path.open("w", encoding="utf-8", buffering=WRITE_BUFFER) as f:
        f.write(line)
    return 1, path.stat().st_size


def _export_archive(con: sqlite3.Connection, path: Path) -> tuple[int, int]:
    path.parent.mkdir(parents=True, exist_ok=True)
    seq = 0
    tag = "02"
    cur = con.execute(
        "SELECT id, bron_id, aanhef, voornaam, achternaam, telefoon, email, "
        "start_datum, laatste_bestelling, opmerkingen, "
        "bezorg_straat, bezorg_huisnummer, bezorg_postcode, bezorg_plaats, "
        "factuur_straat, factuur_huisnummer, factuur_postcode, factuur_plaats, "
        "betaaltype, factuur_per_email, volgorde_route, bezorggebied_naam, "
        "menu_elke_week, vaste_klant, geimporteerd_klant_id "
        "FROM oude_klanten ORDER BY id ASC"
    )
    with path.open("w", encoding="utf-8", buffering=WRITE_BUFFER) as f:
        while True:
            rows = cur.fetchmany(CHUNK_SIZE)
            if not rows:
                break
            lines: list[str] = []
            append = lines.append
            for r in rows:
                seq += 1
                append(_dump_envelope(tag, seq, "oudeklant.saved", {
                    "o": {
                        "id": int(r[0]),
                        "bronId": int(r[1]),
                        "aanhef": r[2] or "",
                        "voornaam": r[3] or "",
                        "achternaam": r[4] or "",
                        "telefoon": r[5] or "",
                        "email": r[6] or "",
                        "startDatum": _date10(r[7]),
                        "laatsteBestelling": _date10(r[8]),
                        "opmerkingen": r[9] or "",
                        "bezorgAdres": {
                            "straat": r[10] or "",
                            "huisnummer": r[11] or "",
                            "postcode": r[12] or "",
                            "plaats": r[13] or "",
                        },
                        "factuurAdres": {
                            "straat": r[14] or "",
                            "huisnummer": r[15] or "",
                            "postcode": r[16] or "",
                            "plaats": r[17] or "",
                        },
                        "betaaltype": r[18] or "WB",
                        "factuurPerEmail": bool(r[19]),
                        "volgordeRoute": int(r[20] or 0),
                        "bezorggebiedNaam": r[21] or "",
                        "menuElkeWeek": bool(r[22]),
                        "vasteKlant": bool(r[23]),
                        "geimporteerdKlantId": int(r[24] or 0),
                    }
                }))
            f.write("".join(lines))
    return seq, path.stat().st_size


def _export_orders(con: sqlite3.Connection, path: Path) -> tuple[int, int]:
    path.parent.mkdir(parents=True, exist_ok=True)
    seq = 0
    prefix = f'{{"id":"03'
    mid = (
        f'","seq":'
    )
    after_seq = (
        f',"name":"bestelling.saved","occurred_at":"{OCCURRED_AT}",'
        f'"via":"{VIA}","by":"{BY}","payload":{{"b":{{"id":'
    )
    tail = "}}}\n"
    jstr = _jstr
    cur = con.execute(
        "SELECT id, klant_id, datum, producttype_id, aantal, prijs_euro, "
        "box_terug, opmerking_keuken, opmerking_bezorger "
        "FROM bestellingen ORDER BY id ASC"
    )
    with path.open("w", encoding="utf-8", buffering=WRITE_BUFFER) as f:
        while True:
            rows = cur.fetchmany(CHUNK_SIZE)
            if not rows:
                break
            lines: list[str] = []
            append = lines.append
            for oid, kid, datum, pid, aantal, prijs, box, ok, ob in rows:
                seq += 1
                d10 = datum[:10] if datum else ""
                bstr = "true" if box else "false"
                append(
                    f'{prefix}{seq:014x}{mid}{seq}{after_seq}'
                    f'{oid},"klantId":{kid},"datum":{jstr(d10)},'
                    f'"producttypeId":{pid},"aantal":{aantal},"prijsEuro":{float(prijs)},'
                    f'"boxTerug":{bstr},"opmerkingKeuken":{jstr(ok)},'
                    f'"opmerkingBezorger":{jstr(ob)}{tail}'
                )
            f.write("".join(lines))
    return seq, path.stat().st_size


def _export_facturen(con: sqlite3.Connection, path: Path) -> tuple[int, int]:
    path.parent.mkdir(parents=True, exist_ok=True)
    seq = 0
    prefix = '{"id":"04'
    mid = '","seq":'
    after_seq = (
        f',"name":"factuur.made","occurred_at":"{OCCURRED_AT}",'
        f'"via":"{VIA}","by":"{BY}","payload":{{"f":{{"id":'
    )
    tail = "}}}\n"
    jstr = _jstr
    cur = con.execute(
        "SELECT id, jaar_maand, klant_id, start_date, end_date, "
        "subtotaal_euro, korting_euro, totaal_euro, "
        "betaald, betaal_datum, betaalmethode, verstuurd_per_email "
        "FROM facturen ORDER BY id ASC"
    )
    with path.open("w", encoding="utf-8", buffering=WRITE_BUFFER) as f:
        while True:
            rows = cur.fetchmany(CHUNK_SIZE)
            if not rows:
                break
            lines: list[str] = []
            append = lines.append
            for fid, jm, kid, sd, ed, sub, kor, tot, bet, bdat, bmeth, mail in rows:
                seq += 1
                sd10 = sd[:10] if sd else ""
                ed10 = ed[:10] if ed else ""
                bd10 = bdat[:10] if bdat else ""
                bet_s = "true" if bet else "false"
                mail_s = "true" if mail else "false"
                append(
                    f'{prefix}{seq:014x}{mid}{seq}{after_seq}'
                    f'{fid},"jaarMaand":{jstr(jm)},"klantId":{kid},'
                    f'"startDate":{jstr(sd10)},"endDate":{jstr(ed10)},'
                    f'"subtotaalEuro":{float(sub)},"kortingEuro":{float(kor)},'
                    f'"totaalEuro":{float(tot)},"betaald":{bet_s},'
                    f'"betaalDatum":{jstr(bd10)},"betaalmethode":{jstr(bmeth)},'
                    f'"verstuurdPerEmail":{mail_s}{tail}'
                )
            f.write("".join(lines))
    return seq, path.stat().st_size


def export_tier(tier: str, out_dir: Path) -> dict:
    db_path = SOURCE_DATA_DIR / f"{tier}.db"
    src_manifest_path = SOURCE_DATA_DIR / f"{tier}.db.manifest.json"
    if not db_path.is_file():
        raise FileNotFoundError(f"missing source DB: {db_path}")
    if not src_manifest_path.is_file():
        raise FileNotFoundError(f"missing source manifest: {src_manifest_path}")

    src_manifest = json.loads(src_manifest_path.read_text(encoding="utf-8"))
    home_dir = out_dir / "home"
    home_dir.mkdir(parents=True, exist_ok=True)

    t0 = time.perf_counter()
    con = _open_ro_sqlite(db_path)
    try:
        root_cnt, root_bytes = _export_root(con, home_dir / "events.jsonl")
        auth_cnt, auth_bytes = _export_auth(home_dir / "sub" / "auth" / "events.jsonl")
        arch_cnt, arch_bytes = _export_archive(con, home_dir / "sub" / "archive" / "events.jsonl")
        ord_cnt, ord_bytes = _export_orders(con, home_dir / "sub" / "orders" / "events.jsonl")
        fac_cnt, fac_bytes = _export_facturen(con, home_dir / "sub" / "facturen" / "events.jsonl")
    finally:
        con.close()
    elapsed = time.perf_counter() - t0

    total_bytes = root_bytes + auth_bytes + arch_bytes + ord_bytes + fac_bytes
    manifest = {
        "tier": src_manifest["tier"],
        "seed": src_manifest["seed"],
        "golden_week_monday": src_manifest["golden_week_monday"],
        "billed_week_monday": src_manifest["billed_week_monday"],
        "golden_klant_id": src_manifest["golden_klant_id"],
        "billed_klant_id": src_manifest["billed_klant_id"],
        "billed_order_id": src_manifest["billed_order_id"],
        "billed_order_date": src_manifest["billed_order_date"],
        "active_klant_ids_sample": src_manifest["active_klant_ids_sample"],
        "home_dir": str(home_dir),
        "event_counts": {
            "root": root_cnt,
            "auth": auth_cnt,
            "archive": arch_cnt,
            "orders": ord_cnt,
            "facturen": fac_cnt,
        },
        "jsonl_bytes": {
            "root": root_bytes,
            "auth": auth_bytes,
            "archive": arch_bytes,
            "orders": ord_bytes,
            "facturen": fac_bytes,
            "total": total_bytes,
        },
        "total_jsonl_mb": round(total_bytes / (1024 * 1024), 2),
        "export_seconds": round(elapsed, 3),
    }

    (out_dir / "manifest.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    return manifest


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Export veldt-scale SQLite DB to self-envelope JSONL event home.")
    parser.add_argument("--tier", required=True, choices=("1y", "5y", "10y", "10gb"))
    parser.add_argument("--out", type=Path, default=None)
    args = parser.parse_args(argv)

    out_dir = args.out if args.out is not None else (DEFAULT_OUT_BASE / args.tier)
    manifest = export_tier(args.tier, out_dir)
    print(json.dumps(manifest, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
