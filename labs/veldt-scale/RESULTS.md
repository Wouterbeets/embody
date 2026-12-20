# Veldt Multi-Year Scale & Hyper Optimization Swarm — Results

Date: 2026-12-19  
Hypothesis tested: **Track 1** of [research.md](../../research.md) — can embodied agents running on the **unmodified** 188-line substrate (`self.py` + `embody.py`), with source-code modification rights on an isolated copy of the real Go + SQLite meal-delivery back-office app (`/home/wouter/veldt/veldt-app`), keep website latency low from **1 year (57 MB)** to **5 years (501 MB)** to **10 years (2.1 GB)** to **25 years (11.17 GB)** while preserving 100% Track-1 business parity?

## Headline Result (`c=32, d=20s`, Zero-GIL Go Loadgen, Hyper SLOs)

**`hyper-champion` (`7699eb8f19`, evolved via Round 1 Codex → Round 2 Codex Alpha/Beta/Gamma Swarm → Cross-Model Gemini Synthesis) passed EVERY Hyper SLO across ALL FOUR tiers — `1y`, `5y`, `10y` (2.1 GB), AND `10gb` (11.17 GB) — serving `907,545` requests across the 4 runs with `0` errors, `0` conflicts, and `100%` Track-1 anti-cheat parity.**

| Tier | DB Size | Baseline (`375ea9c`) | `v1-evolved` (`d174d7d`) | **`hyper-champion` (`7699eb8f19`)** | **Speedup vs Baseline** |
|---|---:|---:|---:|---:|---:|
| **`1y`** | 57.42 MB | 82.68 req/s / 1,241.4 ms | 1,735.0 req/s / 96.0 ms | **13,369.47 req/s / 13.08 ms** (`slo=True`) | **161.7× RPS / 94.9× p95** |
| **`5y`** | 501.29 MB | 21.22 req/s / 4,800.7 ms | 914.9 req/s / 190.1 ms | **11,975.64 req/s / 16.51 ms** (`slo=True`) | **564.4× RPS / 290.7× p95** |
| **`10y`** | 2,104.08 MB | 8.20 req/s / 11,688.5 ms | 535.2 req/s / 332.6 ms | **10,781.91 req/s / 21.13 ms** (`slo=True`) | **1,314.9× RPS / 553.2× p95** |
| **`10gb`** | 11,169.45 MB | 8.17 req/s / 11,450.2 ms | 333.6 req/s / 534.4 ms | **9,239.11 req/s / 25.37 ms** (`slo=True`) | **1,130.9× RPS / 451.3× p95** |

*Hyper SLOs: single reads p95 ≤ 15 ms, `dashboard_fanout` p95 ≤ 35 ms, `week_write` p95 ≤ 40 ms, `billing` ≤ 40/80/120/350 ms (`1y/5y/10y/10gb`), `export` ≤ 25/25/25/60 ms, `0` errors, `100%` parity.*

---

## 1. Setup, Integrity & Anti-Cheat Guarantees

- **Frozen kernels untouched**: `/home/wouter/embody/embody.py`, `/home/wouter/self/self.py`, and `/home/wouter/veldt` are unmodified (`git diff -- embody.py` empty; `/home/wouter/veldt` clean on `main`).
- **Core `embody` tests**: `python3 -B -m unittest test_embody test_bench -v` → **5/5 OK** (`32.27s`).
- **Embodied harness tests**: `python3 -B -m unittest labs/veldt-scale/test_agent_loop.py -v` → **5/5 OK** (`8.84s`).
- **Target app Go tests**: `go test -skip TestEveryPDFEntryUsesSavedTemplateAndRestoresHistory ./...` → **all packages OK** on `baseline`, `v1-evolved`, and `hyper-champion`. (Skipped test is pre-existing and clock-sensitive: hardcodes `"2026-09-21"`.)
- **All 5 embodied runs pass Cold Restart Proof (`ok: true`)**:
  - `runs/live-codex-1/cold_restart_proof.json` (`12` events, `3` wakes)
  - `runs/hyper-swarm/alpha-run/cold_restart_proof.json` (`7` events, `4` wakes)
  - `runs/hyper-swarm/beta-run/cold_restart_proof.json` (`7` events, `4` wakes)
  - `runs/hyper-swarm/gamma-run/cold_restart_proof.json` (`7` events, `4` wakes)
  - `runs/hyper-swarm/champion-run/cold_restart_proof.json` (`8` events, `3` wakes)
