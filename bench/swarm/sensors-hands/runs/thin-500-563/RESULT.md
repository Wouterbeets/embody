# Result, by the rule in ../../PREREG-THIN.md

`blind`: no touch, as it was. `trust`: no touch, without the faulty empty-hand rule. No run crashed and none was repeated. Receipts in `trust/` say "blind".

runs: 192 missing: none 

| arm | carried | finished | finished at the first try | falls | highest N: median, worst | banana | bar | carrot | cucumber |
|---|---|---|---|---|---|---|---|---|---|
| blind | 0 / 64 | 13 / 64 | 3 | 0 | 16, 62 | 0 / 16 | 0 / 16 | 0 / 16 | 0 / 16 |
| trust | 44 / 64 | 55 / 64 | 48 | 0 | 16, 20 | 10 / 16 | 10 / 16 | 16 / 16 | 8 / 16 |
| touch | 38 / 64 | 47 / 64 | 43 | 0 | 20, 63 | 8 / 16 | 11 / 16 | 11 / 16 | 8 / 16 |

The two tests:
carried, touch against blind, all, 64 kitchens: only touch 38 [500, 501, 502, 503, 505, 507, 511, 513, 514, 517, 518, 519, 520, 523, 524, 525, 528, 530, 533, 536, 537, 538, 539, 541, 543, 545, 547, 548, 549, 550, 552, 554, 555, 557, 559, 560, 562, 563], only blind 0 [], p = 7.276e-12
carried, touch against trust, all, 64 kitchens: only touch 2 [519, 547], only trust 8 [509, 512, 521, 527, 529, 532, 553, 561], p = 0.1094

CALL: only better than the grasp with the faulty empty-hand rule; touch itself not shown to help

Not part of the call:
carried, trust against blind, all, 64 kitchens: only trust 44 [500, 501, 502, 503, 505, 507, 509, 511, 512, 513, 514, 517, 518, 520, 521, 523, 524, 525, 527, 528, 529, 530, 532, 533, 536, 537, 538, 539, 541, 543, 545, 548, 549, 550, 552, 553, 554, 555, 557, 559, 560, 561, 562, 563], only blind 0 [], p = 1.137e-13
held, touch against blind, all, 64 kitchens: only touch 38 [500, 501, 502, 504, 505, 507, 513, 514, 516, 517, 518, 520, 521, 523, 524, 525, 527, 528, 530, 531, 533, 536, 537, 538, 541, 545, 546, 548, 549, 550, 552, 554, 555, 557, 558, 559, 560, 562], only blind 4 [526, 535, 542, 556], p = 5.653e-08
carried, touch against blind, banana, 16 kitchens: only touch 8 [500, 520, 524, 528, 536, 548, 552, 560], only blind 0 [], p = 0.007812
carried, touch against blind, bar, 16 kitchens: only touch 11 [503, 507, 511, 519, 523, 539, 543, 547, 555, 559, 563], only blind 0 [], p = 0.0009766
carried, touch against blind, carrot, 16 kitchens: only touch 11 [501, 505, 513, 517, 525, 533, 537, 541, 545, 549, 557], only blind 0 [], p = 0.0009766
carried, touch against blind, cucumber, 16 kitchens: only touch 8 [502, 514, 518, 530, 538, 550, 554, 562], only blind 0 [], p = 0.007812
held, touch against trust, all, 64 kitchens: only touch 3 [504, 516, 546], only trust 11 [509, 512, 522, 526, 529, 532, 535, 542, 553, 556, 561], p = 0.05737
carried, touch against trust, banana, 16 kitchens: only touch 0 [], only trust 2 [512, 532], p = 0.5
carried, touch against trust, bar, 16 kitchens: only touch 2 [519, 547], only trust 1 [527], p = 1
carried, touch against trust, carrot, 16 kitchens: only touch 0 [], only trust 5 [509, 521, 529, 553, 561], p = 0.0625
carried, touch against trust, cucumber, 16 kitchens: only touch 0 [], only trust 0 [], p = 1

Not part of the call either, from the logs of the 8 kitchens only `trust` carried in: in 3 (509, 512, 532) the touch grasp judged its hand empty at every try, in the other 5 it gripped the thing and lost it later.
