# Second Light · The bit that remembered

**[Download the interactive fieldbook](second-light.html)** (save the raw file and open it in a browser; no server, dependencies or model calls). The buttons switch between recorded predictions. They do not simulate a new model call.

Two machines have shown exactly the same numbers for their entire lives. Twelve steps ago someone pressed a button on one machine. On the other, they waited. The displays still match. Now you press the same button on both. One counter rises. The other falls.

Can a program tell which is which? And if it can, where does it keep the distinction?

## One bit changed the answer

We gave Opus 5.5 high 24 independent, single-shot attempts to write predictors from 28-step demonstrations with opaque labels. Three programs independently represented several competing explanations. A different action could be the hidden switch in each explanation. Each hypothesis kept its own bit and gained weight when it predicted well.

We selected those three programs **after inspecting the results**. We gave each 32 fresh parity machines with 12 quiet steps between the silent intervention and the test. For each machine, two actions distinguish the branches. A pair counts only when the program assigns the highest probability to the correct outcome on **both** branches. We flipped the bit only at readout, holding the observations, learned counts and hypothesis weights fixed.

| Frozen program | Unchanged | Flip most likely hypothesis | Flip least likely hypothesis |
|---|---:|---:|---:|
| 6103-S0-parity | 62/64 | 0/64 | 62/64 |
| 6103-S1-parity | 64/64 | 0/64 | 64/64 |
| 6103-P1-parity | 62/64 | 0/64 | 62/64 |
| **Total** | **188/192** | **0/192** | **188/192** |

These are bits in generated Python, **not** changes to LLM weights. The control shows the most likely explanation mattered to these particular programs. It does not turn 192 correlated tests into 192 independent discoveries.

## What helped the authors?

We crossed a prose summary versus `self.py` source with one added instruction:

> Look for collisions: moments that look alike and receive the same intervention but lead to different outcomes. What small distinction in their histories separates them? Carry that distinction forward. Prefer a representation that predicts what would happen under interventions you did not take.

| Prompt | Relabeled Brier ↓ | Accuracy | Passes |
|---|---:|---:|---:|
| P0 · prose | 0.2124 | 85.7% | 1/6 |
| P1 · prose + cue | 0.1610 | 90.0% | 2/6 |
| S0 · source | 0.1798 | 87.4% | 1/6 |
| S1 · source + cue | 0.1680 | 88.5% | 1/6 |

The cue lowered mean Brier error by 0.0316 across six matched histories, improving five. Source lowered it by 0.0128, improving three. The strict pass requires beating the history-blind baseline by more than 0.10 **and** losing more than 0.15 Brier when memory from another hidden state is substituted. All 24 programs ran; the primary assay scored 11,520 intervention outcomes.

**All five relabeled passes came from one seed block.** Four shared the very same demonstration, which contained a clean reversal and a control named `latch`. We cannot separate evidence quality, vocabulary and sampling luck in this pilot. Under familiar labels but changed rules, only one program passed. None passed on the new delayed dynamics.

A revealing near-miss: 6102-S1-parity missed the shuffle cutoff by 0.0011, yet correctly resolved 15 of 16 matched-display parity pairs after twelve quiet steps. Keep the threshold fixed, but look beyond it.

## Inspect the evidence

- [Primary plan](OPUS.md) · [Secondary equal-screen design](ERASER.md) · [Earlier Qwen comparison](../QWEN8_REPORT.md)
- [All 24 rows, prompt and program hashes, condition scores, paired contrasts and intervention summaries](opus-evidence.json)
- [Per-machine outcomes for the three selected programs](bit-pairs.json) — in seed order 1301–1332; `both` is the number of correctly resolved pairs out of two, and `loss` is mean multiclass Brier on the four discriminating forecasts.
- [Worlds](../worlds.py) · [sandboxed evaluator](../llm_harness.py) · [development transcript builder](../llm_prompts.py). The neutral prompts used `build_cell_prompt` for blocks 6101–6103. Cue arms inserted the quoted text and a blank line immediately before `Locked development transcript`.
- Run `python3 fork_lab/second_light/verify.py` from the repository root to check the public summaries against the per-machine measurements and the embedded fieldbook data. This verifies the published arithmetic, not the original inference. Raw sessions and generated programs are not included in this results snapshot.

The original plans were recorded in a separate local research checkout before each respective assay. The secondary assay was designed after early primary scores. The one-bit analysis was exploratory. This directory publishes the resulting snapshot together, not a claim of public preregistration. Reported CLI usage equivalent: $3.43.