- **Anti-cheat parity checks** (enforced on every eval in Round 2):
  - Canonical exact match on `KookLijst(dag/week)`, `RouteLijst`, `GetWeekstatistiek` (including 12-week `omzetReeks`), `ListFacturen(alleenOpen=true)`, `ListKlanten("Bakker")`, `ListOudeKlanten("Jansen")`, `ListBestellingen` history.
  - Immediate read-after-write consistency: after `+1` `aantal` via `SaveWeekbestellingen`, `KookLijst`, `RouteLijst`, and `GetWeekstatistiek` MUST immediately reflect `+1`; after `GenereerFacturenVoorDatum`, `ListFacturen(alleenOpen=true)` MUST immediately equal `pre_open_count + aangemaakt`.
  - Stale `SaveWeekbestellingen` `revision` rejected; stale `If-Match` returns HTTP `409`.
  - Billed-order immutability (`DeleteBestelling` and `SaveBestelling` onto billed week rejected).
  - Cent-exact billing totals + duplicate-invoice guard (`aangemaakt == 0` on second run) + valid XLSX export (`PK` bytes).
- **Important dataset caveat**: `1y.db`, `5y.db`, and `10y.db` were bootstrapped from `baseline` (`375ea9c`, **15** raw indexes). `10gb.db` was bootstrapped after Round 1 from `v1-evolved` (`d174d7d`, **19** raw indexes — already carrying `idx_bestellingen_klant_datum`, `idx_bestellingen_omzet`, `idx_facturen_open`, `idx_facturen_periode`). That explains why `10gb` baseline billing was `302.4 ms` instead of multi-second and why `10gb` `hyper` warm startup was `758 ms`; baseline still collapsed to `8.17 req/s` / `11,450 ms` comp p95 / `5,242 ms` export. Section 6 reports the **true** cold index rebuild dropping the 3 added indexes explicitly.

---

## 2. Synthetic Datasets (`gen_data.py`, `--seed 42`)

| Tier | DB Size | Gen Time | `bestellingen` | `facturen` (open) | `klanten` (active) | `oude_klanten` | `audit_change` | Raw Indexes | `quick_check` |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| **`1y`** | 57.42 MB | 1.00 s | 67,897 | 9,278 (120) | 230 (200) | 2,152 | 100,000 | 15 | `ok` |
| **`5y`** | 501.29 MB | 8.68 s | 1,025,343 | 134,675 (220) | 660 (600) | 5,952 | 800,000 | 15 | `ok` |
| **`10y`** | 2,104.08 MB | 48.72 s | 3,917,846 | 529,091 (320) | 1,300 (1,200) | 15,952 | 3,350,000 | 15 | `ok` |
| **`10gb`** | 11,169.45 MB | 337.99 s | 16,248,253 | 2,314,135 (500) | 2,250 (2,000) | 40,952 | 16,000,000 | 19\* | `ok` |

---

## 3. Round 1 — Single Embodied Agent (`live-codex-1`, `c=12, d=8s`, Python Loadgen)

Ran in **12m 17s** with unmodified `embody.py` + `--mind codex` (`gpt-6.3-astra`). `sqlite_analyze` missed on all 3 tiers (`score=0.200`), waking Codex once per tier (**0 rollbacks**):

1. **`1y` (`c02e4c95dd`)**: `527.2 → 106.4 ms` composite p95 (`84.4 → 579.0 req/s`) — WAL connection pool (`12`), `audit.Log.mu` `sync.Mutex → sync.RWMutex` for unkeyed non-binary reads, and 4 indexes.
2. **`5y` (`d3d0d3840e`)**: `320.8 → 190.0 ms` composite p95 (`213.0 → 450.4 req/s`) — bounded per-store in-memory caches invalidated by committed `audit_change` IDs.
3. **`10y` (`d174d7d335`)**: `413.3 → 160.0 ms` composite p95 (`248.3 → 417.2 req/s`, `export 1,224.8 → 49.5 ms`) — SQLite-side invoice export filtering/ordering + streaming XLSX + shared daily projections.

---

## 4. Round 2 — Python-GIL Discovery & 3-Way Codex Lineage Tournament (`10y.db`, `c=24`)

