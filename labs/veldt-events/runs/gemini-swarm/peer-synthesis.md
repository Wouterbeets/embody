# Peer Lineage Evidence — 3-Way 100% Gemini Pure Event-Log Swarm (`10y`, 1.38 GB JSONL, `c=24`, Hyper SLOs)

| Lineage | Wakes | Throughput | Composite p95 | Cold Startup | Cold Rebuild | Peak RSS | `week_write` p95 | `billing` (1,200 inv) | `export` | `slo_met` |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| **`alpha`** (`08f1595a98`) | 2 | **8999.6 req/s** | **23.34 ms** | **311.5 ms** | 387.1 ms | **396.1 MB** | **25.00 ms** | **5.57 ms** | **15.17 ms** | **True** |
| **`beta`** (`8da2a46b6e`) | 1 | **15333.5 req/s** | **36.99 ms** | **2560.5 ms** | 2449.7 ms | **792.7 MB** | **5.72 ms** | **19.88 ms** | **18.48 ms** | **True** |
| **`gamma`** (`612e2e6c93`) | 2 | **5338.9 req/s** | **37.22 ms** | **843.0 ms** | 1051.6 ms | **1186.9 MB** | **30.15 ms** | **9.54 ms** | **16.38 ms** | **True** |

### Per-Endpoint p95 (ms) at `10y` (`c=24`)

| Endpoint | `alpha` (`08f1595a98`) | `beta` (`8da2a46b6e`) | `gamma` (`612e2e6c93`) |
|---|---:|---:|---:|
| `archive_search` | 3.32 | 2.99 | 5.17 |
| `customer_search` | 2.75 | 3.10 | 6.14 |
| `dashboard_fanout` | 4.48 | 4.84 | 9.36 |
| `kitchen_week` | 2.90 | 2.88 | 4.76 |
| `open_invoices` | 2.62 | 2.99 | 4.59 |
| `order_history` | 2.75 | 3.06 | 4.66 |
| `route_day` | 3.69 | 3.27 | 6.92 |
| `week_write` | 25.00 | 5.72 | 30.15 |
| `weekstat` | 2.88 | 2.86 | 5.01 |

## Lineage `alpha` (read-only repo: `/home/wouter/embody/labs/veldt-events/runs/gemini-swarm/alpha-app`)
Commits:
```
08f1595 embody(10y/events-wake-2): Eliminated the RWMutex writer convoy behind week_write's 453 ms p95 and read_p95_slo misses by replacing BestellingMetContext allocations/sorts in GetWeekstatis
a84160a embody(10y/events-wake-1): Implemented Track-2 pure event-log-only compact zero-pointer fact arrays (24B OrderRec, 36B FactuurRec), parallel 24-core newline-aligned JSONL replay with zero
```
Diff stat vs baseline:
```
internal/eventlog/log.go         |  555 +++++++++--
 internal/server/server.go        |  321 +++++--
 internal/service/service.go      |  192 ++--
 internal/store/compact.go        | 1869 ++++++++++++++++++++++++++++++++++++++
 internal/store/compact_test.go   |  235 +++++
 internal/store/fastreads.go      | 1253 +++++++++++++++++++++++++
 internal/store/fastreads_test.go |  115 +++
 internal/store/store.go          | 1768 +++++++++++++++++++++++++++++-------
 internal/xlsx/xlsx.go            |  107 ++-
 main.go                          |    1 +
 10 files changed, 5836 insertions(+), 580 deletions(-)
```
Recorded `veldt.revision` testimony:
- wake-1 `a84160a934` **promoted**: Implemented Track-2 pure event-log-only compact zero-pointer fact arrays (24B OrderRec, 36B FactuurRec), parallel 24-core newline-aligned JSONL replay with zero-alloc byte scanners (supporting both compact Go and spaced Python JSON plus null optional fields with encoding/json fallback), parallel CSR indexes (day, customer, invoice end-day), O(1) exact-cent WeekOmzetReeks, single-fsync batched billing, concurrent RLock reads, and lock-released per-customer group-commit week writes. Hardened live-day range scans, verified zero forbidden tokens and race-free tests, built build/veldt-events-server, and benchmarked 450k events (134 MB) replaying in 36-38 ms at ~50 MB peak RSS.
- wake-2 `08f1595a98` **promoted**: Eliminated the RWMutex writer convoy behind week_write's 453 ms p95 and read_p95_slo misses by replacing BestellingMetContext allocations/sorts in GetWeekstatistiek, KookLijst, and RouteLijst with direct compact OrderRec CSR folds, adding mutation-invalidated zero-reflection JSON caches (OpenFacturenJSON, KlantenJSON, RouteLijstJSON), pre-sorting openFactuurSlots, adding backwards CSR ListBestellingen, in-place live order updates (no tombstone growth), and pooled Content-Length JSON writes. Verified byte-for-byte parity, zero forbidden tokens, race-free tests, and clean build; Go c=24 loadgen on a reflinked 10y copy improved throughput from 487 to 4,829 rps with all 9 endpoints well under Hyper SLOs (max single read 10.88 ms, dashboard_fanout 12.35 ms, week_write 17.98 ms, 0 errors).

