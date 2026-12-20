# Track C Results — Pure Append-Only Event-Log Veldt (100% Gemini)

> **Constraint:** Zero SQLite, zero DB engines, zero external Go dependencies — **100% Go stdlib over plain append-only `*.jsonl` event logs**, validated directly against the Go+SQLite incumbent oracles (`labs/veldt-scale/`), with full delete-all-non-`.jsonl` cold-rebuild proofs on every promoted run.

## 1. Executive Summary

- **Champion commit:** [`5aa3656`](file:///home/wouter/embody/labs/veldt-events/target-app) (tagged `events-champion` in `labs/veldt-events/target-app`, synced from `runs/gemini-swarm/champion-app`).
- **Tests:** `go test ./...` passes **10/10** (`veldt-events` 4/4 in `0.137s`, `veldt-events/internal/store` 6/6 in `0.015s`).
- **Binary:** [`build/veldt-events-server`](file:///home/wouter/embody/labs/veldt-events/target-app/build/veldt-events-server) (`11M`).
- **Headline (`10gb` = 25 years, 18.61M events, 5.78 GiB raw JSONL, `c=24`, 100% Hyper SLOs):**
  - **`31,338.5 req/s`** (`313,399` requests, `0` errors, `0` conflicts) — **3.39× faster** than evolved SQLite (`9,239.1 req/s` at `c=32`).
  - **`16.82 ms`** composite p95 (`1.32–1.71 ms` single reads, `2.47 ms` 5-way `dashboard_fanout`).
  - **`2.78 ms`** `week_write` p95 with real `O_APPEND` + Linux `syscall.Fdatasync` group commit.
  - **`997.8 ms`** cold startup from raw `*.jsonl` (**~5.8 GiB/s** replay) and **`1,142.6 ms`** full wipe-and-rebuild from scratch (vs `15,051.1 ms` for SQLite to rebuild 3 indexes).
  - **`1,512.5 MB`** peak RSS (~81 bytes/event including indexes + 32 MiB pre-encoded JSON response LRU).
  - **`6.07 GB` (`5,784.72 MiB`)** total JSONL on disk vs **`11.71 GB`** SQLite+audit DB (**-48.2% disk** because the event log *is* the audit log).

---

## 2. Dataset Footprint (SQLite+Audit vs. Pure JSONL Event Logs)

| Tier | SQLite DB Size (MB, 10^6 B) | Event-Log JSONL Size (MB / MiB) | Disk Reduction | Total JSONL Events | Orders Events | Invoices Events | Export Time |
|---|---:|---:|---:|---:|---:|---:|---:|
| `1y` | 60.21 MB | 26.39 MB (`25.17 MiB`) | **-56.2%** | 79,680 | 67,897 | 9,278 | 0.204 s |
| `5y` | 525.64 MB | 377.93 MB (`360.42 MiB`) | **-28.1%** | 1,166,961 | 1,025,343 | 134,675 | 2.521 s |
| `10y` | 2,206.29 MB | 1,450.99 MB (`1,383.77 MiB`) | **-34.2%** | 4,464,780 | 3,917,846 | 529,091 | 9.027 s |
| `10gb` | 11,712.02 MB | 6,065.72 MB (`5,784.72 MiB`) | **-48.2%** | 18,606,961 | 16,248,253 | 2,314,135 | 36.846 s |

*(Event totals sum `root + auth + archive + orders + facturen` from each tier's `manifest.json`.)*

---

## 3. Side-by-Side Performance Results

*Note on concurrency:* `veldt-scale` SQLite showdown receipts (`runs/showdown/{tier}-{baseline,hyper}.json`) were measured at `c=32, d=20s`; `veldt-events` Gemini swarm & synthesis receipts were measured at `c=24` (`d=10s` for evolved runs, `total_req` noted). All evolved runs used the compiled zero-GIL Go load generator (`veldt-loadgen`), Hyper SLOs, and strict Track-1 parity + immediate read-after-write anti-cheat checks.

### A. `10y` (4.46M events — 1.38 GiB JSONL vs. 2.21 GB SQLite)

| System / Lineage | Req/s | Total Req | Comp p95 | Single Reads p95 | Fanout p95 | `week_write` p95 | Billing | Export | Cold Boot | Cold Rebuild | Peak RSS | Gates |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| SQLite baseline (`c=32`) | 8.2 | 197 | 11,688.5 ms | 3,716–5,085 ms | 4,405.8 ms | 8,349.6 ms | 2,026.9 ms | 1,240.7 ms | — | — | — | `slo=False, par=True` |
| SQLite Hyper-Champion (`c=32`) | 10,781.9 | 215,685 | 21.13 ms | 1.54–1.87 ms | 1.94 ms | 23.98 ms | 88.34 ms | 18.85 ms | — | — | — | `slo=True, par=True` |
| Event-Log baseline (`v0`) | 2.48 | 45 | 0.0* | 1,780–9,363 ms | 7,921.7 ms | 12,294.5 ms | timed out | timed out | 11,425.0 ms | — | 2,222.3 MB | `slo=False, par=False` |
| **Alpha** (`08f1595`, 2 wakes) | 8,999.6 | 90,019 | **23.34 ms** | 2.62–3.69 ms | 4.48 ms | 25.00 ms | **5.57 ms** | **15.17 ms** | **311.5 ms** | **387.1 ms** | **396.1 MB** | All `True` |
| **Beta** (`8da2a46`, 1 wake) | **15,333.6** | 153,378 | 36.99 ms | 2.86–3.27 ms | 4.84 ms | **5.72 ms** | 19.88 ms | 18.48 ms | 2,560.5 ms | 2,449.7 ms | 792.7 MB | All `True` |
| **Gamma** (`612e2e6`, 2 wakes) | 5,338.9 | 53,447 | 37.22 ms | 4.59–6.92 ms | 9.36 ms | 30.15 ms | 9.54 ms | 16.38 ms | 843.0 ms | 1,051.6 ms | 1,186.9 MB | All `True` |

*\*Naive `v0` baseline timed out during bulk billing/export at `10y` scale; `1y` baseline passed (`73.3 req/s`, `227.6 ms` boot, `62.8 MB` RSS, `parity_ok=True`) and `5y` baseline passed (`9.84 req/s`, `2,896.2 ms` boot, `613.5 MB` RSS, `17,128.4 ms` billing, `parity_ok=True`).*

### B. `10gb` (18.61M events — 5.78 GiB JSONL vs. 11.71 GB SQLite)

| System / Lineage | Req/s | Total Req | Comp p95 | Single Reads p95 | Fanout p95 | `week_write` p95 | Billing | Export | Cold Boot | Cold Rebuild | Peak RSS | Gates |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| SQLite baseline (`c=32`) | 8.17 | 202 | 11,450.2 ms | 4,039–4,659 ms | 4,532.9 ms | 7,970.4 ms | 302.4 ms | 5,242.1 ms | — | — | — | `slo=False, par=True` |
| SQLite Hyper-Champion (`c=32`) | 9,239.1 | 184,837 | 25.37 ms | 1.82–2.14 ms | 2.34 ms | 27.76 ms | 108.23 ms | 27.66 ms | 805.9 ms* | 15,051.1 ms* | — | `slo=True, par=True` |
| Alpha (`08f1595`, 0 wakes on 10gb) | 6,796.2 | 67,972 | 34.93 ms | 2.08–3.62 ms | 3.99 ms | 33.46 ms | **7.19 ms** | 22.83 ms | **993.2 ms** | **1,068.0 ms** | **1,485.9 MB** | All `True` |
| **Synth Monster (`5aa3656`, `c=24`)** | **31,338.5** | 313,399 | **16.82 ms** | **1.32–1.71 ms** | 2.47 ms | **2.78 ms** | 12.46 ms | **18.83 ms** | 997.8 ms | 1,142.6 ms | 1,512.5 MB | **All `True`** |

*\*SQLite `warm_restart_ms` (`805.9 ms`) and `true_cold_rebuild_ms` (`15,051.1 ms`, dropping and rebuilding 3 indexes = `424.38 MB` / `3.8%` of DB) are from [`cold_rebuild_10gb_receipt.json`](file:///home/wouter/embody/labs/veldt-scale/runs/showdown/cold_rebuild_10gb_receipt.json).*

### C. Per-Endpoint Breakdown — Synth Monster `5aa3656` on `10gb` (`c=24`)

From [`synth-10gb-c24.json`](file:///home/wouter/embody/labs/veldt-events/runs/showdown/synth-10gb-c24.json) (`313,399` requests, `0` errors, `0` conflicts):

- `weekstat`: `46,636` reqs — p50 `0.35 ms`, p95 **`1.32 ms`**, p99 `1.91 ms`
- `kitchen_week`: `15,601` reqs — p50 `0.37 ms`, p95 **`1.35 ms`**, p99 `1.94 ms`
- `archive_search`: `31,373` reqs — p50 `0.38 ms`, p95 **`1.36 ms`**, p99 `1.94 ms`
- `order_history`: `31,748` reqs — p50 `0.41 ms`, p95 **`1.38 ms`**, p99 `1.96 ms`
- `open_invoices`: `46,868` reqs — p50 `0.41 ms`, p95 **`1.39 ms`**, p99 `1.97 ms`
- `customer_search`: `46,632` reqs — p50 `0.49 ms`, p95 **`1.52 ms`**, p99 `2.13 ms`
- `route_day`: `15,744` reqs — p50 `0.70 ms`, p95 **`1.71 ms`**, p99 `2.34 ms`
- `dashboard_fanout`: `47,256` reqs — p50 `1.24 ms`, p95 **`2.47 ms`**, p99 `3.25 ms`
- `week_write`: `31,541` reqs — p50 `1.34 ms`, p95 **`2.78 ms`**, p99 `3.53 ms`

---

## 4. Architecture Highlights (Fused in `5aa3656`)

1. **Zero-pointer compact fact arrays** ([`internal/store/compact.go`](file:///home/wouter/embody/labs/veldt-events/target-app/internal/store/compact.go)): Packs 16.25M orders and 2.31M invoices into dense flat Go structs (integer day offsets, integer cents, interned strings) — cutting `10gb` RSS to `1,512.5 MB` and eliminating GC scan pauses.
2. **Parallel 24-thread newline-aligned JSONL replay** ([`internal/eventlog/log.go`](file:///home/wouter/embody/labs/veldt-events/target-app/internal/eventlog/log.go)): Zero-alloc scanning over raw `*.jsonl` segments at **~5.8 GiB/s** (`997.8 ms` cold boot on 5.78 GiB).
3. **32 MiB pre-encoded JSON response LRU + singleflight coalescing** ([`internal/server/cache.go`](file:///home/wouter/embody/labs/veldt-events/target-app/internal/server/cache.go)): Keyed by collision-free fine-grained revision watermarks (`dimRev`, `klantRev`, `archiveRev`, `facturenRev`, `ordersRev`, `menuRev`, `weekMenuRev`, `routeDayRev`, `kookDayRev`, `statDayRev`, `weekRev`, `klantOrdersRev`), with early `RLock`/`Unlock` release.
4. **Leader-follower group commit over `syscall.Fdatasync`** ([`internal/eventlog/log.go`](file:///home/wouter/embody/labs/veldt-events/target-app/internal/eventlog/log.go), [`internal/eventlog/sync_linux.go`](file:///home/wouter/embody/labs/veldt-events/target-app/internal/eventlog/sync_linux.go)): Coalesces concurrent durable `O_APPEND` writes into a single write + `fdatasync`, delivering `2.78 ms` `week_write` p95 at **3,154 durable writes/s**.

---

## 5. Durability & Receipts

- **Cold restart proofs (`ok: true` on every lineage):**
  - `alpha-run`: [`cold_restart_proof.json`](file:///home/wouter/embody/labs/veldt-events/runs/gemini-swarm/alpha-run/cold_restart_proof.json) (`5` embody events, `2` wakes, `ok: true`)
  - `beta-run`: [`cold_restart_proof.json`](file:///home/wouter/embody/labs/veldt-events/runs/gemini-swarm/beta-run/cold_restart_proof.json) (`3` embody events, `1` wake, `ok: true`)
  - `gamma-run`: [`cold_restart_proof.json`](file:///home/wouter/embody/labs/veldt-events/runs/gemini-swarm/gamma-run/cold_restart_proof.json) (`5` embody events, `2` wakes, `ok: true`)
  - `champion-run`: [`cold_restart_proof.json`](file:///home/wouter/embody/labs/veldt-events/runs/gemini-swarm/champion-run/cold_restart_proof.json) (`2` embody events, `0` wakes on `10gb`, `ok: true`)
- **Synthesis receipt:** [`synth-10gb-c24.json`](file:///home/wouter/embody/labs/veldt-events/runs/showdown/synth-10gb-c24.json) (`eventlog_only_ok: true`, `parity_ok: true`, `cold_rebuild_ok: true`, `jsonl_grew_ok: true`, `slo_met: true`, `stale_if_match_409: true`, `billed_delete_rejected: true`, `billed_insert_rejected: true`).
- **Baseline receipts:** [`1y.json`](file:///home/wouter/embody/labs/veldt-events/runs/baseline/1y.json), [`5y.json`](file:///home/wouter/embody/labs/veldt-events/runs/baseline/5y.json), [`10y.json`](file:///home/wouter/embody/labs/veldt-events/runs/baseline/10y.json).
- **Swarm receipts:** [`alpha-10y`](file:///home/wouter/embody/labs/veldt-events/runs/gemini-swarm/alpha-run/tier-10y/wake-2-08f1595a98.json), [`beta-10y`](file:///home/wouter/embody/labs/veldt-events/runs/gemini-swarm/beta-run/tier-10y/wake-1-8da2a46b6e.json), [`gamma-10y`](file:///home/wouter/embody/labs/veldt-events/runs/gemini-swarm/gamma-run/tier-10y/wake-2-612e2e6c93.json), [`alpha-10gb`](file:///home/wouter/embody/labs/veldt-events/runs/gemini-swarm/champion-run/tier-10gb/baseline.json).