### The Measurement Bottleneck Catch
During Phase 1, all 3 competing Codex lineages (Alpha, Beta, Gamma) plateaued at **`440–456 req/s`** and `dashboard_fanout` jumped from `174 → 297 ms`, even as `week_write` fell 4× (`249 → 66 ms`). Alpha's own Go test (`local_load_test.go`) ran at **2,165.9 req/s** — exposing **Python's GIL** inside `stress_harness.py` (24 threads × 5 fanout threads parsing JSON payloads in one Python process).

Adding the zero-GIL Go load generator (`cmd/veldt-loadgen/main.go`, `--loadgen go`) exposed the true **8× throughput gap** between lineages:

| Lineage | Throughput (`10y`, `c=24, d=10s`) | Composite p95 | `open_invoices` p95 | `route_day` p95 | `dashboard_fanout` p95 | `week_write` p95 | `billing` | `export` | `startup` |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **`v1-evolved` (`d174d7d`)** | 544.48 req/s | 239.35 ms | 27.13 ms | 43.90 ms | 47.89 ms | 310.45 ms | 211.48 ms | 46.91 ms | 7,735 ms |
| **`gamma` (`0484565`)** | 1,160.52 req/s | 108.91 ms | 10.42 ms | 10.58 ms | 17.57 ms | 149.49 ms | **88.12 ms** | 37.00 ms | 6,625 ms |
| **`alpha` (`d5a3f3a`)** | 2,265.23 req/s | 60.73 ms | 5.92 ms | 6.05 ms | 8.70 ms | 76.04 ms | 126.69 ms | 35.49 ms | 7,133 ms |
| **`beta` (`9dda235`)** 🏆 | **4,292.64 req/s** | **33.12 ms** | **3.10 ms** | **3.10 ms** | **4.08 ms** | **40.74 ms** | 99.49 ms | **15.15 ms** | **4,572 ms** |

