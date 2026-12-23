# Orchard calibration report

**Calibration passed.** The runner reproduces L01 exactly, however the run is interrupted or split, and it rejects duplicate and missing shards. The kit does not check whether a study is fair, so the rules in "Before building L02 to L16" need to be enforced by people and reviewers.

Run on 2026-12-23 with Python 3.13.18, Ubuntu 24.04 x86_64, 4 cores, one runner at a time. No kit file was changed.

## Results

| Check | Result | Wall time |
|---|---|---|
| `test_runner.py` | 7 of 7 passed | 0.4 s |
| L01 discovery, stopped after 2 pairs and resumed | 288 of 288 pairs | 12.1 s |
| L01 as four shards (72 pairs each) and merged | byte-identical to the resumed run | 12.4 s |
| Extra: L01 never interrupted | byte-identical | 12.2 s |
| Extra: L01 killed with SIGKILL at 89 pairs and resumed | byte-identical | 13.0 s |
| Merge with p0 supplied twice | rejected: `duplicate or foreign key` | |
| Merge without p3 | rejected: `incomplete: 216/288 pairs` | |
| Merge with p2 in place of p3 | rejected: `duplicate or foreign key` | |
| Merge onto an existing file | rejected: `merge destination already exists` | |

Nothing was excluded. All runs were on one machine and one Python version, so agreement across machines is untested. CPU time was not measured separately. The `public/` files were not compared with the GitHub revision named in the README.

L01 source fingerprint: `648742f0618e9ee9d577499f81949a294b35da1fc317fc7d49c0fd1a1cdeeb1b`
L01 discovery sha256: `834260225aa840c34410163af6bb0486346a8af608d19abb7f69b23edc58bf2a`

## L01 effects by regime

Mean paired difference in score (fraction of four targets reached and framed) against the fixed-torso baseline. Each regime has 12 seed blocks.

| Arm | Low | Middle | High | Mean | Win / loss / tie |
|---|---|---|---|---|---|
| C coupled | +0.125 | +0.063 | +0.521 | +0.236 | 19 / 0 / 17 |
| H staggered fan | +0.125 | +0.042 | +0.458 | +0.208 | 18 / 0 / 18 |
| G wide grid | +0.125 | +0.063 | +0.354 | +0.181 | 18 / 0 / 18 |
| B pitch | +0.125 | +0.042 | +0.354 | +0.174 | 17 / 0 / 19 |
| F small grid | +0.125 | +0.042 | +0.292 | +0.153 | 15 / 0 / 21 |
| D yaw then pitch | +0.125 | +0.042 | +0.250 | +0.139 | 14 / 0 / 22 |
| E yaw opposite pitch | +0.125 | +0.042 | +0.229 | +0.132 | 15 / 0 / 21 |
| A yaw | +0.125 | +0.063 | +0.021 | +0.069 | 9 / 0 / 27 |

The eight arms share the same 36 environments and baseline results, so these are not independent findings.

### What the L01 numbers mean

Out of 48 targets per regime (`log_ceiling.txt`):

| Regime | In camera frame with torso fixed | Baseline reached | Baseline framed | Arms framed |
|---|---|---|---|---|
| Low | 48 | 42 | 42 | 48 for every arm |
| Middle | 46 | 47 | 45 | 47 to 48 |
| High | 8 | 41 | 8 | 9 (A) to 33 (C) |

- **High:** the camera is fixed to the torso, so the baseline could frame at most 8 of 48 targets, whatever its arm does. The gain is real geometry, but the baseline could not compete.
- **Low:** every arm hits the maximum, so this regime cannot separate them. The gain comes from reaching 6 more targets, not from better framing.
- L01 therefore shows that moving the torso brings high targets into view. It does not show a better search strategy, and it is a poor template for a "strong baseline".

## Before building L02 to L16

"Tested" means I ran a throwaway toy study outside the saved kit (`probe.sh`, `log_probe.txt`). "Read" means it follows from the code or documents.

1. **Hidden state in a study goes unnoticed (tested).** A candidate that kept a counter between calls gave different single and sharded results. Both were accepted as complete. The runner only checks that the baseline is stable. *Rule: every lab must repeat the four-shard merge and `cmp`, not only L01.*
2. **Fairness is not checked (tested).** A study that returned 0.9 for arm F by name reached `REVIEW` with 36 wins out of 36. It also reported one metric, although the protocol requires two guard metrics. *Rule: reviewers check that method names are used only to build the policy, never in the world or scoring, and that two guards exist.*
3. **Baselines can be capped (read, seen in L01).** *Rule: each lab reports the best score its baseline could reach per regime, and avoids regimes where all arms hit 0 or 1.*
4. **Discovery seeds are public and fixed (read).** The nonce is always `dev-v1`, so a builder can tune on the scoring seeds by accident. *Rule: develop on separate scratch seeds and run the official discovery once the design is final.*
5. **Preregistration is not bound to results (read).** Notes and tests are outside the fingerprint. *Rule: deliver `notes/Lxx.md` to the project folder, with its sha256, before the first scored run.*
6. **A freeze can be redone, and confirmation can run without one (tested).** Deleting `freeze.json` gives a new nonce, and `campaign.py` accepted two nonces I chose myself. *Rule: one integration thread saves the freeze file to the project folder before confirming, and any receipt with another nonce is void.*
7. **Selection ignores guards, losses and control arms (tested and read).** An arm that lost all 36 pairs was still nominated. L12's "action swap negative" and "action shuffled placebo", and L02's "motion slowed equally", read as controls but can be nominated too. *Rule: freeze only if the nominee has a positive mean, acceptable guards and is not a control. Otherwise record a negative result.*
8. **There is no pass mark for confirmation (read).** The protocol does not say what counts as confirmed. *Rule: set the minimum effect, guard limits and by-regime rule in the preregistration. With 12 blocks per regime, put many episodes in each block to reduce noise.*
9. **L09 conflicts with the public Loop (read).** `Loop.observe` always checks `void` before a miss, and the lab may not modify the kernel. *Rule: build "fail-before-void" as a wrapper outside Loop and say so in the notes.*

**Do not patch `campaign.py`, `catalog.py` or `public/` once labs have started.** Even a comment added to `campaign.py` put a finished lab into `QUARANTINE` (tested). I recommend keeping the kit as supplied and applying the rules above in lab briefs and reviews.

## Exact commands

From a writable copy of `kit/embody-orchard`; full output is in `command-log.txt`.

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
python3 -I -B campaign.py merge L01 parts/dup.json parts/p{0,1,2,3}.json parts/p0.json   # rejected
python3 -I -B campaign.py merge L01 parts/missing.json parts/p{0,1,2}.json                # rejected
python3 -I -B campaign.py merge L01 parts/dup_and_missing.json parts/p{0,1,2,2}.json      # rejected
python3 -I -B campaign.py run L01 extra/single.json
timeout -s KILL 4 python3 -I -B campaign.py run L01 extra/killed.json
python3 -I -B campaign.py run L01 extra/killed.json
python3 -I -B board.py status
```

L01 was not frozen or confirmed, and no L02 to L16 lab was started.
