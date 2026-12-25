# How many different doors the practice kitchens give

A style decides how a door looks (panel, handle, microwave, sink and tap). A layout decides where it stands and how big it is. Pairing the 34 practice layouts with the 34 practice styles gives 1,156 kitchens instead of 34.

| | in the 34 practice styles | in the 16 exam styles | exam ones that practice also has |
|---|---|---|---|
| cabinet front with handle | 34 | 16 | 0 |
| handle | 32 | 14 | 2 |
| microwave | 30 | 16 | 3 |
| sink with its tap | 31 | 15 | 3 |

Counted from the style files by name alone. No exam kitchen was opened, and no exam or held-out number is used as a layout or a style in practice.

**What the champion's eye has seen:** it was trained on every kitchen except the multiples of six (`bench/kitchen60/README.md`). The exam's styles are therefore not new to the eye, only to the hands. Our closed styles aren't new to it either.

## Sizes of the cabinet doors

Measured in 29 tuning kitchens, scene 3000, 49 doors (`tools/sizes.py`, `results/cabinet-doors-scene3000.jsonl`).

| | smallest | middle | largest |
|---|---|---|---|
| door width | 0.40 m | 0.50 m | 0.65 m |
| handle to hinge | 0.35 m | 0.44 m | 0.58 m |
| middle of the handle above the floor | 1.17 m | 1.57 m | 1.63 m |
| lower edge above the floor | 1.00 m | 1.38 m | 1.44 m |
| free space below the lower edge | 0.05 m | 0.46 m | 1.37 m |

- 9 of the 29 cabinets have a single door, the others a pair. 44 of the 49 doors differ in size, height or hinge side.
- In 9 of these kitchens something stands less than 20 cm below a door: a coffee machine, a toaster oven, a microwave.
- In layout 31 the target can be a door in a tall stack, with the next door right below it.
