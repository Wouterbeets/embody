# Peer Lineage Evidence — True GIL-Free Go Loadgen Tournament (`10y.db`, 2.1 GB, `c=24, d=10s`, Hyper SLOs)

| Lineage | Throughput | Composite p95 | `billing` | `export` | `startup` | `slo_met` | Failing SLOs |
|---|---:|---:|---:|---:|---:|---|---|
| **`v1`** | **544.48 req/s** | **239.350 ms** | 211.48 ms | 46.91 ms | 7735 ms | False | `read_p95_slo,write_p95_slo,billing_slo,export_slo` |
| **`alpha`** | **2265.23 req/s** | **60.726 ms** | 126.69 ms | 35.49 ms | 7133 ms | False | `write_p95_slo,billing_slo,export_slo` |
| **`beta`** | **4292.64 req/s** | **33.123 ms** | 99.49 ms | 15.15 ms | 4572 ms | False | `write_p95_slo` |
| **`gamma`** | **1160.52 req/s** | **108.912 ms** | 88.12 ms | 37.00 ms | 6625 ms | False | `read_p95_slo,write_p95_slo,export_slo` |

### Per-Endpoint p95 (ms)

| Endpoint | Hyper Limit | `v1` | `alpha` | `beta` | `gamma` |
|---|---:|---:|---:|---:|---:|
| `archive_search` | <= 15 ms | 27.06 | 5.88 | **3.03** | 10.51 |
| `customer_search` | <= 15 ms | 33.04 | 5.93 | **3.12** | 10.34 |
| `dashboard_fanout` | <= 35 ms | 47.89 | 8.70 | **4.08** | 17.57 |
| `kitchen_week` | <= 15 ms | 35.37 | 8.14 | **4.22** | 13.25 |
| `open_invoices` | <= 15 ms | 27.13 | 5.92 | **3.10** | 10.42 |
| `order_history` | <= 15 ms | 26.08 | 6.19 | **3.30** | 10.77 |
| `route_day` | <= 15 ms | 43.90 | 6.05 | **3.10** | 10.58 |
| `week_write` | <= 40 ms | 310.45 | 76.04 | **40.74** | 149.49 |
| `weekstat` | <= 15 ms | 44.91 | 8.47 | **3.97** | 17.28 |

## Lineage `alpha` (read-only repo: `/home/wouter/embody/labs/veldt-scale/runs/hyper-swarm/alpha-app`)
Commits:
```
d5a3f3a embody(10y/wake-1): candidate optimization
```
Diff stat vs `d174d7d`:
```
internal/audit/audit.go            | 101 +++++++++++++------
 internal/domain/kooklijst.go       |  11 ++-
 internal/domain/route.go           |  22 ++---
 internal/export/excel.go           |   8 ++
 internal/server/server.go          |   4 +-
 internal/service/scale_test.go     |  73 ++++++++++++++
 internal/service/service.go        | 127 ++++++++++++++----------
 internal/storage/db.go             |   6 +-
 internal/storage/projections.go    |  46 ++++++++-
 internal/storage/repos.go          |  56 ++++++++---
 internal/storage/transactions.go   | 194 +++++++++++++++++++++++++++++++++++++
 internal/storage/week.go           |  70 +++++++++----
 internal/webapi/api.go             |   4 +
 internal/webapi/local_load_test.go |  45 +++++++++
 internal/webapi/responses.go       | 116 ++++++++++++++++++++++
 internal/webapi/responses_test.go  |  75 ++++++++++++++
 16 files changed, 817 insertions(+), 141 deletions(-)
```
Recorded `veldt.revision` testimony:
- wake-1 `d5a3f3a55e` **promoted**: 
- wake-2 `13bb3bb487` **rolled_back**: Parse week saves before locking, transact audit context with order changes, encode snapshots after unlocking, narrow invalidation, scan billing lines in index order, and stream invoice detail XML.
- wake-3 `afa5eae4c4` **rolled_back**: 
- wake-4 `-` **no_change**: 

