# Orchard study contract

## For the director

Threads are separate workspaces. Give each worker a copy of the same kit. Files written in one VM are not available to the next until delivered. Return one uniquely named artifact to the project's Context, verify it can be opened in a fresh thread, then release the old workspace. If file delivery isn't available, stop at a checkpoint and ask the operator to move the output. Never assume a background queue, persistency or budget that isn't there.

Three layers: `catalog.py` defines the questions, each `studies/Lxx.py` implements a world and competitors, `campaign.py` pairs them and validates records. The director does not invent scores. `board.py status` inspects delivered data in one assembled folder, not the state of running cloud VMs. Use a separate BOARD.md for live work. Python does not create cloud sessions.

Calibration: work from the extracted folder, not an uploaded read-only mount. Don't modify the originals. Use a new scratch directory for the extra shards. These commands run no nested pools. They require Python 3.10+ and Linux.

```sh
python3 -I -B campaign.py plan
python3 -I -B test_runner.py
python3 -I -B board.py card L01
python3 -I -B campaign.py run L01 out/L01/discovery.json --limit 2
python3 -I -B campaign.py run L01 out/L01/discovery.json
python3 -I -B campaign.py score L01 out/L01/discovery.json
for i in 0 1 2 3; do python3 -I -B campaign.py run L01 parts/p$i.json --shard $i 4; done
python3 -I -B campaign.py merge L01 parts/combined.json parts/p{0,1,2,3}.json
cmp parts/combined.json out/L01/discovery.json
python3 -I -B board.py status
```

The merge command uses Bash brace expansion. Rerunning `run` uses the exact same file and arguments except `--limit` (number of NEW pairs this call). Writes commit one complete pair at a time via atomic rename. An interruption leaves the last completed checkpoint; retry only when you know what failed. Never merge into an existing file. Use fresh output paths after source changes. Do not edit a receipt by hand. An infrastructure failure is not a scored policy miss. Timeouts, abstentions, control failures and non-attempts in a working simulation ARE outcomes and must be scored. A killed process must not silently reduce a denominator.

## For a worker

Replace L01 with the assigned ID. Read its catalog card. Each study is one standalone `studies/Lxx.py` with exactly this entrypoint:

```python
def evaluate(method: str, regime: str, seed: int) -> dict:
    # method = 'base' or a single letter A to H. regime is the exact catalog string.
    # Return one deterministically scored independent scenario or scenario block.
    # Example of format only, NOT a reference result:
    return {'score': 0.5, 'metrics': {'completed': 2, 'opportunities': 4, 'failures': 2}}
```

Higher is better. Score must be finite in [0,1]. Return the same nonempty numeric metrics keys in all arms, with at least two guard metrics. No strings, traces or arrays in this field. Limit each return to 768 bytes. A compact causal counterexample belongs in the report. Only use the Python standard library and the immutable `public/` modules. Study code cannot import a sibling, read the pending ledger, use global process randomness, use networking, self-modify, shell out or start additional workers. `campaign.py` adds `public/` to the import path. The kernel can be imported as `from embody import Loop`; never invoke its script entry point. Avoid helpers requiring a physical `/live/spec.json`.

For every contrast, use the same draw of the external world. Seed a local random stream with the provided seed; generate exogenous events before the first policy call or index them independently of action order. An action may change the world but must not re-roll luck. Use a separate, deterministic stream for policy exploration. Never give a policy future observations, target truth unavailable on the wire, seed labels, randomness for the next tick, or direct access to the evaluator. No fitting on the evaluation labels. Precommit the primary score and guard criteria before seeing any discovery result. Match observation and search budgets; report sensitivity to at least one nuisance variable. The neutral controller should be a serious competitor. Avoid defining a toy world that already assumes your conclusion.

Use `python3 -I -B campaign.py run Lxx out/Lxx/discovery.json --limit 2` for a cheap smoke *after* your design is written. Then resume without the limit. Full discovery = 8 interventions × 3 regimes × 12 seed blocks. This means 288 matched pairs, not 288 independent datasets. Each intervention sees the same 36 environments. Baseline outcomes must match across interventions. Return results by regime, including paired wins, losses and ties. Bootstrap whole independent seeds if useful, not samples within a trajectory; label uncertainty honestly.

Keep calculations proportionate to the coding task: one serial runner at a time per cloud thread, ≤2 GiB scratch, no service processes, 5 minutes max per command. If a full run is too slow, use `--limit` for resumable batches. Use at most one repair to a broken discovery design, with a new preregistration and folder; record the old outcome. Never repeat until significant. If this isn't enough, ship a clearly partial packet and explain why.

Add focused tests, especially a fixture where your favorite approach fails. Verify your own code without external downloads. Deliver these relative paths in `Lxx-discovery.zip`: `notes/Lxx.md`, `studies/Lxx.py`, `tests/test_Lxx.py`, `out/Lxx/discovery.json`, `out/Lxx/REPORT.md`. The supplied L01 module must not be changed. Include commands, Python version, elapsed CPU/wall, all exclusions, actual sample counts and a minimal failed trajectory. Don't include caches, lock files, tokens, raw dumps or the whole kit again. Never send credentials or post to external channels.

## Review and freeze

Treat submitted code as untrusted. Inspect archive paths, size and symlinks, then inspect the code before running it in a fresh isolated cloud sandbox without connectors. Merge only the paths for the assigned lab, preserving the exact common kit. `board.py status` reads data and fingerprints source without importing a submitted study. Checksums catch accidental damage, not dishonesty. The reviewer owns counterexamples and independently reproduces results; never accept numbers on checksum alone.

After a complete review, exactly one integration thread runs the following, replacing L01 with the family ID:

```sh
python3 -I -B board.py freeze L01
# Save out/L01/freeze.json to project Context BEFORE executing the command printed above.
# To print the same command after handoff:
python3 -I -B board.py command L01
```

`freeze` binds the source, discovery checksum, highest equally weighted mean paired difference over regimes (alphabetical tie break) and a new random confirmation nonce. It always nominates one challenger, even if all deltas were negative. This is NOT automatic promotion. Return lock+source to a separate confirmation workspace. Run the printed command once, resuming the same path if interrupted. Do not change code or regenerate the nonce. `python3 -I -B board.py status` now shows paired confirmation results by regime. `RECEIVED` means complete, not accepted. A new nonce produces new scenario seeds, not a secret world; confirmation is a check of seed generalization, not an independent physical trial. A confirmed gain with an unacceptable guard regression is rejected. Where feasible test transfer and adversarial conditions not considered during discovery. Include all attempted labs in the final accounting, even failures.
