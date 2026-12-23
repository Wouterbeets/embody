# Orchard: small paired experiments on embodied control

Orchard asks 16 questions about how a prediction-accountable controller should look, remember, assign credit and practise. Each lab builds one small world, a tuned baseline and eight alternative policies, and compares them on matched random seeds.

**Every result here is synthetic.** The labs use toy worlds, some with the public G1 arm geometry. There is no contact physics, real image, RoboCasa run or physical robot. A confirmed result holds on new seeds of the same synthetic world. Treat it as a lead to test in a real simulator.

The campaign is complete. [RETURN.md](RETURN.md) is its summary: raw failure counts, effects by regime, two ideas worth trying in a real simulator, and all known process deviations.

## Status

All 15 labs are finished: **7 confirmed, 1 not confirmed, 7 negative**. L01 is the supplied calibration example. It was reproduced, but not reviewed or confirmed. A confirmed lab met its own pass mark, which is often a narrower result than its title suggests, so read the limits below.

Scores run from 0 to 1. "Gain" is the mean paired difference from that lab's own baseline. Each lab measures something different, so gains cannot be compared between labs.

| Lab | Question | Top arm | Discovery gain | Outcome |
|---|---|---|---|---|
| L02 | When is the last useful look on an approach? | C, late look | +0.155 | **Confirmed**, +0.151 [+0.131, +0.172] |
| L03 | Which clock makes a moving hand useful? | G, bounded fused clock | +0.068 | **Confirmed**, +0.071 [+0.056, +0.085], but only about +0.03 against a stronger baseline |
| L04 | When should a hand trust sight over joints? | F, outlier gate | +0.078 | **Not confirmed**: gain repeated (+0.077), but a guard limit was broken |
| L05 | Can touch teach distance? | G, learn from missed contact | +0.076 | **Negative**: breaks the clean-session guard |
| L06 | Changed body or changed world? | G, separate slow and fast drift | +0.059 | **Negative**: fails a guard and its mechanism check |
| L07 | Should a saved stumble teach the route planner? | C, soft spatial risk | +0.021 | **Confirmed**, +0.019 [+0.016, +0.022] |
| L08 | Can an agent change a false precondition? | H, effect planner with a preserve set | +0.049 | **Confirmed narrowly**, +0.058 [+0.050, +0.066] |
| L09 | Failed catch or interrupted reach? | F, weigh competing causes | +0.245 | **Negative**: breaks the false-blame guard |
| L10 | How to remember a new failure and keep old expertise? | G, learned forecast | +0.006 | **Negative**: below the +0.010 mark |
| L11 | When is waking a costly mind worth it? | H, expected value of information | +0.003 | **Negative**: fails a guard, and wrong assumptions turn the gain into a loss |
| L12 | Can a small learned predictor beat a rule? | E, outcomes plus shared forecast | +0.059 | **Confirmed**, +0.054 [+0.032, +0.076], for equal training data only |
| L13 | What is the cheapest useful practice? | G, retry the last failure | +0.013 | **Negative**: below the +0.02 mark, and loses when recovery is costly |
| L14 | Does the order of learning change what is learned? | A, sight first | +0.022 | **Negative**: below the +0.03 mark, about zero on fresh seeds |
| L15 | What can one robot lineage teach another? | E, claim plus check | +0.257 | **Confirmed**, +0.238 [+0.215, +0.261], against practising alone |
| L16 | When does combining two improvements hurt? | D, learned selector | +0.038 | **Confirmed**, +0.037 [+0.031, +0.042], but simply testing the merge does nearly as well |

Brackets are 95% block-bootstrap intervals on 36 fresh seed pairs. Negative labs were never sent to confirmation.

## What limits each result

The reviews found these limits. Quote them with the result.

