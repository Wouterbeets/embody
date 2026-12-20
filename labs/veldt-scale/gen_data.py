#!/usr/bin/env python3
"""Deterministic synthetic dataset generator for Veldt scale/stress testing."""

from __future__ import annotations

import argparse
import calendar
import datetime as dt
import json
import os
import random
import sqlite3
import subprocess
import time
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
SERVER_BIN = HERE / "target-app" / "build" / "veldt-server"
ADMIN_USER = "admin"
ADMIN_PASS = "veldt-stress-admin-pass-2026\n"

GOLDEN_WEEK_MONDAY = dt.date(2026, 12, 14)
BILLED_WEEK_MONDAY = dt.date(2026, 12, 7)

AUDIT_DDL = """
CREATE TABLE IF NOT EXISTS audit_context (
  id INTEGER PRIMARY KEY CHECK(id=1),
  user_id INTEGER NOT NULL DEFAULT 0,
  job_id TEXT NOT NULL DEFAULT '',
  request_id TEXT NOT NULL DEFAULT ''
);
INSERT OR IGNORE INTO audit_context(id) VALUES(1);
UPDATE audit_context SET user_id=0, job_id='', request_id='' WHERE id=1;
CREATE TABLE IF NOT EXISTS audit_change(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
  user_id INTEGER NOT NULL,
  job_id TEXT NOT NULL,
  request_id TEXT NOT NULL,
  entity TEXT NOT NULL,
  action TEXT NOT NULL,
  before_json TEXT,
  after_json TEXT
);
CREATE INDEX IF NOT EXISTS audit_job ON audit_change(job_id,id);
CREATE TABLE IF NOT EXISTS api_request(
  key TEXT PRIMARY KEY,
  user_id INTEGER NOT NULL,
  fingerprint TEXT NOT NULL,
  state TEXT NOT NULL,
  status INTEGER,
  response BLOB,
  content_type TEXT,
  disposition TEXT,
  etag TEXT
);
CREATE TABLE IF NOT EXISTS assistant_file(
  id TEXT PRIMARY KEY,
  user_id INTEGER NOT NULL,
  job_id TEXT NOT NULL,
  filename TEXT NOT NULL,
  content_type TEXT NOT NULL,
  data BLOB NOT NULL,
  created TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
);
CREATE INDEX IF NOT EXISTS assistant_file_user ON assistant_file(user_id,created);
"""

TIERS = {
    "1y": {
        "weeks": 52,
        "active_klanten": 200,
        "inactive_klanten": 30,
        "added_oude_klanten": 1200,
        "target_gebieden_total": 8,
        "target_bezorgers_total": 4,
        "target_recepten_total": 40,
        "target_open_facturen": 120,
        "audit_rows": 100_000,
        "days_prob": 0.72,
        "side_prob": 0.65,
    },
    "5y": {
        "weeks": 260,
        "active_klanten": 600,
        "inactive_klanten": 60,
        "added_oude_klanten": 5000,
        "target_gebieden_total": 8,
        "target_bezorgers_total": 4,
        "target_recepten_total": 40,
        "target_open_facturen": 220,
        "audit_rows": 800_000,
        "days_prob": 0.74,
        "side_prob": 0.65,
    },
    "10y": {
        "weeks": 520,
        "active_klanten": 1200,
        "inactive_klanten": 100,
        "added_oude_klanten": 15000,
        "target_gebieden_total": 8,
        "target_bezorgers_total": 4,
        "target_recepten_total": 40,
        "target_open_facturen": 320,
        "audit_rows": 3_350_000,
        "days_prob": 0.70,
        "side_prob": 0.65,
    },
    "10gb": {
        "weeks": 1300,
        "active_klanten": 2000,
        "inactive_klanten": 250,
        "added_oude_klanten": 40000,
        "target_gebieden_total": 8,
        "target_bezorgers_total": 4,
        "target_recepten_total": 40,
        "target_open_facturen": 500,
        "audit_rows": 16_000_000,
        "days_prob": 0.68,
        "side_prob": 0.65,
    },
}

FIRST_NAMES = [
    "Jan", "Piet", "Kees", "Henk", "Willem", "Dirk", "Gerrit", "Johan", "Arie", "Cornelis",
    "Maria", "Anna", "Johanna", "Cornelia", "Hendrika", "Geertruida", "Wilhelmina", "Elisabeth",
    "Ingrid", "Petra", "Karin", "Anita", "Monique", "Sandra", "Martine", "Els", "Riet", "Greet",
    "Bram", "Daan", "Sem", "Lucas", "Milan", "Sander", "Jeroen", "Maarten", "Bas", "Rob",
    "Sophie", "Emma", "Julia", "Lotte", "Eva", "Sanne", "Anouk", "Nienke", "Fleur", "Maud",
    "Theo", "Frans", "Bert", "Leo", "Ton", "Hans", "Nico", "Ruud", "Klaas", "Gerard",
]

LAST_NAMES = [
    "Bakker", "Jansen", "de Vries", "van den Berg", "van Dijk", "Janssen", "Visser", "Smit",
    "Meijer", "de Boer", "Mulder", "de Groot", "Bos", "Vos", "Peters", "Hendriks", "van Leeuwen",
    "Dekker", "Brouwer", "de Wit", "Dijkstra", "Smits", "de Graaf", "van der Meer", "van der Linden",
    "Kok", "Jacobs", "de Haan", "Vermeer", "van den Heuvel", "van der Veen", "van den Broek",
    "de Bruijn", "de Bruin", "van der Heijden", "Schouten", "van Beek", "Willems", "van Vliet",
    "van de Ven", "Hoekstra", "Maas", "Verhoeven", "Koster", "van Dam", "van der Wal", "Prins",
    "Blom", "Huisman", "Peeters", "de Jonge", "Kuipers", "van Veen", "Post", "Kuiper", "Veenstra",
]

AANHEFFEN = ["Dhr.", "Mevr.", "Fam.", ""]

STREETS = [
    "Kennemerstraatweg", "Westerweg", "Heerenweg", "Stationsweg", "Dorpsstraat", "Zanddijk",
    "Oosterzijweg", "Kerkweg", "Molenweg", "Zeeweg", "Bergerweg", "Alkmaarderstraatweg",
    "Rijksstraatweg", "Noordweg", "Zuidweg", "Eeuwigelaan", "Vondelstraat", "Rembrandtlaan",
    "Beatrixlaan", "Wilhelminalaan", "Prins Bernhardstraat", "Lindenlaan", "Beukenlaan",
    "Eikenlaan", "Berkenlaan", "Herenstraat", "Nieuwstraat", "Hoofdstraat", "Schoolstraat",
    "Kade", "Havenweg", "Duinweg", "Bosweg", "Slotweg", "Kasteelweg", "Lamoraalweg",
]

PLACES = [
    ("Heiloo", "1851", "1852"),
    ("Alkmaar", "1811", "1815"),
    ("Limmen", "1906", "1906"),
    ("Egmond aan Zee", "1931", "1931"),
    ("Egmond aan den Hoef", "1934", "1934"),
    ("Bergen", "1861", "1862"),
    ("Schoorl", "1871", "1871"),
    ("Castricum", "1901", "1902"),
]

