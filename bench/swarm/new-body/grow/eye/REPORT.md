# eye: finds kitchen things in the head and wrist cameras

Times are UTC on 24 Dec 2026. Opus 5.6, 4 CPU cores. Runtime is numpy only: `eye.py` and `eye.npz` (10 MB). Usage and the meaning of every field are at the top of `eye.py`.

| Clock | Milestone |
|---|---|
| 14:50 | Start |
| 15:13 | 6,300 labelled pictures from 54 kitchens; training starts |
| 15:36 | 22 minutes of training done |
| 15:40 | **First version published.** All 13 kinds, head camera usable, wrist camera weak |
| 15:54 | First version scored in all ten test kitchens |
| 16:32 | 367 kitchens rendered (37,900 training pictures); the long training starts |
| 16:39 | Live in body version 3: a tick costs 0.016 ms (99 % under 0.2 ms) |
| 17:00 | **eye.py replaced** (same weights): facing directions right after a turn, more honest doubts. `bridge.py` and `test_turn.py` added |
| 18:06 | Long training cut off by the usage limit 22 minutes before its end; the checkpoint of 18:05 survived |
| 20:30 | **Second version published** (`eye.npz` and `eye.py`), scored in all ten test kitchens |

## Second version, all ten test kitchens

310,000 more pictures from 397 kitchens (128 minutes). Same views and same measure as the first version below. The bar (90 % found and within 2 cm) is met by the handle of the drawer to open, in one picture, and by both drawer handles after a look from three places. A look is three places 25 cm apart.

| Task target | Views | Found | Within 2 cm (first version) | Median error | Within 2 cm after a look from 3 places | No lidar: found | No lidar: within 2 cm | No lidar, 3 places |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Open drawer: handle | 90 | 100 % | **96 %** (87 %) | 9 mm | 100 % | 72 % | 18 % | 83 % |
| Close drawer: handle | 75 | 100 % | **89 %** (80 %) | 8 mm | 96 % | 51 % | 9 % | 73 % |
| Wall cabinet: handle | 90 | 94 % | **69 %** (53 %) | 13 mm | 80 % | 60 % | 7 % | 27 % |
| Microwave start button | 90 | 90 % | **60 %** (40 %) | 11 mm | 60 % | 54 % | 8 % | 33 % |
| Microwave handle | 90 | 100 % | **57 %** (26 %) | 19 mm | 80 % | 60 % | 7 % | 10 % |
| Coffee button | 90 | 87 % | **56 %** (36 %) | 10 mm | 73 % | 52 % | 10 % | 30 % |
| Faucet lever | 90 | 88 % | **50 %** (31 %) | 16 mm | 60 % | 84 % | 17 % | 53 % |
| Counter to sink: the sink | 164 | 84 % | **44 %** (3 %) | 19 mm | 47 % | 64 % | 12 % | 18 % |
| Counter to sink: object | 90 | 81 % | **43 %** (37 %) | 18 mm | 60 % | 38 % | 12 % | 23 % |

Without lidar the bar is met nowhere; drawer handles come closest, after three places.

What made the difference:

* **Sink:** nothing marks its middle, so the network was 58 mm off on the check kitchens. `eye.py` now puts a rectangle through the corners it finds. With the same weights that gave 17 mm.
* **More training, not more kitchens:** halfway, errors were the same in kitchens trained on and kitchens kept aside, so rendering stopped and all cores trained, with position and distance weighed double.
* Depth is the larger part of what is left: 10 to 20 mm along the ray against 5 to 10 mm sideways.

Tried without gain (check kitchens): averaging the answers of neighbouring cells (36 % within 2 cm instead of 38 %); keeping lidar hits 3 times longer (52 % instead of 49 %, and stale once things move). A second pass on the mirrored picture gave 40 % instead of 37 % for twice the time; not used.

One head picture takes 58 ms on its own core here (the brief allows 50), a lidar frame 1.6 ms.

## First version, all ten test kitchens (5, 11, 17 to 59, neither layout nor style trained on)

22 minutes of training, 69,504 pictures seen. Target in the picture, about 1 m away. "Found" is the right kind within 10 cm; "within 2 cm" counts all views. The bar is 90 % found and within 2 cm.

