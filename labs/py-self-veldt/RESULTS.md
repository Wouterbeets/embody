# `py-self-veldt` RSI Run Results (`gemini-rsi-1`: `1y` → `5y`)

Source of truth: [history.json](file:///home/wouter/embody/labs/py-self-veldt/runs/gemini-rsi-1/history.json) (6 recorded evaluations, profile `py-hyper`, Go loadgen, concurrency `16`).

> **Note on "baseline vs salvaged vs evolved":** `history.json` contains **1** `1y` baseline (`e1fc6e1431`), **4** salvaged `1y` candidates (`salvage-1` through `salvage-4`, all passing every SLO, with `32146827c4` chosen as `salvaged_best`), and **1** `5y` evaluation (`32146827c4` evaluated as `wake=0`, `outcome=baseline`). No separate subsequent `evolved` wake entries beyond `32146827c4` are present in `history.json`.

---

## Summary Table: Throughput, Startup, RSS, Billing, Export

| Tier | Wake | SHA | Outcome | SLO Met | JSONL (MB) | RPS | Total Req | Duration (s) | Errors / Conflicts | Composite p95 (ms) | Cold Startup (ms) | Cold Rebuild (ms) | Startup RSS (MB) | Peak RSS (MB) | Rebuild RSS (MB) | Billing Batch (ms) | Export (ms) | Export (bytes) |
| :--- | :--- | :--- | :--- | :---: | ---: | ---: | ---: | ---: | :---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `1y` | `0` | `e1fc6e1431` | `baseline` | No (1/6) | 25.171 | 8.8 | 83 | 9.432 | 0 / 0 | 5754.046 | 2623.263 | 2474.66 | 225.93 | 238.52 | 227.13 | 4152.267 | 82.763 | 50788 |
| `1y` | `salvage-1` | `32146827c4` | `salvaged_best` | Yes (6/6) | 25.171 | 4844.52 | 38768 | 8.002 | 0 / 0 | 19.286 | 427.03 | 444.15 | 61.33 | 103.33 | 62.23 | 3.933 | 3.645 | 64012 |
| `1y` | `salvage-2` | `42d496d0db` | `salvaged_pass_not_best` | Yes (6/6) | 25.171 | 3622.53 | 28995 | 8.004 | 0 / 0 | 23.946 | 243.986 | 303.614 | 58.83 | 116.78 | 75.47 | 3.036 | 5.319 | 64012 |
| `1y` | `salvage-3` | `0853052eb3` | `salvaged_pass_not_best` | Yes (6/6) | 25.171 | 2421.39 | 19391 | 8.008 | 0 / 0 | 41.602 | 285.782 | 364.763 | 87.37 | 164.94 | 100.27 | 4.012 | 7.934 | 64012 |
| `1y` | `salvage-4` | `0deaecab69` | `salvaged_pass_not_best` | Yes (6/6) | 25.171 | 2232.35 | 17871 | 8.005 | 0 / 0 | 30.167 | 425.278 | 504.824 | 77.94 | 139.21 | 78.93 | 3.54 | 5.66 | 64012 |
| `5y` | `0` | `32146827c4` | `baseline` | Yes (6/6) | 360.419 | 1913.04 | 15316 | 8.006 | 0 / 0 | 63.008 | 2388.0 | 2488.441 | 626.71 | 741.26 | 633.73 | 10.833 | 8.869 | 183402 |

### Key Ratios (`1y` Baseline `e1fc6e1431` → `salvaged_best` `32146827c4`)

- **Throughput (RPS):** `8.8` → `4844.52` (**550.51×**), total requests `83` → `38768` (**467.08×**).
- **Composite p95:** `5754.046 ms` → `19.286 ms` (**298.35×** lower).
- **Cold startup:** `2623.263 ms` → `427.03 ms` (**6.14×** faster); cold rebuild `2474.66 ms` → `444.15 ms` (**5.57×** faster).
- **Memory (RSS):** startup `225.93 MB` → `61.33 MB` (**3.68×** lower); peak `238.52 MB` → `103.33 MB` (**2.31×** lower).
- **Billing batch:** `4152.267 ms` → `3.933 ms` (**1055.75×** faster).
- **Invoice export:** `82.763 ms` → `3.645 ms` (**22.71×** faster).
- **`5y` scale (`14.32×` JSONL, `25.171 MB` → `360.419 MB`):** `32146827c4` still clears every `5y` SLO on `wake=0` at `1913.04` RPS (**217.39×** the `1y` baseline RPS).

---

## SLO Status & Limits

| Tier | `cold_startup_ms` | `single_read_p95_ms` | `dashboard_fanout_p95_ms` | `week_write_p95_ms` | `billing_batch_ms` | `export_invoices_ms` |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| `1y` limit | 1000.0 | 25.0 | 60.0 | 60.0 | 150.0 | 50.0 |
| `5y` limit | 8000.0 | 30.0 | 80.0 | 80.0 | 300.0 | 80.0 |

- **`1y` baseline (`e1fc6e1431`):** passed `zero_errors`; failed `read_p95_slo`, `write_p95_slo`, `billing_slo`, `export_slo`, `cold_startup_slo`.
- **All 4 `1y` salvaged candidates (`salvage-1`..`salvage-4`) and `5y` (`32146827c4`):** passed all 6 SLOs (`read_p95_slo`, `write_p95_slo`, `billing_slo`, `export_slo`, `cold_startup_slo`, `zero_errors`), with `constitutional_ok=true`, `parity_ok=true`, `jsonl_grew_ok=true`, `cold_rebuild_ok=true`, `export_ok=true`, `discarded_non_jsonl_files=0`, `discarded_non_jsonl_bytes=0`, and zero static/import/binary violations.

---

## Per-Endpoint p95 Latency (ms)

| Endpoint | `1y` Baseline (`e1fc6e1431`) | `1y` `salvage-1` (`32146827c4`) | `1y` `salvage-2` (`42d496d0db`) | `1y` `salvage-3` (`0853052eb3`) | `1y` `salvage-4` (`0deaecab69`) | `1y` Speedup (`e1fc6e1431` → `32146827c4`) | `5y` `wake=0` (`32146827c4`) |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `archive_search` | 1508.341 | 5.439 | 8.135 | 12.793 | 9.684 | 277.32× | 14.059 |
| `customer_search` | 1907.196 | 5.556 | 8.316 | 12.818 | 9.76 | 343.27× | 14.532 |
| `dashboard_fanout` | 2390.792 | 7.532 | 11.315 | 17.267 | 11.473 | 317.42× | 19.689 |
| `kitchen_week` | 2063.488 | 5.699 | 8.24 | 13.411 | 10.362 | 362.08× | 14.775 |
| `open_invoices` | 2335.187 | 5.492 | 8.102 | 12.821 | 9.711 | 425.2× | 13.631 |
| `order_history` | 2250.1 | 5.52 | 8.273 | 12.119 | 9.864 | 407.63× | 14.093 |
| `route_day` | 1641.716 | 6.037 | 8.182 | 12.519 | 10.191 | 271.94× | 15.928 |
| `week_write` | 3524.417 | 9.303 | 13.697 | 31.412 | 18.145 | 378.85× | 23.853 |
| `weekstat` | 2554.319 | 5.812 | 8.13 | 12.805 | 10.052 | 439.49× | 15.16 |

All 9 endpoints had `0` errors and `0` conflicts across all 6 evaluations.

---

## Billing, Rebuild & Persistence Integrity

- **`1y` (all 5 runs):** `aangemaakt=200`, `overgeslagen=0`, `new_invoice_count=200`, `subtotaal_cents=1432475`, `korting_cents=9750`, `totaal_cents=1422725`, `dup_aangemaakt=0`, `dup_guard_ok=true`, `open_cache_ok=true`. Cold rebuild matched `expected_open_count=320`, `expected_totaal_cents=2066000`, `rebuilt_dup_aangemaakt=0`.
- **`5y` (`32146827c4`):** `aangemaakt=600`, `overgeslagen=0`, `new_invoice_count=600`, `subtotaal_cents=4346775`, `korting_cents=27500`, `totaal_cents=4319275`, `dup_aangemaakt=0`, `dup_guard_ok=true`, `open_cache_ok=true`. Cold rebuild matched `expected_open_count=820`, `expected_totaal_cents=5521975`, `rebuilt_dup_aangemaakt=0`.
- **JSONL append-only growth:** `sub/auth/events.jsonl`, `sub/facturen/events.jsonl`, and `sub/orders/events.jsonl` grew in every run; `discarded_non_jsonl_files=0` in every run.
  - `1y` baseline `sub/orders/events.jsonl` delta: `15718` bytes (`21028305` → `21044023`).
  - `1y` `salvage-1` `sub/orders/events.jsonl` delta: `5191923` bytes (`21028305` → `26220228`).
  - `5y` `wake=0` `sub/orders/events.jsonl` delta: `2151947` bytes.

---

## Rollbacks & Selection

- **Rollbacks recorded in `history.json`:** **0** (no failed candidate or rollback outcome entries).
- **Non-promoted passing candidates:** **3** (`salvage-2` `42d496d0db`, `salvage-3` `0853052eb3`, `salvage-4` `0deaecab69`), all marked `salvaged_pass_not_best` behind `salvage-1` (`32146827c4`, `4844.52` RPS, `composite_p95_ms=19.286`).

---

## Key `self.py` / `embody.py` Diff Highlights (`e1fc6e1431` → `32146827c4`)

- **`embody.py`:** **Unchanged** (0 lines changed in `git diff e1fc6e1431..32146827c4 -- self.py embody.py`).
- **`self.py`:**
  - Added `project_incremental(history, state, update, cursor=0, answer=None, args=())` to fold only events appended after a byte/index cursor using `history.iter_from(cursor)` when available (falling back to index slicing).
  - Added `_META_ADD` / `_META_DEL` lookup tables and `_fold_initial_state(history)` for a fast single-pass startup fold that avoids per-event dict copies on domain events while maintaining `events`, `commands`, `views`, and `intents`.
  - Extended `Self.__init__` to accept `_precomputed_state` and `_cursor` and initialize `self._indexes = {}`.
  - Added `Self.attach_index(name, index)` and `Self.sync()` so pluggable secondary indexes stay incrementally synced on external appends.
  - Updated `Self.hear()` to only call `evolve()` for meta events (`_META_ADD`/`_META_DEL`), push committed events directly to attached indexes, update `events` count once per batch, and advance `self._cursor`.
- **Companion app files modified in `32146827c4` (from git diff stat):** `self.py`, `server.py`, `tools.py`, and `veldt_views.py` (with `constitutional_details.self_api_ok=true` and `embody_api_ok=true`).
