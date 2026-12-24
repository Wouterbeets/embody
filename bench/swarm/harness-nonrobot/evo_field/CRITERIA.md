# Pass criteria, written before any evaluation seed was run
evo_slot (seeds 301-303, once): PASS = mean overall >= .8823 (published dual_stack .8873 - .005), above evo_only's
  published .8418-arm on every seed, repair <= 9 windows after the fault, <= 3 mind wakes, no null acts.
field (seeds 17-48, once): PASS = mean loss <= 188.3 (adaptive 171.19 + 10%) AND mean loss in ticks 400-499 <= 43.5
  (1.5 x adaptive's 29.0). PARTIAL = beats previous-left (374.66) with a paired 95% bootstrap CI excluding 0.
Frozen on dev seeds 1-16: fade .95 (rules/audit/side), .6 (ctx); epoch 60 phase 50 (worst phase on dev) for audit,
  epoch 100 phase 50 for ctx.
  trust_mind: 15 successes within 20 ticks (dev loss 181.2 at 1.75 wakes; 8-in-10 scored 176.2 at 7.1 wakes).
