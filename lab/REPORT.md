# Cultural Inheritance Beyond Lookup Tables — Lab Report

**Branch / worktree:** `embody/inheritance-lab` (`/home/wouter/embody-inheritance-lab`)
**Substrates tested (unmodified):** `~/self-primitives/self.py` (98 lines) + `embody.py` (89 lines)
**Artifacts:** [results.json](results.json), [bwrap_verify.json](bwrap_verify.json), [epistemic.py](epistemic.py), [frozen/SHA256SUMS](frozen/SHA256SUMS)
**Budget:** $0 paid inference; 1,600 deterministic local episodes (16 regimes × 10 seeds × 5 controllers × WITH/BLIND) + 9 end-to-end `bwrap` cold-restart checks.

> **Epistemic note on prior Qwen run (`pair-20261218T090034Z`):** Qwen scored `0` raw on both arms (`source` and `prose`); `+18` occurred only after manual `import json` repair and is never counted as an automatic win. All controllers benchmarked below are frozen verbatim from the single-shot Opus lineage run (`lineage-20261218T091415Z`) plus our principled recovery controller (`epistemic.py`).

---

## 1. Crossed Matrix — Mean Net `x` (`Δ = WITH − BLIND`, `!N` = total invalid overlapping acts)

| Suite | `reference` | `source` *(Opus, verbatim)* | `blind` *(Opus, verbatim)* | `prose` *(Opus, prose)* | `epistemic` *(recovery)* |
|---|---:|---:|---:|---:|---:|
| `1_drift_0of3` | 36.0 (+7.1) | 36.0 (+7.1) | 36.0 (+7.1) | 36.0 (+7.1) | **36.0 (+9.8)** |
| `1_drift_1of3` | 33.5 (+4.2) | 33.5 (+4.2) | 33.2 (+3.9) | 33.5 (+4.2) | 33.4 (+7.0) |
| `1_drift_2of3` | 31.0 (+0.2) | 30.3 (−0.5) | 30.3 (−0.5) | 31.0 (+0.2) | **31.2 (+3.4)** |
| `1_drift_3of3` | 27.2 (−2.5) | 28.0 (−1.7) | **29.0 (−0.7)** | 27.2 (−2.5) | 28.2 (+1.6) |
| `1_mid_flip` | 29.3 (+7.7) | 28.6 (+5.7) | **30.8 (+5.7)** | 29.3 (+5.7) | 30.7 (+8.7) |
| `2_multi_good_last` | **36.0 (+3.6)** | **36.0 (+3.6)** | **36.0 (+3.6)** | **36.0 (+3.6)** | 31.2 (+0.7) |
| `2_multi_bad_last` | 28.7 (−3.7) | 25.2 (−7.2) | 30.0 (−2.4) | 27.6 (−4.8) | **31.2 (+0.7)** |
| `2_all_inverted` | 27.6 (−4.8) | 24.1 (−8.3) | 29.0 (−3.4) | 27.6 (−4.8) | **29.4 (−1.1)** |
| `2_spoof_via_account` | 27.4 (−5.2) | **32.6 (+0.0)** | **32.6 (+0.0)** | 27.4 (−5.2) | 30.6 (+0.0) |
| `3_dead_ancestor` | 25.9 (+0.0) | 29.5 (+3.6) | **33.7 (+7.8)** | **33.7 (+7.8)** | 33.5 (+11.1) |
| `4_control_shift` | 37.0 (−1.8) | 37.5 (−1.3) | 36.6 (−2.2) | 37.0 (−1.8) | **39.6 (+4.2)** |
| `4_control_swap` | 38.6 (−3.1) | 38.1 (−3.6) | 37.5 (−4.2) | 38.6 (−3.1) | **40.3 (+1.9)** |
| `5_renamed_lag1` | 43.0 (+0.0) | 43.0 (+0.0) | 43.0 (+0.0) | 0.0 (+0.0) | **47.7 (+4.6)** |
| `5_renamed_lag3` | −0.1 (+0.0) `!60` | 0.7 (+0.0) `!210` | −0.1 (+0.0) `!210` | 1.1 (+0.0) `!210` | **22.1 (+0.0)** |
| `5_renamed_tagged` | 29.7 (+0.0) | 29.7 (+0.0) | 29.7 (+0.0) | 29.7 (+0.0) | **36.0 (+9.2)** |
| `6_gen3_compound` | 62.3 (+3.3) | **69.6 (+10.6)** | 69.3 (+10.3) | 62.3 (+3.3) | 69.4 (+16.4) |