- **L02:** the gain ends when the assumed drift and body errors shrink to about 0.6 times their size. At half size, the late look loses.
- **L03:** the reviewer's stronger baseline trusts the seen palm less while the hand moves fast. Against it, G gains +0.028 instead of +0.068 on the same fresh blocks. The claim is for a swaying body.
- **L04:** under hand occlusion, moves away from the target rose by 2.7 points against a limit of 2. The gain also disappears once the baseline learns its camera over several reaches (+0.002).
- **L05:** letting the baseline push 7 cm instead of 3 cm removes nearly all of G's lead (+0.004 left).
- **L06:** a baseline that ignores its first three observations gets most of G's gain (+0.051 of +0.061).
- **L07:** the gain falls to between +0.007 and +0.009 when every trip has a single shortest route. It helps choose between routes of similar length, and does not justify real detours.
- **L08:** H passed two harm limits by 3 and 5 events. A simple rule that clears only when no route is left does as well. Do not claim that the planner is better than that rule.
- **L09:** on 120 fresh blocks F's false blame rose by +0.064 against a limit of +0.03. With late receipts it also records 26% of real catches as failures.
- **L10:** G gains +0.005 on fresh seeds. A filter told how the world works gains +0.020, so there was room to win. Lifetime counts, the control, lose 0.026.
- **L11:** H's guard miss in discovery was probably bad luck. The stronger objection is that its gain becomes a loss when its assumed fault rate is four times too high.
- **L12:** E learns more than the rule from the same 1,200 training episodes. A rule searched about 22 times longer roughly matches it. The discovery gain under a spurious background did not repeat (-0.007 in confirmation), and E stumbles slightly more.
- **L13:** the negative result holds only when every trial rehearses the whole skill chain. In the reviewer's exploratory test, where skills could be practised alone and falls were cheap, retrying failures and hardest-first gained 0.06 to 0.08.
- **L14:** the 36-pair run had about a 47% chance of detecting an effect at its mark. On 180 fresh blocks, A gains +0.004 [-0.008, +0.015].
- **L15:** E beats practising alone for the same number of its own trials, when no more than half the lessons are false. The report's headline, "facts about the task cross and facts about the body do not", is built into the world, and the review rejected it as a finding. Checking claims adds only +0.025 to +0.035 over an unchecked version with looser trust.
- **L16:** testing both parents and the merge, without reading the situation, gets within 0.006 of D. Gripping 40% harder beat D in all three regimes, though it would fail a guard. The review advises against taking D to the real simulator.

## Do two confirmed ideas work together?

**They help each other slightly, but the pair is not adopted.** One test combined L02's late look with L03's fused clock in a new synthetic world, using 5,760 reaches that all four arms met.

| | Mean score |
|---|---|
| Control: early look, fixed delay | 0.721 |
| Late look | 0.678 |
| Fused clock | 0.724 |
| Both | 0.697 |

- **Interaction:** +0.015 [+0.009, +0.022]. The review found +0.013 [+0.002, +0.024] on fresh worlds.
- **Why it isn't adopted:** the pair scores 0.023 below the strong control, and three of the four preregistered marks failed.
- **The mark that passed is weak evidence.** Its +0.01 threshold was set after scratch results. The original blind prediction was +0.02 to +0.04, and the result misses it.
- **It depends on the error sizes.** When hidden errors are 1.5 times those L02 assumed, the pair beats the control (exploratory).

See the [report](interaction/REPORT.md) and [review](reviews/INTERACTION-REVIEW.md).

## Counts

- **Discovery:** 288 pairs per lab (8 arms, 3 regimes, 12 seed blocks). That is 4,320 pairs for the 15 labs, plus 288 for L01. The eight arms of a lab share the same 36 environments, so these are not independent findings.
- **Confirmation:** 36 pairs per lab for eight labs, 288 in total. Each was run once.
- **Interaction test:** 5,760 reaches, separate from the counts above.
- No pair was excluded, and no lab used its one allowed repair.

## How a lab works

1. The lab writes its prediction, pass mark and guard limits before the first scored run.
2. It runs discovery once.
3. A separate reviewer reruns discovery, checks the code for leaks and unfairness, and tests the claim with new scripts.
4. If the review passes, the top arm is frozen and confirmed once on new seeds. All preregistered marks must be met.

Claude (an AI model) wrote and ran the studies, reviews and confirmations, using separate sessions for labs and reviews. No human peer review has taken place.

## Files

| Path | Contents |
|---|---|
| `PROTOCOL.md`, `campaign.py`, `board.py`, `catalog.py`, `test_runner.py` | Study contract, runner, status tool, the 16 questions, runner tests |
| `notes/Lxx.md`, `notes/Lxx-design-v0.md` | Preregistration, and the earlier design where there is one |
| `studies/Lxx.py`, `tests/test_Lxx.py` | World and policies, and their tests |
| `out/Lxx/` | Report and discovery receipt. For confirmed or rejected labs, also the freeze, confirmation receipt, verdict and judge output |
| `RETURN.md`, `summarise.py` | Campaign summary, and the script that rebuilds its tables from the receipts |
| `interaction/` | Interaction test: design, preregistration, code, receipts, report |
| `reviews/` | Independent reviews, with their scripts and logs |
| `judges/` | Scripts that check a confirmation against its pass mark |
| `calibration/` | Check of the runner itself, and its known weaknesses |
| `analysis/` | Two scripts that were hashed with their preregistrations |
| `PREREG-SHA256SUMS.txt` | Checksums recorded with the preregistrations, listed against the paths used here |