BETAALMETHODEN_HIST = ["Bankoverschrijving", "Bankoverschrijving", "Bankoverschrijving", "iDEAL", "PIN", "Contant"]

RECEPT_CATALOG = [
    ("Boerenkool met rookworst", "Verse boerenkoolstamppot, jus en Gelderse rookworst"),
    ("Hutspot met klapstuk", "Gestoofd rundvlees met wortel, ui en aardappelpuree"),
    ("Zuurkool met spek", "Zachte zuurkoolstamppot met uitgebakken spekjes"),
    ("Andijviestamppot", "Rauwe andijvie met gehaktbal en jus"),
    ("Biefstuk met pepersaus", "Malse biefstuk, gebakken aardappelen en haricots verts"),
    ("Kipsate met pindasaus", "Gegrilde kippendijen, kroepoek en basmatirijst"),
    ("Gebakken scholfilet", "Scholfilet met remouladesaus en gekookte aardappelen"),
    ("Kabeljauw in mosterdsaus", "Gepocheerde kabeljauw met spinazie en puree"),
    ("Zalmfilet dillesaus", "Ovengebakken zalm met broccoli en krieltjes"),
    ("Gehaktbal in jus", "Ouderwetse rundergehaktbal, bloemkool en aardappelen"),
    ("Hachee met rode kool", "Langzaam gegaard rundvlees met appelrodekool"),
    ("Draadjesvlees", "Mals stoofvlees met sperziebonen en kruimige aardappelen"),
    ("Nasi goreng speciaal", "Gewokte rijst met kip, ei en atjar"),
    ("Bami goreng", "Gekruide bami met varkensvlees en satesaus"),
    ("Lasagne bolognese", "Ovenschotel met rundergehakt, tomatensaus en kaas"),
    ("Vegetarische lasagne", "Courgette, aubergine, spinazie en ricotta"),
    ("Spaghetti carbonara", "Pasta met pancetta, roomsaus en Parmezaanse kaas"),
    ("Penne met kip pesto", "Volkoren penne met romige basilicumpesto"),
    ("Chili con carne", "Bonen, rundergehakt, tomaat en rijst"),
    ("Rode curry met tofu", "Milde Thaise curry met groenten en jasmijnrijst"),
    ("Kip kerrie", "Kipfilet in zachte kerriesaus met ananas en rijst"),
    ("Snert met roggebrood", "Stevige erwtensoep met rookworst en katenspek"),
    ("Preistamppot met zalm", "Romige preipuree met warmgerookte zalm"),
    ("Witlof ham en kaas", "Gegratineerde witlof met krieltjes"),
    ("Runderstoofpotje", "Met laurier, ui en winterwortel"),
    ("Varkenshaas champignonsaus", "Varkenshaas medaillons met roerbakgroente"),
    ("Kipfilet stroganoff", "Paprika, ui en champignons in romige saus"),
    ("Pangafilet tomaat", "Witte vis met mediterrane groenten"),
    ("Spruitjesstamppot", "Met spekjes, ui en mosterdjus"),
    ("Rode bieten met hachee", "Zoetzure bieten met stoofvlees"),
    ("Bietenhutspot", "Met geitenkaas en walnoten"),
    ("Goulash met rijst", "Hongaarse stoofschotel met paprika"),
    ("Shoarma schotel", "Gekruid vlees met aardappelpartjes en knoflooksaus"),
    ("Ravioli spinazie", "Gevulde pasta met tomaten-basilicumsaus"),
    ("Kip pilav", "Perzik, paprika en rijst in tomatensaus"),
    ("Vispannetje Noordzee", "Mix van witvis, zalm en garnalen in dillesaus"),
    ("Balkenbrij met appel", "Streekgerecht met gebakken appeltjes en stroop"),
    ("Kippendij teriyaki", "Met paksoi en noedels"),
    ("Kalfsragout met rijst", "Zachte ragout met doperwten en worteltjes"),
    ("Bloemkool ovenschotel", "Met gehakt, kerrie en aardappelpuree"),
]

KITCHEN_NOTES = [
    "", "", "", "", "", "", "", "", "", "",
    "Geen ui", "Extra jus", "Zoutarm", "Kleine portie groente", "Zonder saus",
    "Lactosevrij", "Glutenvrij", "Puree goed fijn", "Geen peper", "Aparte verpakking",
]

DELIVERY_NOTES = [
    "", "", "", "", "", "", "", "", "", "", "", "",
    "Achterom brengen", "Aanbellen en even wachten", "Binnen neerzetten", "Bel 2x",
    "Bij de buren op nr 12", "Sleutelkluisje links", "Tweede deur links", "Zetten op tuintafel",
]

Oude_NOTES = [
    "", "", "", "", "", "Oud TAT-archief", "Tijdelijk gepauzeerd", "Verhuisd",
    "Betaalde per automatische incasso", "Alleen op vrijdag", "Dieet: zoutarm",
]


def remove_existing_db(db_path: Path) -> None:
    for suffix in ("", "-wal", "-shm", "-journal"):
        p = Path(str(db_path) + suffix)
        if p.exists():
            p.unlink()


def bootstrap_db(db_path: Path) -> None:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    remove_existing_db(db_path)
    if not SERVER_BIN.exists():
        raise FileNotFoundError(f"Missing server binary: {SERVER_BIN}")
    proc = subprocess.run(
        [str(SERVER_BIN), "-db", str(db_path), "-bootstrap-admin", ADMIN_USER],
        input=ADMIN_PASS,
        text=True,
        capture_output=True,
        check=True,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"Bootstrap failed: {proc.stderr}")


def ensure_audit_tables(con: sqlite3.Connection) -> None:
    row = con.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name='audit_change'"
    ).fetchone()
    if row is None:
        con.executescript(AUDIT_DDL)
    else:
        # Ensure context row exists and triggers are dropped if any exist for fast bulk insert
        con.execute("INSERT OR IGNORE INTO audit_context(id) VALUES(1)")
    triggers = con.execute(
        "SELECT name FROM sqlite_master WHERE type='trigger' AND name LIKE 'audit_%'"
    ).fetchall()
    for (tname,) in triggers:
        con.execute(f'DROP TRIGGER IF EXISTS "{tname}"')


def month_end(year: int, month: int) -> dt.date:
    return dt.date(year, month, calendar.monthrange(year, month)[1])


def calc_discount(is_vaste: bool, menu_count: int, staffels: list[tuple[int, float]]) -> float:
    if not is_vaste:
        return 0.0
    best = 0.0
    for threshold, amount in staffels:
        if menu_count >= threshold and amount > best:
            best = amount
    return best


def chunk_insert(con: sqlite3.Connection, sql: str, rows: list[tuple], chunk_size: int = 50_000) -> None:
    if not rows:
        return
    if len(rows) <= chunk_size:
        con.executemany(sql, rows)
        return
    for i in range(0, len(rows), chunk_size):
        con.executemany(sql, rows[i : i + chunk_size])


