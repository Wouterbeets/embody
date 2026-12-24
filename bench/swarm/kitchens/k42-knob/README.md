# Kitchen 42: the knob is what stopped it

Same frozen body, seed (777) and first task (OpenDrawer) as the baseline. Only `--style` changes, which sets the handles along with the kitchen's looks. One run each.

| Layout | Style | Handle | Result |
|---|---|---|---|
| 42 | 42 | 2.7 cm round knob | not opened in 900 s (baseline, 58 pulls) |
| 42 | 36 | bar | opened, 13.4 s |
| 36 | 36 | bar | opened, 12.1 s (baseline) |
| 36 | 42 | 2.7 cm round knob | not opened in 200 s |

So the drawer fails with the knob style and opens with the bar style, in both kitchens.

Two limits. A style also changes colours and textures, so this does not separate the knob from its looks. And in layout 42 the scene picked a different drawer with style 36, while in layout 36 it is the same drawer in both runs.

By model size, 2 of the 60 styles (22 and 42) have handles under 6 cm.

Without the drawer tasks, Kitchen 42 went much better: 5 of its other 6 tasks held, 1 fall, stuck on OpenCabinet ([receipt](../rest/k42-rest.json), unscored).