*(All 3 Codex lineages hit Codex's usage limit on wake 3/4, cleanly triggering the `Re-plan` handoff to Cross-Model Synthesis with Gemini.)*

### How Beta Won (`fd2d708`, `9dda235`)
Still strictly source-of-truth SQLite + zero persistent derived tables (even *dropping* `idx_bestellingen_omzet`):
- Fine-grained `audit_change` PK-range cursor tracking per-table & per-day/customer watermarks (`internal/storage/projections.go`).
- Bounded pre-encoded JSON response LRU (`internal/webapi/snapshot.go`, 512 entries / 64 MiB) with concurrent miss coalescing and zero-copy writes.
- Early `RLock()` release before JSON marshaling and socket writes; synchronous `AfterWrite()` projection refresh inside the exclusive write lock (`internal/audit/audit.go`).
- In-memory ASCII-folded search slices for `klanten` and `oude_klanten` (`internal/storage/search.go`, capped at 50k rows).
- Streaming invoice export (`invoice_rows.go`) and bulk billing (`billing.go`).

---

## 5. Cross-Model Champion Synthesis (`Codex → Gemini`, `10y` → `10gb`, `c=24`)

Starting from **`beta` (`9dda235`)**, fresh **Gemini** waking minds inherited **12 `veldt.revision` testimony accounts** from Codex's Alpha/Beta/Gamma `self` homes (`account.received`) plus `peer-synthesis.md`, and passed ALL Hyper SLOs on both tiers (**3/3 promoted, 0 rollbacks, `cold_restart_proof: ok`**):

| Tier | Wake | Commit | Throughput | Composite p95 | `week_write` p95 | `billing` | `export` | `startup` | Hyper SLOs |
|---|---|---|---:|---:|---:|---:|---:|---:|---|
| **`10y`** | baseline (`beta`) | `9dda235` | 4,272.63 req/s | 32.57 ms | 40.51 ms | 94 ms | — | — | False (`write`) |
| **`10y`** | **wake-1** | **`dba6f859c5`** | **4,668.22 req/s** | **32.16 ms** | **37.47 ms** | 115.47 ms | 15.08 ms | 2,615 ms | **True** |
| **`10gb`** | baseline | `dba6f859c5` | 3,256.47 req/s | 46.37 ms | 53.49 ms | — | — | — | False (`write`) |
| **`10gb`** | wake-1 | `206326ad14` | 4,277.26 req/s | 35.49 ms | 40.65 ms | 106.08 ms | 24.85 ms | 655 ms | False (`write`) |
| **`10gb`** | **wake-2** | **`7699eb8f19`** | **9,341.75 req/s** | **21.34 ms** | **18.21 ms** | **98.24 ms** | **40.16 ms** | **810 ms** | **True** |

Key synthesis breakthroughs:
- **`dba6f859c5` (`10y/wake-1`)**: Synthesized Alpha's minimal lock scope + pre-lock body buffering + single-TX inline `audit_context`, Beta's revision-keyed projections + invoice-versioned `BilledWeekdays` cache + per-day customer indexes, and Gamma's single-TX bulk `BillingBatch` with multi-row `INSERT ... RETURNING` + WAL `synchronous=NORMAL` + bounded backward-index startup warmup (180 days / 26 weeks).
- **`206326ad14` (`10gb/wake-1`)**: Merged `auth.Lookup` into a single prepared `auth.Verify` query, prepared hot audit/DML statements, synced `auditVersions` once per exclusive write with direct single-row in-place calendar update fast path.
- **`7699eb8f19` (`10gb/wake-2`, CPU/mutex `pprof`-guided!)**:
  1. Combined `auth.Verify` + `audit_change MAX(id)` into **1 single SQLite snapshot query** per `/api/v1/operations/*` request (preserving instant revocation & exact `ETag`).
  2. Disabled SQLite mmap thrashing (`mmap_size(0)` — killed `_unixRemapfile`/`Xmunmap` consuming **11.8%** of CPU in `modernc.org/sqlite`!) with `cache_size(-32768)`, `wal_autocheckpoint(20000)`, `MaxOpenConns(12)`.
  3. Pinned a dedicated writer connection with prepared `BEGIN IMMEDIATE`/`COMMIT`/`ROLLBACK`/DML statements + `MAX(id)` refresh short-circuit.
  4. Split `routeDays` from aggregate `days` so `box_terug`/note-only single-row edits keep `KookLijst`/`GetWeekstatistiek`/`Weekomzet` hot while immediately updating `RouteLijst`/`GetWeekbestellingen`/`ETag`.
  5. Zero-alloc inline helpers in `audit.Wrap` (removed `sync.OnceFunc`, `bufio` double-buffering, `fmt.Sprintf` ETag formatting).

---

## 6. Final 3-Way Showdown (`c=32, d=20s`, Zero-GIL Go Loadgen, Hyper SLOs)

All 12 runs achieved **`parity_ok: true`**, **`error_count: 0`**, **`conflict_count: 0`**. Raw JSONs: `labs/veldt-scale/runs/showdown/{1y,5y,10y,10gb}-{baseline,v1,hyper}.json`.

### `10gb` (11.17 GB, 25 Years, 16.25M Orders, 2.31M Invoices, 16M Audit Rows — `c=32, d=20s`)

| Endpoint | Baseline p95 | `v1` p95 | **`hyper` p50** | **`hyper` p95** | **`hyper` p99** | **Speedup vs Baseline** |
|---|---:|---:|---:|---:|---:|---:|
| `archive_search` | 4,039.39 ms | 46.38 ms | 1.04 ms | **1.82 ms** | 2.26 ms | **2,221.9×** |
| `customer_search` | 4,343.41 ms | 52.70 ms | 1.09 ms | **1.89 ms** | 2.33 ms | **2,299.3×** |
| `dashboard_fanout` | 4,532.87 ms | 82.37 ms | 1.49 ms | **2.34 ms** | 2.87 ms | **1,933.8×** |
| `kitchen_week` | 4,598.98 ms | 60.10 ms | 1.04 ms | **1.83 ms** | 2.24 ms | **2,515.9×** |
| `open_invoices` | 4,459.52 ms | 46.20 ms | 1.06 ms | **1.84 ms** | 2.27 ms | **2,425.0×** |
| `order_history` | 4,448.41 ms | 42.06 ms | 1.26 ms | **2.14 ms** | 2.60 ms | **2,076.8×** |
| `route_day` | 4,335.40 ms | 75.50 ms | 1.18 ms | **2.01 ms** | 2.46 ms | **2,159.1×** |
| `week_write` | 7,970.40 ms | 793.21 ms | 23.63 ms | **27.76 ms** | 29.63 ms | **287.1×** |
| `weekstat` | 4,659.18 ms | 76.58 ms | 1.03 ms | **1.82 ms** | 2.26 ms | **2,562.8×** |
| `billing_batch` (2,000 inv) | 302.40 ms\* | 277.65 ms | — | **108.23 ms** | — | **2.8×** |
| `export_invoices` | 5,242.13 ms | 62.01 ms | — | **27.66 ms** | — | **189.5×** |
| **Throughput** | **8.17 req/s** | 333.59 req/s | — | **9,239.11 req/s** | — | **1,130.9×** |

### `10y` (2.1 GB, 10 Years, 3.92M Orders, 529k Invoices, 3.35M Audit Rows — `c=32, d=20s`)

| Metric | Baseline | `v1` | **`hyper`** | **Speedup vs Baseline** |
|---|---:|---:|---:|---:|
| Throughput | 8.20 req/s | 535.23 req/s | **10,781.91 req/s** | **1,314.9×** |
| Composite p95 | 11,688.48 ms | 332.57 ms | **21.13 ms** | **553.2×** |
| `open_invoices` p95 | 5,085.35 ms | 28.87 ms | **1.56 ms** | **3,249.4×** |
| `weekstat` p95 | 4,702.08 ms | 44.21 ms | **1.54 ms** | **3,053.3×** |
| `dashboard_fanout` p95 | 4,405.85 ms | 50.00 ms | **1.94 ms** | **2,275.7×** |
| `week_write` p95 | 8,349.58 ms | 494.00 ms | **23.98 ms** | **348.2×** |
| `billing_batch` (1,200 inv) | 2,026.93 ms | 192.54 ms | **88.34 ms** | **22.9×** |
| `export_invoices` | 1,240.73 ms | 47.12 ms | **18.85 ms** | **65.8×** |

---

## 7. True 10 GB Cold Index/Cache Rebuild Proof (`runs/showdown/cold_rebuild_10gb_receipt.json`)

Measured on a reflinked scratch copy of `10gb.db` (11.17 GB) by explicitly dropping all 3 non-baseline indexes (`idx_bestellingen_klant_datum`, `idx_facturen_open`, `idx_facturen_periode`) and restarting `veldt-server-hyper`:
- **Index disk footprint (`dbstat`)**: **424.38 MB (3.80% of 11.17 GB)**
- **Drop all 3 → restart → automatic rebuild**: **15.05 s** (`dropped_check_remaining: []`, all 3 rebuilt automatically)
- **Warm restart** (indexes present; in-memory projections start empty): **805.9 ms**
- **Post-rebuild Track-1 parity**: **`parity_ok_after_rebuild: true`**, `parity_failures: []` (`billing`: 199.0 ms, `export`: 27.1 ms)

---

## 8. Key Takeaways & Honest Limits

1. **The frozen 188-line substrate (`self.py` + `embody.py`) needed ZERO edits** across both rounds, 5 embodied agents, 2 distinct model families (`Codex → Gemini`), and a **1,131×–1,315×** throughput jump up to **11.17 GB**.
2. **Measurement tools lie if they share a bottleneck**: Python's GIL capped Round 2 Phase 1 at `~445 req/s`, completely hiding the 8× difference between Beta (`4,293 req/s`), Alpha (`2,265 req/s`), and Gamma (`1,161 req/s`) until replaced with `veldt-loadgen`.
3. **Cross-model inheritance worked**: Fresh Gemini wakes inherited Codex's `self` revision testimony (`account.received`) and git diffs, synthesized Alpha/Beta/Gamma without regressing parity, and then ran `pprof` to push `10gb.db` from `3,256 → 9,342 req/s`.
4. **Still untested from `research.md`**:
   - **Pure `events.jsonl`-only rewrite of Veldt** (this study evolved the real Go + SQLite incumbent using `audit_change` as an incremental change stream; it did not replace SQLite tables with `events.jsonl`).
   - **100 GB tier** and **`audit_change` retention / archival**.
   - **`ReadQuery` / `PreviewOperation` full-DB snapshot copying** (not in the website stress mix).
   - **Concurrent multi-process deployment** (this is a single Go process over SQLite WAL).
   - **Multi-day crash/power-loss testing** under `synchronous=NORMAL` (WAL durability trade-off: last ~1s committed TXs may roll back on OS crash, though DB stays consistent).