## Lineage `beta` (read-only repo: `/home/wouter/embody/labs/veldt-scale/runs/hyper-swarm/beta-app`)
Commits:
```
9dda235 embody(10y/wake-2): candidate optimization
fd2d708 embody(10y/wake-1): Added bounded encoded JSON caching with concurrent miss coalescing, audit-driven dependency versions and global revision checks. Shared reads release the gate b
```
Diff stat vs `d174d7d`:
```
internal/audit/audit.go              |  56 ++++++++-
 internal/domain/route.go             |  49 ++++----
 internal/export/excel.go             |  57 ++++++---
 internal/export/invoice_rows.go      | 148 ++++++++++++++++++++++
 internal/export/invoice_rows_test.go |  46 +++++++
 internal/server/server.go            |   4 +-
 internal/server/snapshot_test.go     |  56 +++++++++
 internal/service/projections_test.go |  98 +++++++++++++++
 internal/service/service.go          | 117 ++++++++++--------
 internal/storage/billing.go          | 114 +++++++++++++++++
 internal/storage/calendar.go         | 230 +++++++++++++++++++++++++++++++++++
 internal/storage/oude_klanten.go     |   2 +-
 internal/storage/projections.go      | 144 +++++++++++++++++++++-
 internal/storage/repos.go            |  91 ++++++++++++--
 internal/storage/schema.go           |   1 -
 internal/storage/search.go           | 118 ++++++++++++++++++
 internal/storage/week.go             |  73 +++++++++++
 internal/webapi/api.go               |   4 +
 internal/webapi/snapshot.go          | 135 ++++++++++++++++++++
 19 files changed, 1426 insertions(+), 117 deletions(-)
```
Recorded `veldt.revision` testimony:
- wake-1 `fd2d70807a` **promoted**: Added bounded encoded JSON caching with concurrent miss coalescing, audit-driven dependency versions and global revision checks. Shared reads release the gate before network writes. Added SQLite-compatible customer and archive search projections, reduced route and week-write work, batched billing in original order and accelerated XLSX compression. Added HTTP invalidation and search parity tests.
- wake-2 `9dda2357a1` **promoted**: 
- wake-3 `ef40ba8847` **rolled_back**: 
- wake-4 `-` **no_change**: 

## Lineage `gamma` (read-only repo: `/home/wouter/embody/labs/veldt-scale/runs/hyper-swarm/gamma-app`)
Commits:
```
0484565 embody(10y/wake-1): Group weekly and monthly invoices in one transaction, preserve descending price accumulation and discount rounding, bulk insert with returned IDs, streamline XL
```
Diff stat vs `d174d7d`:
```
internal/audit/audit.go                |  11 +-
 internal/domain/factuur.go             |   5 +
 internal/domain/route.go               |  96 +++++++-------
 internal/export/bench_test.go          |  17 +++
 internal/export/excel.go               |  21 ++-
 internal/service/billing_batch_test.go | 104 +++++++++++++++
 internal/service/service.go            | 121 +++++-------------
 internal/storage/billing.go            | 226 +++++++++++++++++++++++++++++++++
 internal/storage/projections.go        |  82 +++++++++++-
 internal/storage/repos.go              |  50 +++++++-
 internal/storage/week.go               |  67 +++++++---
 internal/webapi/api.go                 |  24 +++-
 internal/webapi/response_test.go       |  72 +++++++++++
 13 files changed, 734 insertions(+), 162 deletions(-)
```
Recorded `veldt.revision` testimony:
- wake-1 `04845653bd` **promoted**: Group weekly and monthly invoices in one transaction, preserve descending price accumulation and discount rounding, bulk insert with returned IDs, streamline XLSX data and ZIP compression, share audited JSON by dependency revision, stream route fields, parallelize turnover warmup, and check invoice coverage once per week edit.
- wake-2 `f402bb973e` **rolled_back**: Share audit-versioned daily orders across routes, kitchen, turnover, statistics and transaction-checked invoice batches. Batch missing billing dates, retain descending price order, reuse customer dimensions, narrow history invalidation, reuse the locked ETag revision and immutable JSON, and stream styled invoice XML into the Excelize workbook. Add workbook round-trip and audited billing rollback tests.
- wake-3 `a5177bcc2c` **rolled_back**: 
- wake-4 `-` **no_change**: 

### Unpromoted Peer Forensics (Read-Only Refs)
- **Gamma `refs/failed/f402bb973e`** in `/home/wouter/embody/labs/veldt-scale/runs/hyper-swarm/gamma-app`: hit `billing=75.5ms`, `export=15.8ms`, `startup=4,224ms` (only skipped because Python GIL masked the speedup!).
- **Alpha `refs/failed/afa5eae4c4`** in `/home/wouter/embody/labs/veldt-scale/runs/hyper-swarm/alpha-app`: hit `week_write=64.9ms` (Python GIL), `billing=118.1ms`, `export=18.7ms`.

### Starting Point for Champion
Champion starts from **`beta` (`9dda235`)** — the clear GIL-free winner at **4,292.64 req/s** and **33.123 ms composite p95**!
Cherry-pick Alpha's best write-path / lock-scope / single-TX `SaveWeekbestellingen` wins AND Gamma's single-TX bulk `GenereerFacturenVoorDatum` (`75–88 ms`) AND scale cleanly to **`10gb.db` (11.17 GB, 25 years, 16.25M orders, 2.31M invoices, 16M audit rows)**!
Inspect `alpha-app` and `gamma-app` read-only with `git diff d174d7d..HEAD` / `read_file` whenever helpful, and edit ONLY `champion-app`!