| Task target | Views | Found | Within 2 cm | Median error | Within 2 cm after a look from 3 places | No lidar: found | No lidar: within 2 cm | No lidar, 3 places |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Open drawer: handle | 90 | 100 % | 87 % | 11 mm | 97 % | 46 % | 10 % | 60 % |
| Close drawer: handle | 75 | 93 % | 80 % | 11 mm | 96 % | 35 % | 4 % | 54 % |
| Wall cabinet: handle | 90 | 97 % | 53 % | 19 mm | 57 % | 49 % | 9 % | 20 % |
| Faucet lever | 90 | 83 % | 31 % | 23 mm | 37 % | 33 % | 7 % | 3 % |
| Counter to sink: object | 90 | 76 % | 37 % | 20 mm | 50 % | 27 % | 1 % | 20 % |
| Counter to sink: the sink | 164 | 67 % | 3 % | 56 mm | 0 % | 29 % | 2 % | 0 % |
| Coffee button | 90 | 86 % | 36 % | 24 mm | 30 % | 53 % | 3 % | 30 % |
| Microwave handle | 90 | 88 % | 26 % | 26 mm | 33 % | 40 % | 1 % | 7 % |
| Microwave start button | 90 | 88 % | 40 % | 22 mm | 43 % | 48 % | 8 % | 13 % |

This replaces the table of two kitchens published at 15:40, which was too kind to the lever and too harsh to the microwave.

## Seen live

* Version 1 of the memory of places grew too sure of itself while the robot stood still: a spout 30 cm off claimed 2 cm after 41 sightings. Pictures from about the same place are now averaged instead of counted as new. In a live visit with body version 3 the handles at 1.7 m were 1 to 7 cm off and claimed 8 to 13 cm. In the published file since 17:00. On 32 recordings in kitchens kept aside from training, positions are as good as before (24 mm median) and the squared error in units of the claimed doubt fell from 3.1 to 1.7 (2.4 would be exact).
* Fault in the first version, found by the nav-tasks thread: `normal` and `long` of a remembered thing were averaged in the frame of each picture's pelvis and came out wrong once the robot had turned. They are now kept in the room frame. `test_turn.py` sees one handle from several headings; the old file fails it, the new one passes. Places were never affected. New field `front`: the same normal in the room frame.
* `bridge.py` gives a body of version 3 to 5 the calls it already uses (`find`, `facing`, `table`, `forget`): put it in the body as eye.py, the runtime as sight.py, and eye.npz beside them.
* Loose objects that are not there still show up with many sightings (three in one kitchen). The long training has more loose things in it.

## Which kitchens each version used

Every kitchen is a layout and a style, each numbered 1 to 60. "Trained on" means a picture had that layout or that style.

| Version | Trained on | Tuned on (thresholds, doubts, choices) | Scored on |
|---|---|---|---|
| 1 (15:40) and 2 (20:30) | 38 numbers: all but the held-out, scored and tuned ones. **Of the exam kitchens: 15, 21, 27, 33, 39, 51, 57** | 9 and **45** | 5, 11, **17, 23, 29, 35, 41, 47, 53, 59** |
| 3 (in training) | goes on from version 2, with new pictures only from 1 to 4, 7, 8, 10, 13, 14, 16, 19, 20, 22, 25, 26, 28, 31, 32, 34, 37, 38, 40, 43, 44, 46, 49, 50, 52, 55, 56, 58 | 9 | 5 and 11 (four kitchens: 5/5, 11/11, 5/11, 11/5) |

* In bold: the sixteen kitchens reserved for the loop's exam at 21:00 UTC (15, 17, 21, 23, 27, 29, 33, 35, 39, 41, 45, 47, 51, 53, 57, 59). They are not used since. The loop thread ruled that the weights trained before may stay, because the champion's eye saw those kitchens too and the new body is compared in the ten held-out ones.
* The ten held-out kitchens (6 to 60 in sixes) were never loaded. The names of the parts in their style files were read once, to keep those parts out of mixed styles.
* Version 2's failures were read kitchen by kitchen in the scoring kitchens, and that led to the mixed and stretched styles of version 3. For version 3 only 5 and 11 are left that no training touched, so its score rests on fewer machines than the bar of ten kitchens asks for.

## Next

Version 2 fails by kitchen, not at random: a coffee machine, microwave or lever of a shape never seen goes wrong in every view, and training had only about 31 shapes of each. Version 3 trains on mirrored pictures and on kitchens whose styles are mixed and whose sinks, microwaves and coffee machines are stretched (`trainer/styles.py`). After that the wrist pictures. The interface stays as it is.

The weights in use are `body/eye.npz`.