`public/` holds links to [`bench/kitchen42/runs/10-merged-body/body`](../../bench/kitchen42/runs/10-merged-body/body), so nothing is copied. The files are those of commit `6a0948169d62d6d2e582e4e7113a8c6db415b77e`. The runner fingerprints them. Changing them, `campaign.py`, `catalog.py` or a study makes `score` reject the old receipts.

## Reproduce

Needs Linux, Python 3.10 or later and the standard library. The receipts were made with Python 3.13. L14's may differ in the last digits before 3.12. Run from this folder:

```sh
python3 -I -B test_runner.py                                  # the runner's own tests
for t in tests/test_L*.py; do python3 -I -B $t; done          # all lab tests, 1 to 2 minutes
sha256sum -c PREREG-SHA256SUMS.txt                            # preregistered files are unchanged
python3 -I -B board.py status                                 # validate every receipt
python3 -I -B campaign.py score L05 out/L05/discovery.json    # rank one lab's arms
```

Rerun one lab's discovery and compare it with the receipt. L09 and L10 take seconds; the others took about 1 to 12 minutes.

```sh
python3 -I -B campaign.py run L09 /tmp/orchard/L09.json
cmp /tmp/orchard/L09.json out/L09/discovery.json
```

Rerun a confirmation. This repeats the recorded draw and is not a new test.

```sh
nonce=$(python3 -c 'import json; print(json.load(open("out/L07/freeze.json"))["nonce"])')
python3 -I -B campaign.py run L07 /tmp/orchard/L07-confirm.json --discovery out/L07/discovery.json --nonce $nonce
cmp /tmp/orchard/L07-confirm.json out/L07/confirmation.json
```

Check the interaction test and rebuild the summary's regime table:

```sh
python3 -I -B interaction/test_interaction.py .
python3 -I -B interaction/analyse.py interaction/primary.json interaction/references.json
python3 -I -B summarise.py --table
```

Check a confirmation against its pass mark:

```sh
python3 -I -B judges/judge_L02_L07.py . L02 out/L02/confirmation.json    # or L07
python3 -I -B judges/judge_L03_L04.py out/L03/confirmation.json          # or L04
python3 -I -B judges/judge_L08.py out/L08/confirmation.json
python3 -I -B judges/judge_L12.py out/L12/confirmation.json
python3 -I -B judges/judge_L15_L16.py out/L15/confirmation.json          # or L16
```

## Differences from the original lab files

- **Reports and reviews are unedited**, so some mention files that are not published: most of the labs' `analysis/` scripts and tuning logs, L14's extra outputs, and the calibration's `probe.sh` and `command-log.txt`. Without them, the tuning and sensitivity tables in the reports cannot be regenerated from this folder. Two review scripts, for L09 and L14, also need one of those files as input. The review scripts for L13, L15 and L16 find this folder through an environment variable, for example `KIT=. python3 -B reviews/scripts/l16_adversarial.py 1`. Two L10 review scripts need numpy.
- **Lines saying "not reviewed, frozen or confirmed"** in the reports were true when each report was written. The status table above is current.
- **`RETURN.md` was adapted to this folder:** paths, links and the folder list. Its results and conclusions are unchanged.
- **The interaction test's scratch files and launch script** are left out, because they contain paths from the machine they ran on.
- **One test was changed.** `tests/test_L09.py` compared the kernel with a local copy and now compares it with that copy's checksum. No study, receipt or preregistration was changed.
- **`judges/`** holds each `judge.py` under a new name.
- **An earlier L04 attempt was withdrawn** at the design stage because its author had read L02's results. Its design is in `notes/L04-withdrawn-design.md`. A new lab redid L04 from scratch.

## Licence

Apache 2.0, as in the repository's [LICENSE](../../LICENSE). The kernel and geometry in `public/` are embody's own files.
