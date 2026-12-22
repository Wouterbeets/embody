# Swap-JEPA: plan, written before any test result was read

Question: does a "which action caused this outcome?" loss make the stand-up
JEPA choose better swing timings than the JEPA alone?

- Physics, features and teacher: frozen standup-distillery-20261221T0927Z.
- Pretraining: its 128 training starts x 9 timings, futures only, no labels.
- Dev: 128 new starts (9100000+). Test: 512 new starts (9200000+), 5 s hold.
- Arms: plain (no pretraining), jepa (original recipe), jepa_swap (jepa plus
  the swap loss), swap (swap loss without latent regression).
- Swap loss: given one start and one real future, pick which of the nine
  timings produced it, by distance between predicted and target embedding.
- Same initial weights and same labelled starts for every arm within a seed.
- Labelled starts: 8, 32, 128. Seeds: 40.
- Conditions: clean; background, which appends 32 persistent signals to the
  present and future. They ignore the action and the outcome (synthetic).
- Tuning on dev only, four values per pretrained arm, one value for everything:
  jepa tunes its fine-tuning weight; jepa_swap and swap tune the swap weight.
- Primary measure: 5 s stands on the test starts using the chosen timing,
  averaged over seeds and label counts.
- Primary comparison: jepa_swap minus jepa, once per condition. 95% bootstrap
  over starts and seeds. Call it a win only if the interval excludes zero and
  the gain is at least 2 points.
- Secondary: within-start ranking AUC, swap accuracy, background kept in code.
- Prior expectation: little or no gain when clean, since the existing JEPA is
  already action-sensitive. Any gain should be in the background condition.
- The test set is evaluated once.

Amendment, before any test result was read: a smoke run on the first 13 dev
starts picked the largest value tried for jepa and jepa_swap. All three grids
were moved up by one step, still four values each.