def make_postcode(rng: random.Random, prefix_a: str, prefix_b: str) -> str:
    prefix = prefix_a if rng.random() < 0.5 else prefix_b
    c1 = chr(rng.randint(65, 90))
    c2 = chr(rng.randint(65, 90))
    return f"{prefix} {c1}{c2}"


def generate_dataset(tier_name: str, db_path: Path, seed: int) -> dict:
    t0 = time.monotonic()
    cfg = TIERS[tier_name]
    rng = random.Random(seed)

    print(f"[{tier_name}] Bootstrapping fresh DB at {db_path} ...")
    bootstrap_db(db_path)

    con = sqlite3.connect(str(db_path), isolation_level=None)
    con.execute("PRAGMA synchronous=OFF")
    con.execute("PRAGMA journal_mode=WAL")
    con.execute("PRAGMA cache_size=-256000")
    con.execute("PRAGMA temp_store=MEMORY")
    con.execute("PRAGMA foreign_keys=OFF")

    ensure_audit_tables(con)

    # Dynamic lookup of active producttypen
    prod_rows = con.execute(
        "SELECT id, code, prijs_euro FROM producttypen WHERE actief=1"
    ).fetchall()
    prods = {code: (pid, float(price)) for pid, code, price in prod_rows}
    for required in ("a", "b", "dag", "m", "d"):
        if required not in prods:
            raise RuntimeError(f"Missing active product code {required!r}; found {list(prods)}")

    p_a_id, p_a_price = prods["a"]
    p_b_id, p_b_price = prods["b"]
    p_dag_id, p_dag_price = prods["dag"]
    p_m_id, p_m_price = prods["m"]
    p_d_id, p_d_price = prods["d"]
    menu_prod_ids = (p_a_id, p_b_id, p_dag_id)
    menu_prod_prices = (p_a_price, p_b_price, p_dag_price)
    side_prod_ids = (p_m_id, p_d_id)
    side_prod_prices = (p_m_price, p_d_price)

    staffels = [
        (int(n), float(k))
        for n, k in con.execute(
            "SELECT bestellingen_per_maand, korting_euro FROM korting_staffels ORDER BY bestellingen_per_maand"
        ).fetchall()
    ]
    betaalmethoden = con.execute(
        "SELECT id, naam FROM betaalmethoden WHERE actief=1 ORDER BY id"
    ).fetchall()
    bm_ids = [r[0] for r in betaalmethoden] or [None]
    bm_names = [r[1] for r in betaalmethoden] or ["Bankoverschrijving"]

    # Check max existing IDs so generated rows sit cleanly above seeded rows
    max_gebied_id = con.execute("SELECT COALESCE(MAX(id), 0) FROM bezorggebieden").fetchone()[0]
    existing_gebieden_cnt = con.execute("SELECT COUNT(*) FROM bezorggebieden").fetchone()[0]
    max_bezorger_id = con.execute("SELECT COALESCE(MAX(id), 0) FROM bezorgers").fetchone()[0]
    existing_bezorgers_cnt = con.execute("SELECT COUNT(*) FROM bezorgers").fetchone()[0]
    max_recept_id = con.execute("SELECT COALESCE(MAX(id), 0) FROM recepten").fetchone()[0]
    existing_recept_cnt = con.execute("SELECT COUNT(*) FROM recepten").fetchone()[0]
    max_oude_bron_id = con.execute("SELECT COALESCE(MAX(bron_id), 0) FROM oude_klanten").fetchone()[0]
    max_klant_id = con.execute("SELECT COALESCE(MAX(id), 0) FROM klanten").fetchone()[0]

    con.execute("BEGIN")

    # 1. Ensure target bezorggebieden (total 8)
    extra_gebieden_names = ["Castricum", "Heiloo Noord", "Alkmaar Zuid", "Warmenhuizen"]
    next_gebied_id = max(max_gebied_id + 1, 100)
    to_add = max(0, cfg["target_gebieden_total"] - existing_gebieden_cnt)
    for i in range(to_add):
        name = extra_gebieden_names[i] if i < len(extra_gebieden_names) else f"Gebied {i+1}"
        con.execute(
            "INSERT INTO bezorggebieden (id, naam, volgorde_gebied) VALUES (?, ?, ?)",
            (next_gebied_id + i, name, 7 + i),
        )
    all_gebieden = con.execute(
        "SELECT id, naam FROM bezorggebieden ORDER BY volgorde_gebied, id"
    ).fetchall()
    delivery_gebied_ids = [gid for gid, gname in all_gebieden if gname.lower() != "afhalen"]
    if not delivery_gebied_ids:
        delivery_gebied_ids = [all_gebieden[0][0]]
    gebied_names = [gname for _, gname in all_gebieden]

    # 2. Ensure target bezorgers (total 4)
    extra_bezorger_names = ["Ronde 3 Kust", "Ronde 4 Castricum", "Reserve ronde"]
    next_bezorger_id = max(max_bezorger_id + 1, 100)
    to_add = max(0, cfg["target_bezorgers_total"] - existing_bezorgers_cnt)
    for i in range(to_add):
        bname = extra_bezorger_names[i] if i < len(extra_bezorger_names) else f"Ronde {i+3}"
        bid = next_bezorger_id + i
        con.execute("INSERT INTO bezorgers (id, naam) VALUES (?, ?)", (bid, bname))
        # Link to 1-2 gebieden
        for gid in delivery_gebied_ids[-2:]:
            con.execute(
                "INSERT OR IGNORE INTO bezorger_gebieden (bezorger_id, gebied_id) VALUES (?, ?)",
                (bid, gid),
            )

    # 3. Ensure target recepten (total 40)
    next_recept_id = max(max_recept_id + 1, 100)
    to_add = max(0, cfg["target_recepten_total"] - existing_recept_cnt)
    for i in range(to_add):
        rname, rdesc = RECEPT_CATALOG[i % len(RECEPT_CATALOG)]
        if i >= len(RECEPT_CATALOG):
            rname = f"{rname} #{i+1}"
        con.execute(
            "INSERT INTO recepten (id, naam, omschrijving, actief) VALUES (?, ?, ?, 1)",
            (next_recept_id + i, rname, rdesc),
        )
    all_recept_ids = [r[0] for r in con.execute("SELECT id FROM recepten ORDER BY id").fetchall()]

    # 4. Generate weeks timeline ending at Friday 2026-12-18
    num_weeks = cfg["weeks"]
    first_monday = GOLDEN_WEEK_MONDAY - dt.timedelta(weeks=num_weeks - 1)
    week_mondays = [first_monday + dt.timedelta(weeks=w) for w in range(num_weeks)]
    week_monday_strs = [d.isoformat() for d in week_mondays]
    week_sunday_strs = [(d + dt.timedelta(days=6)).isoformat() for d in week_mondays]
    week_ym_strs = [(d + dt.timedelta(days=6)).strftime("%Y%m") for d in week_mondays]
    # Precompute Mon-Fri date strings for every week
    week_day_strs = [
        [(m + dt.timedelta(days=dow)).isoformat() for dow in range(5)]
        for m in week_mondays
    ]
    billed_week_idx = week_mondays.index(BILLED_WEEK_MONDAY)
    golden_week_idx = week_mondays.index(GOLDEN_WEEK_MONDAY)

    # 5. Populate weekmenus + weekmenu_weekgerechten + weekmenu_daggerechten
    wm_rows = []
    ww_rows = []
    wd_rows = []
    for wi, ws in enumerate(week_monday_strs):
        notitie = ""
        if wi == golden_week_idx:
            notitie = "Kerstweek voorbereiding - geen facturen gegenereerd"
        elif wi == billed_week_idx:
            notitie = "Gefactureerde referentieweek"
        elif wi % 4 == 0:
            notitie = f"Seizoensmenu week {week_mondays[wi].isocalendar().week}"
        wm_rows.append((ws, notitie))
        a_rec = all_recept_ids[(wi * 2) % len(all_recept_ids)]
        b_rec = all_recept_ids[(wi * 2 + 1) % len(all_recept_ids)]
        ww_rows.append((ws, a_rec, b_rec))
        for dow in range(1, 6):
            d_rec = all_recept_ids[(wi * 5 + dow + 3) % len(all_recept_ids)]
            wd_rows.append((ws, dow, d_rec))

    con.executemany("INSERT INTO weekmenus (week_start, notitie) VALUES (?, ?)", wm_rows)
    con.executemany(
        "INSERT INTO weekmenu_weekgerechten (week_start, a_recept_id, b_recept_id) VALUES (?, ?, ?)",
        ww_rows,
    )
    con.executemany(
        "INSERT INTO weekmenu_daggerechten (week_start, weekday, recept_id) VALUES (?, ?, ?)",
        wd_rows,
    )

    # 6. Generate klanten (active + historical inactive)
    # Mix: WB 55%, WC 15%, MB 20%, MC 10%
    def assign_betaaltype(idx: int) -> str:
        r = idx % 20
        if r < 11:
            return "WB"
        if r < 14:
            return "WC"
        if r < 18:
            return "MB"
        return "MC"

    n_active = cfg["active_klanten"]
    n_inactive = cfg["inactive_klanten"]
    start_klant_id = max(max_klant_id + 1, 1000)

    klanten_rows = []
    # Keep fast parallel arrays for order/invoice generation
    active_ids = []
    active_bt = []
    active_vaste = []
    active_freq_tier = []  # 0=normal, 1=heavy (hits 11/15/19 menu thresholds)
    active_names = []
    active_gebieden = []

    inactive_meta = []  # (kid, bt, vaste, start_w, end_w)

    # Guarantee plenty of Bakker and Jansen in active klanten
    for i in range(n_active):
        kid = start_klant_id + i
        aanhef = AANHEFFEN[i % len(AANHEFFEN)]
        voornaam = rng.choice(FIRST_NAMES)
        if i % 15 == 0:
            achternaam = "Bakker"
        elif i % 15 == 1:
            achternaam = "Jansen"
        elif i % 25 == 2:
            achternaam = "Bakker-de Vries"
        elif i % 25 == 3:
            achternaam = "Jansen-Smit"
        else:
            achternaam = rng.choice(LAST_NAMES)
        place, pc_a, pc_b = rng.choice(PLACES)
        street = rng.choice(STREETS)
        housenr = str(rng.randint(1, 180)) + (rng.choice(["A", "B", "bis"]) if rng.random() < 0.1 else "")
        pc = make_postcode(rng, pc_a, pc_b)
        bt = assign_betaaltype(i)
        vaste = 1 if (i % 100) < 35 else 0
        # Ensure first several WB customers are vaste_klant=1 for golden selection
        if i == 0:
            bt = "WB"
            vaste = 1
            achternaam = "Bakker"
        elif i == 1:
            bt = "WB"
            vaste = 1
            achternaam = "Jansen"
        menu_elke_week = 1 if (vaste and rng.random() < 0.45) else 0
        factuur_per_email = 1 if (bt in ("WB", "MB") and rng.random() < 0.72) else 0
        gid = delivery_gebied_ids[i % len(delivery_gebied_ids)]
        route_volg = (i // len(delivery_gebied_ids)) + 1
        bm_id = bm_ids[0] if bt in ("WB", "MB") else bm_ids[min(1, len(bm_ids) - 1)]
        start_offset = rng.randint(0, max(1, min(num_weeks - 1, 20)))
        start_datum = (first_monday + dt.timedelta(weeks=start_offset)).isoformat()
        email = f"{voornaam.lower()}.{achternaam.lower().replace(' ', '').replace('-', '')}.{kid}@voorbeeld.nl"
        tel = f"072-{rng.randint(5000000, 5999999)}"
        opm = "Dieet: zoutarm" if rng.random() < 0.08 else ("Bel even bij aankomst" if rng.random() < 0.08 else "")

        klanten_rows.append((
            kid, aanhef, voornaam, achternaam, tel, email,
            street, housenr, pc, place,
            street, housenr, pc, place,
            bt, bm_id, vaste, menu_elke_week, factuur_per_email,
            gid, route_volg, opm, start_datum, 1,
        ))
        active_ids.append(kid)
        active_bt.append(bt)
        active_vaste.append(vaste)
        # ~35% of vaste klanten order heavier volumes (hitting 11, 15, 19+ monthly/weekly thresholds)
        active_freq_tier.append(1 if (vaste and (i % 3 != 0)) else 0)
        active_names.append(f"{voornaam} {achternaam}")
        active_gebieden.append(gid)

    # Inactive customers (historical orders & invoices only; NO orders in golden_week_monday or billed_week_monday)
    for j in range(n_inactive):
        kid = start_klant_id + n_active + j
        aanhef = rng.choice(AANHEFFEN)
        voornaam = rng.choice(FIRST_NAMES)
        achternaam = "Bakker" if j % 10 == 0 else ("Jansen" if j % 10 == 1 else rng.choice(LAST_NAMES))
        place, pc_a, pc_b = rng.choice(PLACES)
        street = rng.choice(STREETS)
        housenr = str(rng.randint(1, 180))
        pc = make_postcode(rng, pc_a, pc_b)
        bt = "WB" if j % 5 < 3 else "WC"  # mostly weekly for invoice density realism
        vaste = 1 if j % 3 == 0 else 0
        gid = delivery_gebied_ids[j % len(delivery_gebied_ids)]
        bm_id = bm_ids[0] if bt in ("WB", "MB") else bm_ids[min(1, len(bm_ids) - 1)]
        start_w = 0
        end_w = max(1, billed_week_idx - 2)  # strictly before billed & golden weeks
        start_datum = week_monday_strs[start_w]
        email = f"{voornaam.lower()}.{achternaam.lower().replace(' ', '')}.{kid}@oud.voorbeeld.nl"
        tel = f"072-{rng.randint(5000000, 5999999)}"
        klanten_rows.append((
            kid, aanhef, voornaam, achternaam, tel, email,
            street, housenr, pc, place,
            street, housenr, pc, place,
            bt, bm_id, vaste, 0, 1,
            gid, 90 + j, "Voormalige klant (archief)", start_datum, 0,
        ))
        inactive_meta.append((kid, bt, vaste, start_w, end_w))

    con.executemany(
        """INSERT INTO klanten (
          id, aanhef, voornaam, achternaam, telefoon, email,
          bezorg_straat, bezorg_huisnummer, bezorg_postcode, bezorg_plaats,
          factuur_straat, factuur_huisnummer, factuur_postcode, factuur_plaats,
          betaaltype, betaalmethode_default_id, vaste_klant, menu_elke_week,
          factuur_per_email, bezorggebied_id, volgorde_route, opmerkingen,
          start_datum, actief
        ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        klanten_rows,
    )

    # 7. Populate added oude_klanten starting well above max seeded bron_id
    start_bron_id = max(max_oude_bron_id + 1000, 100_000)
    oude_rows = []
    for i in range(cfg["added_oude_klanten"]):
        bron_id = start_bron_id + i
        aanhef = rng.choice(AANHEFFEN)
        voornaam = rng.choice(FIRST_NAMES)
        if i % 18 == 0:
            achternaam = "Bakker"
        elif i % 18 == 1:
            achternaam = "Jansen"
        else:
            achternaam = rng.choice(LAST_NAMES)
        place, pc_a, pc_b = rng.choice(PLACES)
        street = rng.choice(STREETS)
        housenr = str(rng.randint(1, 220))
        pc = make_postcode(rng, pc_a, pc_b)
        bt = assign_betaaltype(i)
        days_ago_last = rng.randint(30, max(365, num_weeks * 7))
        last_date = GOLDEN_WEEK_MONDAY - dt.timedelta(days=days_ago_last)
        start_date = last_date - dt.timedelta(days=rng.randint(60, 1200))
        gebied_naam = gebied_names[i % len(gebied_names)]
        tel = f"072-{rng.randint(4000000, 5999999)}"
        email = f"{voornaam.lower()}.{achternaam.lower().replace(' ', '')}.{bron_id}@archief.nl" if (i % 3 == 0) else ""
        opm = rng.choice(Oude_NOTES)
        oude_rows.append((
            bron_id, aanhef, voornaam, achternaam, tel, email,
            start_date.isoformat(), last_date.isoformat(), opm,
            street, housenr, pc, place,
            street, housenr, pc, place,
            bt, 1 if (i % 4 == 0) else 0, (i % 60) + 1, gebied_naam,
            1 if (i % 5 == 0) else 0, 1 if (i % 3 == 0) else 0, None,
        ))
    chunk_insert(
        con,
        """INSERT INTO oude_klanten (
          bron_id, aanhef, voornaam, achternaam, telefoon, email,
          start_datum, laatste_bestelling, opmerkingen,
          bezorg_straat, bezorg_huisnummer, bezorg_postcode, bezorg_plaats,
          factuur_straat, factuur_huisnummer, factuur_postcode, factuur_plaats,
          betaaltype, factuur_per_email, volgorde_route, bezorggebied_naam,
          menu_elke_week, vaste_klant, geimporteerd_klant_id
        ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        oude_rows,
    )
    del oude_rows

    # 8. Generate bestellingen and facturen in streaming chunks
    print(f"[{tier_name}] Generating bestellingen & facturen ({num_weeks} weeks, {n_active} active + {n_inactive} inactive klanten) ...")
    order_sql = """INSERT INTO bestellingen (
      id, klant_id, datum, producttype_id, aantal, prijs_euro,
      box_terug, opmerking_keuken, opmerking_bezorger
    ) VALUES (?,?,?,?,?,?,?,?,?)"""
    invoice_sql = """INSERT INTO facturen (
      id, jaar_maand, klant_id, start_date, end_date,
      subtotaal_euro, korting_euro, totaal_euro,
      betaald, betaal_datum, betaalmethode, verstuurd_per_email
    ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)"""

    order_batch = []
    invoice_batch = []
    next_order_id = 1
    next_invoice_id = 1
    CHUNK = 50_000

    # Monthly accumulators for MB/MC active customers:
    # month_acc[(yr, mo)][klant_idx] -> [subtotal, menu_count]
    # Flushed at week boundaries once a month is strictly earlier than the week's Monday month.
    month_acc: dict[tuple[int, int], dict[int, list]] = defaultdict(dict)
    # Only the most recent weeks/months have open invoices (~target_open_facturen)
    target_open = cfg["target_open_facturen"]
    n_weekly_active = sum(1 for bt in active_bt if bt in ("WB", "WC"))
    open_start_week = max(0, billed_week_idx - max(2, (target_open // max(1, n_weekly_active)) + 1))

    # Track golden metadata while generating
    golden_klant_id = active_ids[0]  # guaranteed WB, vaste_klant=1
    billed_klant_id = active_ids[1]  # guaranteed WB, vaste_klant=1
    billed_order_id = 0
    billed_order_date = ""
    golden_week_wb_klanten_seen: set[int] = set()

    # Pre-bind locals for hot loop speed
    days_prob = cfg["days_prob"]
    side_prob = cfg["side_prob"]
    rnd = rng.random
    randint = rng.randint
    n_knotes = len(KITCHEN_NOTES)
    n_dnotes = len(DELIVERY_NOTES)
    n_bm = len(BETAALMETHODEN_HIST)
    append_order = order_batch.append
    append_invoice = invoice_batch.append
    total_orders = 0
    total_invoices = 0
    open_invoices_emitted = 0

    def flush_month(yr: int, mo: int) -> None:
        nonlocal next_invoice_id, total_invoices, open_invoices_emitted
        acc_map = month_acc.pop((yr, mo), None)
        if not acc_map:
            return
        # NEVER generate monthly invoices for December 2026 (golden week month)!
        if yr == 2026 and mo == 12:
            return
        m_start = dt.date(yr, mo, 1).isoformat()
        m_end_d = month_end(yr, mo)
        m_end = m_end_d.isoformat()
        ym = f"{yr:04d}{mo:02d}"
        pay_d = (m_end_d + dt.timedelta(days=5)).isoformat()
        for ci, stats in acc_map.items():
            sub, mcnt = stats
            if sub <= 0.0:
                continue
            vaste = active_vaste[ci] == 1
            kort = calc_discount(vaste, mcnt, staffels)
            tot = round(sub - kort, 2)
            sub_r = round(sub, 2)
            is_open = (yr == 2026 and mo == 11 and open_invoices_emitted < target_open // 4)
            if is_open:
                betaald = 0
                bdate = None
                bm = ""
                open_invoices_emitted += 1
            else:
                betaald = 1
                bdate = pay_d
                bm = BETAALMETHODEN_HIST[ci % n_bm]
            append_invoice((
                next_invoice_id, ym, active_ids[ci], m_start, m_end,
                sub_r, kort, tot, betaald, bdate, bm, 1 if (ci % 4 != 0) else 0,
            ))
            next_invoice_id += 1
            total_invoices += 1

    # Track inactive customer lookup by week
    inactive_by_week: dict[int, list[tuple[int, str, int]]] = defaultdict(list)
    for kid, bt, vaste, sw, ew in inactive_meta:
        for w in range(sw, ew):
            inactive_by_week[w].append((kid, bt, vaste))

    for wi in range(num_weeks):
        w_days = week_day_strs[wi]
        w_start = week_monday_strs[wi]
        w_end = week_sunday_strs[wi]
        w_ym = week_ym_strs[wi]
        is_golden_week = (wi == golden_week_idx)
        is_billed_week = (wi == billed_week_idx)
        pay_date_default = (week_mondays[wi] + dt.timedelta(days=11)).isoformat()

        # Check month rollover for each day's month (for MB/MC)
        for ci in range(n_active):
            kid = active_ids[ci]
            bt = active_bt[ci]
            is_weekly = bt in ("WB", "WC")
            vaste = active_vaste[ci] == 1
            heavy = active_freq_tier[ci] == 1
            w_sub = 0.0
            w_menu_cnt = 0

            if is_golden_week or is_billed_week:
                # Guarantee rich deterministic orders across ALL active customers in both golden weeks
                # Every active customer orders on Mon, Wed, Fri (plus extra days for heavy/deterministic spread)
                if heavy:
                    day_indices = (0, 1, 2, 3, 4)
                else:
                    day_indices = (0, 2, 4) if (ci % 2 == 0) else (0, 1, 3, 4)
                if is_golden_week and bt == "WB":
                    golden_week_wb_klanten_seen.add(kid)
                for di in day_indices:
                    dstr = w_days[di]
                    # Deterministic mix covering a, b, dag, m, d
                    mp = (ci + wi + di) % 3
                    pid = menu_prod_ids[mp]
                    price = menu_prod_prices[mp]
                    aantal = 2 if (heavy and di in (0, 4)) else 1
                    oid = next_order_id
                    next_order_id += 1
                    append_order((
                        oid, kid, dstr, pid, aantal, price,
                        1 if (di == 4 and ci % 3 == 0) else 0,
                        KITCHEN_NOTES[(ci + di) % n_knotes],
                        DELIVERY_NOTES[(ci + di) % n_dnotes],
                    ))
                    total_orders += 1
                    w_sub += price * aantal
                    w_menu_cnt += aantal
                    if is_billed_week and kid == billed_klant_id and billed_order_id == 0:
                        billed_order_id = oid
                        billed_order_date = dstr
                    # Side items covering m and d evenly
                    if (ci + di) % 2 == 0:
                        sp = ((ci + di) // 2) % 2
                        spid = side_prod_ids[sp]
                        sprice = side_prod_prices[sp]
                        append_order((
                            next_order_id, kid, dstr, spid, 1, sprice, 0, "", "",
                        ))
                        next_order_id += 1
                        total_orders += 1
                        w_sub += sprice
                    if not is_weekly:
                        dm_y = int(dstr[:4])
                        dm_m = int(dstr[5:7])
                        if not (dm_y == 2026 and dm_m == 12):
                            m_bucket = month_acc[(dm_y, dm_m)]
                            add_amt = price * aantal + (sprice if (ci + di) % 2 == 0 else 0.0)
                            acc = m_bucket.get(ci)
                            if acc is None:
                                m_bucket[ci] = [add_amt, aantal]
                            else:
                                acc[0] += add_amt
                                acc[1] += aantal
            else:
                # Normal historical week
                p_day = 0.86 if heavy else days_prob
                for di in range(5):
                    if rnd() > p_day:
                        continue
                    dstr = w_days[di]
                    mp = int(rnd() * 3)
                    pid = menu_prod_ids[mp]
                    price = menu_prod_prices[mp]
                    aantal = 2 if (heavy and rnd() < 0.35) else (2 if rnd() < 0.08 else 1)
                    append_order((
                        next_order_id, kid, dstr, pid, aantal, price,
                        1 if (di == 4 and rnd() < 0.3) else 0,
                        KITCHEN_NOTES[randint(0, n_knotes - 1)],
                        DELIVERY_NOTES[randint(0, n_dnotes - 1)],
                    ))
                    next_order_id += 1
                    total_orders += 1
                    line_total = price * aantal
                    w_sub += line_total
                    w_menu_cnt += aantal
                    if rnd() < side_prob:
                        sp = 0 if rnd() < 0.48 else 1
                        spid = side_prod_ids[sp]
                        sprice = side_prod_prices[sp]
                        append_order((
                            next_order_id, kid, dstr, spid, 1, sprice, 0, "", "",
                        ))
                        next_order_id += 1
                        total_orders += 1
                        line_total += sprice
                        w_sub += sprice
                    if not is_weekly:
                        dm_y = int(dstr[:4])
                        dm_m = int(dstr[5:7])
                        if not (dm_y == 2026 and dm_m == 12):
                            m_bucket = month_acc[(dm_y, dm_m)]
                            acc = m_bucket.get(ci)
                            if acc is None:
                                m_bucket[ci] = [line_total, aantal]
                            else:
                                acc[0] += line_total
                                acc[1] += aantal

            # Emit weekly invoice for WB/WC (EXCEPT golden week!)
            if is_weekly and w_sub > 0.0 and not is_golden_week:
                kort = calc_discount(vaste, w_menu_cnt, staffels)
                tot = round(w_sub - kort, 2)
                sub_r = round(w_sub, 2)
                is_open = (
                    wi >= open_start_week
                    and open_invoices_emitted < target_open
                    and (is_billed_week or wi >= billed_week_idx - 2)
                )
                # Keep billed_klant_id's billed_week invoice open or paid cleanly; let's make it paid=0 for realistic open state
                if is_billed_week and kid == billed_klant_id:
                    is_open = False
                if is_open:
                    betaald = 0
                    bdate = None
                    bm = ""
                    open_invoices_emitted += 1
                else:
                    betaald = 1
                    bdate = pay_date_default
                    bm = BETAALMETHODEN_HIST[ci % n_bm]
                append_invoice((
                    next_invoice_id, w_ym, kid, w_start, w_end,
                    sub_r, kort, tot, betaald, bdate, bm, 1 if (ci % 4 != 0) else 0,
                ))
                next_invoice_id += 1
                total_invoices += 1

        # Inactive historical customers for this week (strictly < billed_week_idx - 1)
        if wi in inactive_by_week:
            for kid, bt, vaste in inactive_by_week[wi]:
                w_sub = 0.0
                w_menu_cnt = 0
                for di in (0, 2, 4):
                    if rnd() > 0.78:
                        continue
                    dstr = w_days[di]
                    mp = int(rnd() * 3)
                    pid = menu_prod_ids[mp]
                    price = menu_prod_prices[mp]
                    append_order((
                        next_order_id, kid, dstr, pid, 1, price, 0, "", "",
                    ))
                    next_order_id += 1
                    total_orders += 1
                    w_sub += price
                    w_menu_cnt += 1
                if w_sub > 0.0:
                    kort = calc_discount(vaste == 1, w_menu_cnt, staffels)
                    tot = round(w_sub - kort, 2)
                    append_invoice((
                        next_invoice_id, w_ym, kid, w_start, w_end,
                        round(w_sub, 2), kort, tot, 1, pay_date_default,
                        BETAALMETHODEN_HIST[kid % n_bm], 1,
                    ))
                    next_invoice_id += 1
                    total_invoices += 1

        # Flush any completed calendar months strictly before this week's Monday month
        cur_ym = (week_mondays[wi].year, week_mondays[wi].month)
        done_months = [mk for mk in month_acc if mk < cur_ym]
        if done_months:
            for mk in sorted(done_months):
                flush_month(*mk)

        if len(order_batch) >= CHUNK:
            con.executemany(order_sql, order_batch)
            order_batch.clear()
        if len(invoice_batch) >= CHUNK:
            con.executemany(invoice_sql, invoice_batch)
            invoice_batch.clear()

    # Flush remaining orders/invoices & last pre-Dec-2026 months
    for mk in sorted(list(month_acc.keys())):
        flush_month(*mk)
    if order_batch:
        con.executemany(order_sql, order_batch)
        order_batch.clear()
    if invoice_batch:
        con.executemany(invoice_sql, invoice_batch)
        invoice_batch.clear()

    # 9. Add a few periodes rows (matching GenereerFacturenVoorDatum history)
    periodes_rows = [
        (week_monday_strs[wi], week_sunday_strs[wi])
        for wi in range(num_weeks - 1)  # exclude golden_week_monday
    ]
    con.executemany("INSERT INTO periodes (start_date, end_date) VALUES (?, ?)", periodes_rows)

    # 10. Generate realistic audit_change rows matching audit.go JSON payloads
    n_audit = cfg["audit_rows"]
    print(f"[{tier_name}] Generating {n_audit:,} audit_change rows ...")
    audit_sql = """INSERT INTO audit_change (
      id, at, user_id, job_id, request_id, entity, action, before_json, after_json
    ) VALUES (?,?,?,?,?,?,?,?,?)"""
    audit_batch = []
    append_audit = audit_batch.append
    start_ts = dt.datetime(first_monday.year, first_monday.month, first_monday.day, 7, 30, 0)
    span_seconds = max(1, (num_weeks - 1) * 7 * 86400)
    # Pre-build representative realistic payloads matching audit.go triggers
    # (Mix of bestellingen inserts/updates, facturen updates, klanten updates)
    for idx in range(1, n_audit + 1):
        sec_offset = int((idx * span_seconds) / n_audit)
        ts = (start_ts + dt.timedelta(seconds=sec_offset)).strftime("%Y-%m-%dT%H:%M:%S.") + f"{idx % 1000:03d}Z"
        kid = active_ids[idx % n_active]
        oid = (idx % max(1, total_orders)) + 1
        dstr = week_day_strs[(idx // 17) % (num_weeks - 1)][idx % 5]
        mod = idx % 20
        job_id = f"job-{idx // 12:06d}" if (idx % 5 == 0) else ""
        req_id = f"1:req-{idx // 3:08d}" if (idx % 3 == 0) else ""
        if mod < 8:
            # bestellingen UPDATE (both before and after JSON, matching audit.go)
            a_old = 1
            a_new = 2 if (idx % 2 == 0) else 1
            note_new = "Geen ui" if (idx % 2 == 1) else "Extra jus"
            before = (
                f'{{"id":{oid},"klant_id":{kid},"datum":"{dstr}","producttype_id":{p_a_id},'
                f'"aantal":{a_old},"prijs_euro":{p_a_price:.2f},"box_terug":0,'
                f'"opmerking_keuken":"","opmerking_bezorger":"","tat_id":null}}'
            )
            after = (
                f'{{"id":{oid},"klant_id":{kid},"datum":"{dstr}","producttype_id":{p_b_id},'
                f'"aantal":{a_new},"prijs_euro":{p_b_price:.2f},"box_terug":1,'
                f'"opmerking_keuken":"{note_new}","opmerking_bezorger":"Aanbellen","tat_id":null}}'
            )
            append_audit((idx, ts, 1, job_id, req_id, "bestellingen", "update", before, after))
        elif mod < 14:
            # bestellingen INSERT
            before = None
            after = (
                f'{{"id":{oid},"klant_id":{kid},"datum":"{dstr}","producttype_id":{p_dag_id},'
                f'"aantal":1,"prijs_euro":{p_dag_price:.2f},"box_terug":0,'
                f'"opmerking_keuken":"Zoutarm","opmerking_bezorger":"Achterom brengen","tat_id":null}}'
            )
            append_audit((idx, ts, 1, job_id, req_id, "bestellingen", "insert", before, after))
        elif mod < 18:
            # facturen UPDATE (mark paid)
            fid = (idx % max(1, total_invoices)) + 1
            fw_idx = (idx // 17) % (num_weeks - 1)
            f_start = week_monday_strs[fw_idx]
            f_end = week_sunday_strs[fw_idx]
            ym = week_ym_strs[fw_idx]
            before = (
                f'{{"id":{fid},"jaar_maand":"{ym}","klant_id":{kid},'
                f'"start_date":"{f_start}","end_date":"{f_end}","subtotaal_euro":56.25,'
                f'"korting_euro":0.0,"totaal_euro":56.25,"betaald":0,'
                f'"betaal_datum":null,"betaalmethode":"","verstuurd_per_email":0}}'
            )
            after = (
                f'{{"id":{fid},"jaar_maand":"{ym}","klant_id":{kid},'
                f'"start_date":"{f_start}","end_date":"{f_end}","subtotaal_euro":56.25,'
                f'"korting_euro":0.0,"totaal_euro":56.25,"betaald":1,'
                f'"betaal_datum":"{f_end}","betaalmethode":"Bankoverschrijving","verstuurd_per_email":1}}'
            )
            append_audit((idx, ts, 1, job_id, req_id, "facturen", "update", before, after))
        else:
            # klanten UPDATE (full 24-col record, matching audit.go)
            nm = active_names[idx % n_active]
            parts = nm.split(" ", 1)
            fn = parts[0]
            ln = parts[1] if len(parts) > 1 else "Bakker"
            gid = active_gebieden[idx % n_active]
            before = (
                f'{{"id":{kid},"aanhef":"Dhr.","voornaam":"{fn}","achternaam":"{ln}",'
                f'"telefoon":"072-5331713","email":"{fn.lower()}@voorbeeld.nl",'
                f'"bezorg_straat":"Kennemerstraatweg","bezorg_huisnummer":"14","bezorg_postcode":"1851 HT","bezorg_plaats":"Heiloo",'
                f'"factuur_straat":"Kennemerstraatweg","factuur_huisnummer":"14","factuur_postcode":"1851 HT","factuur_plaats":"Heiloo",'
                f'"betaaltype":"WB","betaalmethode_default_id":1,"vaste_klant":1,"menu_elke_week":1,"factuur_per_email":1,'
                f'"bezorggebied_id":{gid},"volgorde_route":5,"opmerkingen":"","start_datum":"2020-01-06","actief":1,"tat_id":null}}'
            )
            after = (
                f'{{"id":{kid},"aanhef":"Dhr.","voornaam":"{fn}","achternaam":"{ln}",'
                f'"telefoon":"072-5331714","email":"{fn.lower()}@voorbeeld.nl",'
                f'"bezorg_straat":"Kennemerstraatweg","bezorg_huisnummer":"14","bezorg_postcode":"1851 HT","bezorg_plaats":"Heiloo",'
                f'"factuur_straat":"Kennemerstraatweg","factuur_huisnummer":"14","factuur_postcode":"1851 HT","factuur_plaats":"Heiloo",'
                f'"betaaltype":"WB","betaalmethode_default_id":1,"vaste_klant":1,"menu_elke_week":1,"factuur_per_email":1,'
                f'"bezorggebied_id":{gid},"volgorde_route":6,"opmerkingen":"Bel bij aankomst","start_datum":"2020-01-06","actief":1,"tat_id":null}}'
            )
            append_audit((idx, ts, 1, job_id, req_id, "klanten", "update", before, after))

        if len(audit_batch) >= CHUNK:
            con.executemany(audit_sql, audit_batch)
            audit_batch.clear()

    if audit_batch:
        con.executemany(audit_sql, audit_batch)
        audit_batch.clear()

    con.execute("COMMIT")

    # Checkpoint WAL and gather table counts
    con.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    table_counts = {}
    for tbl in (
        "bedrijf", "bezorggebieden", "bezorgers", "bezorger_gebieden",
        "producttypen", "korting_staffels", "betaalmethoden", "recepten",
        "weekmenus", "weekmenu_weekgerechten", "weekmenu_daggerechten",
        "klanten", "oude_klanten", "bestellingen", "facturen", "periodes",
        "audit_change",
    ):
        table_counts[tbl] = con.execute(f"SELECT COUNT(*) FROM {tbl}").fetchone()[0]
    table_counts["klanten_actief"] = con.execute("SELECT COUNT(*) FROM klanten WHERE actief=1").fetchone()[0]
    table_counts["facturen_open"] = con.execute("SELECT COUNT(*) FROM facturen WHERE betaald=0").fetchone()[0]
    table_counts["golden_week_orders"] = con.execute(
        "SELECT COUNT(*) FROM bestellingen WHERE datum BETWEEN ? AND ?",
        (GOLDEN_WEEK_MONDAY.isoformat(), (GOLDEN_WEEK_MONDAY + dt.timedelta(days=4)).isoformat()),
    ).fetchone()[0]
    table_counts["golden_week_facturen"] = con.execute(
        "SELECT COUNT(*) FROM facturen WHERE end_date >= ? AND start_date <= ?",
        (GOLDEN_WEEK_MONDAY.isoformat(), (GOLDEN_WEEK_MONDAY + dt.timedelta(days=6)).isoformat()),
    ).fetchone()[0]
    table_counts["dec_2026_facturen_monthly"] = con.execute(
        "SELECT COUNT(*) FROM facturen WHERE start_date = '2026-12-01' AND end_date = '2026-12-31'"
    ).fetchone()[0]
    table_counts["billed_week_facturen"] = con.execute(
        "SELECT COUNT(*) FROM facturen WHERE start_date = ? AND end_date = ?",
        (BILLED_WEEK_MONDAY.isoformat(), (BILLED_WEEK_MONDAY + dt.timedelta(days=6)).isoformat()),
    ).fetchone()[0]

    # Verify billed_order_id really is billed
    assert billed_order_id > 0, "billed_order_id not set"
    billed_check = con.execute(
        """SELECT COUNT(*) FROM bestellingen b
           JOIN facturen f ON f.klant_id=b.klant_id AND b.datum BETWEEN f.start_date AND f.end_date
           WHERE b.id=?""",
        (billed_order_id,),
    ).fetchone()[0]
    assert billed_check > 0, f"billed_order_id={billed_order_id} is not covered by an invoice!"
    assert table_counts["golden_week_facturen"] == 0, "Golden week must have zero invoices!"
    assert table_counts["dec_2026_facturen_monthly"] == 0, "Dec 2026 must have zero monthly invoices!"
    gw_codes = {
        r[0] for r in con.execute(
            """SELECT DISTINCT p.code FROM bestellingen b
               JOIN producttypen p ON p.id=b.producttype_id
               WHERE b.datum BETWEEN ? AND ?""",
            (GOLDEN_WEEK_MONDAY.isoformat(), (GOLDEN_WEEK_MONDAY + dt.timedelta(days=4)).isoformat()),
        ).fetchall()
    }
    assert gw_codes == {"a", "b", "dag", "m", "d"}, f"Golden week missing product codes: {gw_codes}"

    # Sample at least 64 active WB klanten excluding golden_klant_id and billed_klant_id
    sample_wb = sorted(
        kid for kid in golden_week_wb_klanten_seen
        if kid != golden_klant_id and kid != billed_klant_id
    )[:64]
    assert len(sample_wb) >= 64, f"Expected >=64 WB sample ids, got {len(sample_wb)}"

    con.close()

    # Use main DB file bytes after TRUNCATE checkpoint
    db_bytes = db_path.stat().st_size
    gen_seconds = round(time.monotonic() - t0, 2)

    manifest = {
        "tier": tier_name,
        "seed": seed,
        "table_counts": table_counts,
        "db_bytes": db_bytes,
        "db_mb": round(db_bytes / (1024 * 1024), 2),
        "gen_seconds": gen_seconds,
        "billed_week_monday": BILLED_WEEK_MONDAY.isoformat(),
        "golden_week_monday": GOLDEN_WEEK_MONDAY.isoformat(),
        "golden_klant_id": golden_klant_id,
        "billed_klant_id": billed_klant_id,
        "billed_order_id": billed_order_id,
        "billed_order_date": billed_order_date,
        "active_klant_ids_sample": sample_wb,
    }
    manifest_path = Path(str(db_path) + ".manifest.json")
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n")
    print(f"[{tier_name}] Done in {gen_seconds:.2f}s | {manifest['db_mb']:.2f} MB | orders={table_counts['bestellingen']:,} | facturen={table_counts['facturen']:,} (open={table_counts['facturen_open']}) | audit={table_counts['audit_change']:,}")
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate synthetic Veldt SQLite DB")
    parser.add_argument("--tier", required=True, choices=["1y", "5y", "10y", "10gb"])
    parser.add_argument("--out", required=True, help="Output SQLite DB path")
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    generate_dataset(args.tier, Path(args.out).resolve(), args.seed)


if __name__ == "__main__":
    main()
