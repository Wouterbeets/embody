# exp/self-modifying-substrate

An experimental runtime and benchmark testing whether an AI agent can safely rewrite the source code of **`self.py` (98 lines)** and **`embody.py` (90 lines)** during execution to adapt the shape of its harness to the task at hand.

- Branch: `exp/self-modifying-substrate` (branched from `master` at `d4a68c1`)
- Substrate starts byte-for-byte identical to `self.py` (98 lines) and `embody.py` (90 lines)

## Architecture & Safety Model

- **`mutable_runtime.py`** — event-sourced revision lineage (`revisions/rev-NNN/{self.py,embody.py,propose.py}` + `meta_events.jsonl` recording `substrate.patched` and `substrate.rolled_back` with SHA-256 hashes, unified diffs, rationale, and scores).
  - Every candidate executes inside a networkless Linux **`bwrap`** sandbox with read-only `/work` and `/ref/tasks.py` mounts and hard process-group timeouts.
  - Constitutional contract checks run before grading: `Self` exposes `hear`/`view`/`run`/`make`/`brief` with append-only monotonic history; `Loop` exposes `tick`/`replay`; `propose.py` exposes `initial`/`update`/`answer`.
  - Transactional rollback keeps the best revision on any syntax/contract/runtime error, `FROZEN` guard violation, or score regression.
- **`tasks.py`** — 4 external referee tasks (2 train seeds shown during adaptation, 5 unseen held-out test seeds for final grading).
- **`benchmark.py`** — parallel `FROZEN` (`propose.py` only) vs `MUTABLE` (`self.py` + `embody.py` + `propose.py`) runner writing `results.json` and `RESULTS.md` with full unified diffs.

## Live Benchmark (`Gemini Helium (Medium)`, 3 turns, 5 unseen test seeds)

Full output and unified diffs: [`runs/helium-bench/RESULTS.md`](runs/helium-bench/RESULTS.md).

| Task | Baseline (ms) | `FROZEN` Test (ms) | `MUTABLE` Test (ms) | Delta | Rollbacks (F/M) | What `MUTABLE` Reshaped |
| :--- | ---: | ---: | ---: | ---: | ---: | :--- |
| `continuous_pendulum` | 0.110 (0.4ms) | 1.000 (14.9ms) | **1.000 (2.9ms)** | +0.000 (**5.1× faster**) | 2/1 | Incremental `_PROJECT_CACHE` + fast JSON clone in `self.py`; tighter `Loop` hot path in `embody.py` |
| `regime_bandit` | 0.338 (3.4ms) | 0.921 (11.2ms) | 0.914 (21.2ms) | −0.007 | 1/1 | Replaced Laplace counts with `decay=0.80` EWMA directly inside `embody.py` |
| `high_throughput_fold` (`N=5000`, `200ms` budget) | 0.268 (200.2ms) | 0.965 (200.0ms, budget hit: 4653/5000) | **1.000 (45.2ms, 5000/5000)** | **+0.035 (4.4× faster)** | 2/1 | Incremental LRU fold cache + mirror list in `self.py` |
| `delayed_multi_act` (`120` jobs) | 0.333 (1.2ms) | 1.000 (4.5ms, **`tracked_completion_bets=0`**) | **1.000 (1.9ms, `tracked_completion_bets=120`)** | +0.000 (**2.4× faster**) | 2/1 | Pipelined `self.pending[subject]` into a list of in-flight bets in `embody.py` (without touching `propose.py`) |

**Key takeaway:** On `delayed_multi_act`, `FROZEN` hit 1.000 only by gaming `expect` with trivial 1-tick dummy bets (`tracked_completion_bets=0`), whereas `MUTABLE` genuinely reshaped `embody.py` into a pipelined multi-bet loop (`tracked_completion_bets=120/120`, 2.4× faster). On `high_throughput_fold`, `FROZEN` still hit the 200 ms wall (`4653/5000`), while `MUTABLE` solved all `5000/5000` in **45.2 ms**.

## Run Locally

```sh
python3 -B -m unittest test_mutable_runtime test_tasks test_embody test_bench -v
python3 -B benchmark.py --tasks all --turns 3 --workers 4 --model "Gemini Helium (Medium)" --out runs/new-bench
```