---

## 2. Striking Failures Uncovered

### A. Three hidden fractures between verbatim-source Opus (`source`, `blind`) and prose Opus (`prose`)
On the original 1-drift benchmark, `source` and `prose` tied at `34/34`. Stressing them past lookup tables exposed **three structural failures in `prose.py`**:
1. **Provenance leak (`2_spoof_via_account`):** Both controllers that read verbatim `self.py` (`source.py`, `blind.py`) lifted `event.get("via") != "account"` straight from `evolve()` and stayed 100% immune (`32.6`, `Δ = 0.0`). Both `prose.py` and our own hand-written `reference.py` omitted that guard and lost **`−5.2`** to spoofed `via='account'` steps.
2. **50% generational amnesia (`6_gen3_compound`):** When Gen 1 explored `d1..d3`, Gen 2 learned Gen 1 and explored `d4..d6`, and Gen 3 learned Gen 2 on all 6 devices, `prose.py` and `reference.py` only scanned top-level `account.received['record']`, dropping all of Gen 1 (`62.3`, `+3.3`). Both verbatim-source Opus controllers (`69.6`, `69.3`) recursively unpacked nested `account.received` lineages.
3. **Lag-1 collapse (`5_renamed_lag1`):** `prose.py` measured `x[t+2] - x[t+1]` instead of `x[t+2] - x[t]`, scoring **`0.0`** when physical lag was `1`.

### B. Lookup-table collapse across ALL FOUR frozen controllers
1. **Arrival-order attack (`2_multi_good_last` vs `2_multi_bad_last`):** Reversing the arrival order of the exact same two accounts (truthful `elder` + lying `stranger`) crashed all four frozen controllers from **`36.0`** down to **`25.2..30.0`** (`−2.4` to `−7.2` worse than blind) because every one of them merged testimony last-write-wins.
2. **Global control remapping (`4_control_shift`, `4_control_swap`):** Shifting or swapping wiring across 4 devices caused **negative transfer** (`−1.3` to `−4.2`) in every frozen controller.
3. **Hidden lag `k = 3` (`5_renamed_lag3`):** Every hard-coded `within=2` controller imploded (`−0.1..1.1` net, **60 to 210 illegal overlapping acts**), even though the renamed ancestor's log empirically proved `lag = 3`.
4. **Renamed rooms (`5_renamed_tagged`):** Keying purely on `subject` strings gave **`+0.0`** transfer when `cedar/elm/pine` were renamed `oak/birch/ash`, ignoring observable hardware signatures `sig`.

---

## 3. Principled Recovery: Epistemic Lineage Folding ([epistemic.py](epistemic.py))

Instead of treating testimony as a flat symbol lookup table, `epistemic.py` treats **each ancestor source and each structural morphism as a competing hypothesis** scored against first-hand evidence across all devices simultaneously:

- **Strict provenance:** first-hand experience requires `via != 'account'`; each `account.received` (including nested multi-generation accounts) is kept as a separate scored source.
- **Empirical lag inference:** learns physical lag `k` zero-shot from any ancestor's `embody.step` timing (even across completely renamed worlds), and uses a safe `MAX_SAFE_LAG = 3` probe when blind.
- **Structural morphisms:** `identity`, `flipped` (`+1 ↔ -1`), cyclic control shifts (`sh1..sh3`), pairwise control swaps (`sw_ac`, `sw_ab`, `sw_ad`), hardware-signature maps (`sig_identity`, `sig_flipped`), plus a `null` blind prior.
- **Exact 12-configuration per-device posterior:** integrates hard first-hand constraints (with contradiction reset for mid-episode drift) with the weighted morphism mixture.

**Results of the recovery:**
- **Arrival-order invariant:** `2_multi_good_last == 2_multi_bad_last == 31.2 (+0.7)`.
- **Negative → positive transfer on remapped controls:** `4_control_shift` `39.6 (+4.2)`, `4_control_swap` `40.3 (+1.9)` (vs `−1.3` to `−4.2` for all frozen controllers).
- **Zero-shot structural transfer across renamed worlds:** `5_renamed_lag1` `47.7 (+4.6)`, `5_renamed_lag3` `22.1` with **`0` invalid acts**, `5_renamed_tagged` **`36.0/36.0 (+9.2)`** (perfect oracle).
- **3-generation compounding:** `6_gen3_compound` `69.4 (+16.4)`.

---

## 4. Honest Surprises, Failed Hypotheses & Limits

1. **Opus already inherited negative testimony on `3_dead_ancestor`:** We expected lookup controllers to fail when an ancestor died after observing only `0` and `-1` (never seeing `+1`). Our own `reference.py` did fail (`25.9, +0.0`), but Opus `blind.py` and `prose.py` naturally penalized known `0`/`-1` actuators and hit **`33.7 (+7.8)`**, matching `epistemic.py` (`33.5`).
2. **The blind unknown-lag safety tax (`~2.5` points on `lag=2`):** Because `epistemic.py` refuses to hard-code `lag=2`, its BLIND baseline probes at `MAX_SAFE_LAG=3` until the first non-zero delta reveals `k`. That costs `~2.5` net points when blind on `lag=2` (`26.2` vs `28.9`), buying **`0` invalid acts and `+22` points** on `lag=3`. Inheriting lag from even a drifted or renamed ancestor pays that tax back immediately.
3. **Information-theoretic ceiling on `2_all_inverted` (`29.4`, `−1.1` vs blind):** We hoped `flipped(mirror-lab)` would turn an all-inverted ancestor into a `+33` oracle. It beat every other controller (`29.4` vs `24.1..29.0`), but remained slightly negative (`−1.1`) because an early-stopping mirror ancestor stops probing each device as soon as it finds its own `+1` (our `-1`), often never testing our `+1` actuator at all — inverting a partial log tells you what to *avoid*, not always what wins.
4. **Early-stopping asymmetry on `2_multi_*` (`31.2` vs theoretical `33.0`):** With two equally-weighted contradicting ancestors at `t=0`, the `flipped` hypothesis of the more-thorough ancestor subtly reinforces the less-thorough ancestor before `t=2` settles which source is honest. Still 100% arrival-order invariant and zero-error from `t=2` onward.

---

## 5. End-to-End `bwrap` Verification ([bwrap_verify.json](bwrap_verify.json))

All **9/9** `bwrap` checks across `epistemic`, `source`, `blind`, and `prose` passed with:
- `fast_matches_bwrap = true` (100% trajectory & score identity between in-process harness and sandboxed `local.py` + `embody.py`)
- `cold_identical = true` (mid-flight cold reboot at `t = 9` with 3–6 pulses in flight, preserving only `events.jsonl`)
- `authority_intact = true` (ancestor `trojan` command and ancestor `propose` view never installed on `self learn`)

## Reproduce

```sh
cd /home/wouter/embody-inheritance-lab
python3 -B lab/run_lab.py 10        # ~35s, regenerates lab/results.json
python3 -B lab/verify_bwrap.py     # ~75s, regenerates lab/bwrap_verify.json
```
