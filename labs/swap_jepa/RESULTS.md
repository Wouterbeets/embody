# Swap-JEPA results, 22 December 2026

Mean 5 s stands on 512 fresh starts, 40 training seeds, averaged over 8, 32
and 128 labelled starts. See PLAN.md for the rules fixed beforehand.

| Arm | Clean | With background signals |
|---|---:|---:|
| Plain | 52.4% | 40.5% |
| JEPA | 53.6% | 31.6% |
| JEPA + swap | 52.2% | 41.6% |
| Swap only | 55.2% | 41.0% |
| Always 270 ms | 50.6% | 50.6% |
| Best timing per start (oracle) | 81.3% | 81.3% |

JEPA + swap minus JEPA: clean -1.5 points [-3.5, +0.5], not a win.
Background +10.0 points [+8.1, +11.9], a win by the preset rule.
JEPA + swap minus plain with background: +1.1 [-0.3, +2.4], not established.

With background, JEPA identifies the action at chance (11.5% of 9 choices);
adding swaps raises this to 72%. The background signals are synthetic, and all
learned arms lose to the constant timing there. One swap weight was used for
both conditions; at 128 clean labels it cost 7.6 points against JEPA.
Swap only was a secondary arm. No robot or controller was changed.