## Lineage `beta` (read-only repo: `/home/wouter/embody/labs/veldt-events/runs/gemini-swarm/beta-app`)
Commits:
```
8da2a46 embody(10y/events-wake-1): event-log optimization
```
Diff stat vs baseline:
```
internal/eventlog/log.go    |  152 ++-
 internal/server/cache.go    |  197 ++++
 internal/server/server.go   |  634 +++++++---
 internal/service/service.go |   68 +-
 internal/store/date.go      |  239 ++++
 internal/store/fastjson.go  |  678 +++++++++++
 internal/store/replay.go    |  169 +++
 internal/store/store.go     | 2714 ++++++++++++++++++++++++++++++++++++++-----
 internal/xlsx/xlsx.go       |  266 +++--
 main.go                     |    1 +
 perf_test.go                |  394 +++++++
 11 files changed, 4855 insertions(+), 657 deletions(-)
```
Recorded `veldt.revision` testimony:
- wake-1 `8da2a46b6e` **promoted**: 

## Lineage `gamma` (read-only repo: `/home/wouter/embody/labs/veldt-events/runs/gemini-swarm/gamma-app`)
Commits:
```
612e2e6 embody(10y/events-wake-2): Eliminated c=24 read/write lock contention and GC pressure via direct compact BuildKookLijst (103x faster) and BuildRouteLijst, O(1)-invalidated daily/weekly ca
fcb0d4e embody(10y/events-wake-1): Fixed O(N^2) slice growth in setOrderIdx/setFactuurIdx, added direct compact BuildWeekstatistiek (18.1ms -> 1.16ms), verified zero data races under c=24 group c
```
Diff stat vs baseline:
```
bench_test.go                   |  387 +++++
 internal/eventlog/log.go        |  590 +++++++-
 internal/eventlog/sync_linux.go |   19 +
 internal/eventlog/sync_other.go |    9 +
 internal/server/server.go       |   98 +-
 internal/service/service.go     |  230 +--
 internal/store/compact.go       |  318 ++++
 internal/store/fastjson.go      | 1562 ++++++++++++++++++++
 internal/store/store.go         | 3043 +++++++++++++++++++++++++++++++++------
 internal/xlsx/xlsx.go           |  400 +++--
 main.go                         |    1 +
 perf_test.go                    |  602 ++++++++
 12 files changed, 6505 insertions(+), 754 deletions(-)
```
Recorded `veldt.revision` testimony:
- wake-1 `fcb0d4edf7` **promoted**: Fixed O(N^2) slice growth in setOrderIdx/setFactuurIdx, added direct compact BuildWeekstatistiek (18.1ms -> 1.16ms), verified zero data races under c=24 group commit and parallel replay, and built build/veldt-events-server with pure Go stdlib and append-only JSONL logs.
- wake-2 `612e2e6c93` **promoted**: Eliminated c=24 read/write lock contention and GC pressure via direct compact BuildKookLijst (103x faster) and BuildRouteLijst, O(1)-invalidated daily/weekly caches and pre-encoded JSON for open_invoices and route_day, sorted ordersByKlant binary search, removal of redundant post-commit RLock in SaveWeekbestellingen, and pooled XLSX scratch buffers; verified zero races, 100% parity, and 12.1x higher c=24 throughput (2,030 -> 24,487 req/s).

### Champion Synthesis Objective
Champion starts from **`alpha` (`08f1595a98`)** — **311.5 ms cold replay of 1.38 GB JSONL, 396.1 MB peak RSS, 5.57 ms billing for 1,200 invoices, 23.34 ms composite p95**!
Cherry-pick **Beta's (`8da2a46b6e`)** pre-encoded JSON response LRU + fine-grained `routeDays`/aggregate version watermarks + **`5.72 ms` `week_write` path** (`internal/server/cache.go` in `beta-app` — read-only!) AND scale cleanly to **`10gb` (5.78 GB pure JSONL, 25 years, 16.25M orders, 2.31M invoices, 18.6M events)** under Hyper SLOs (`cold_startup_ms <= 15,000 ms`, `billing <= 350 ms`, `export <= 60 ms`, reads `<= 15 ms`, fanout `<= 35 ms`, `week_write <= 40 ms`)!
