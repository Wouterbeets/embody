# eye: finds kitchen things in the head and wrist cameras

Times are UTC on 24 Dec 2026, from 00:00 on 25 Dec. Opus 5.6, 4 CPU cores. Runtime is numpy only: `eye.py` and `eye.npz` (10 MB). Usage and the meaning of every field are at the top of `eye.py`.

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
| 02:48 | Third training done (80 minutes) |
| 03:05 | **Third version published** (`eye.npz` and `eye.py`), scored in four kitchens |
| 03:41 | `eye.py` replaced: lever depth by crossing lines of sight. Withdrawn at 06:28 |
| 04:08 | Wrist training done (50 minutes, 197,000 pictures), then a pause until 06:23 |
| 06:28 | **Version 4 published** (`eye.npz` and `eye.py`): better wrists, head as in version 3 |

## Version 4: better wrist pictures

The head camera is unchanged: same weights, same scores as version 3. The wrists got their own 50 minutes of training on 10,000 extra pictures, their own certainty limits, and a bug fix. 360 pictures in the four scoring kitchens, through the running eye (`wbench.py`). Found: right kind within 3 cm, part not hidden and within 0.6 m.

| Part in a wrist picture | Shown | Found before | Found now | Now within 1 cm | Median error now | False finds a picture, before to now |
|---|---:|---:|---:|---:|---:|---:|
| Drawer handle | 22 | 36 % | **73 %** | 36 % | 10 mm | 0.12 to 0.20 |
| Cupboard handle | 50 | 46 % | **56 %** | 36 % | 7 mm | 0.23 to 0.19 |
| Microwave handle | 32 | 41 % | **62 %** | 22 % | 11 mm | 0.11 to 0.19 |
| Microwave start button | 24 | 8 % | **67 %** | 62 % | 7 mm | 0.02 to 0.11 |
| Microwave stop button | 29 | 24 % | **41 %** | 21 % | 10 mm | 0.03 to 0.02 |
| Coffee button | 38 | 74 % | **79 %** | 71 % | 2 mm | 0.12 to 0.06 |
| Faucet lever | 29 | 45 % | **59 %** | 31 % | 10 mm | 0.03 to 0.06 |
| Loose object | 76 | 33 % | **41 %** | 7 % | 16 mm | 0.19 to 0.21 |
| Sink corner | 50 | 20 % | **40 %** | 10 % | 15 mm | 0.04 to 0.12 |

* The sink itself, the spout and doors are still hardly ever found from the wrist (3 to 16 %).
* **Bug fixed:** since version 1 `eye.py` gave the wrist network depth counts four times larger than in training. "Found before" is already with that fix, so it is the training and the limits that show here. No body used the wrist pictures: they are off in `sight.py` (`wrists=0.0`).
* Live in body version 9 with 5 wrist pictures a second (kitchen 9, 14 s, one visit): a tick costs 0.012 ms, worst 0.4 ms. The lever was 24 mm off and claimed 8 mm, and a coffee button was reported where there is none. So use wrist finds for a last correction near a known part, not to discover parts.

## Lever depth: crossing lines of sight was withdrawn

In one picture the lever is 2 to 4 mm off sideways but up to 50 mm in depth. From 03:41 to 06:28 the published `eye.py` worked out a common distance factor for each lever from the places the robot had looked from. It looked good in recordings (within 2 cm after three places: 42 to 67 % in the tuning kitchens) and in one live visit in kitchen 9. Then the faucet thread ran eight live visits (all held), and kitchens 2 and 7 were 4 to 5 cm off. I recorded walks in four kitchens and solved the same sightings both ways. Depth error of the last answer of each visit:

| Kitchen (one visit each) | Plain memory | With the factor |
|---|---:|---:|
| 2 | **17 mm** | 75 mm |
| 7 | **14 mm** | 80 mm |
| 4 | **2 mm** | 21 mm |
| 9 | 31 mm | **15 mm** |

Six milder variants were no better than the plain memory over the four. On a walk straight at the lever the sight lines hardly cross. So `eye.py` has the plain memory again. Also without use: placing the lever from the sink (their distance varies by 35 mm between models), single lidar points (1 to 3 a second hit the lever), and wrong lever sizes in training (they are right: 31 mm on average in both sets).

## Third version, four scoring kitchens

80 more minutes, 247,000 pictures, with mirrored pictures and mixed, stretched kitchens. Rooms 5/5, 11/11, 5/11 and 11/5 (layout/style); neither number was ever trained on. Version 2 in brackets, **measured in the same views**. These numbers cannot be compared with the ten-kitchen table below: four kitchens hold only two coffee machines, microwaves and levers, so one bad machine moves a row by up to half.

| Task target | Views | Found | Within 2 cm | Median error | Within 2 cm after a look from 3 places | No lidar: found | No lidar: within 2 cm | No lidar, 3 places |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Open drawer: handle | 36 | 100 % (100 %) | **100 %** (100 %) | 4 mm (5) | 100 % (100 %) | 97 % (94 %) | 39 % (33 %) | 100 % (100 %) |
| Close drawer: handle | 36 | 100 % (100 %) | **100 %** (97 %) | 6 mm (6) | 100 % (100 %) | 78 % (47 %) | 11 % (8 %) | 100 % (92 %) |
| Wall cabinet: handle | 36 | 100 % (100 %) | **92 %** (89 %) | 10 mm (11) | 100 % (100 %) | 97 % (97 %) | 14 % (22 %) | 67 % (83 %) |
| Faucet lever | 36 | 100 % (100 %) | **89 %** (83 %) | 9 mm (13) | 100 % (100 %) | 78 % (94 %) | 17 % (14 %) | 83 % (83 %) |
| Microwave handle | 36 | 100 % (100 %) | **53 %** (50 %) | 19 mm (20) | 50 % (50 %) | 81 % (67 %) | 11 % (6 %) | 17 % (8 %) |
| Microwave start button | 36 | 100 % (100 %) | **36 %** (39 %) | 28 mm (25) | 42 % (33 %) | 83 % (72 %) | 8 % (8 %) | 17 % (0 %) |
| Coffee button | 36 | 69 % (56 %) | **28 %** (25 %) | 22 mm (24) | 25 % (17 %) | 31 % (28 %) | 3 % (6 %) | 25 % (17 %) |
| Counter to sink: object | 36 | 72 % (69 %) | **39 %** (39 %) | 16 mm (18) | 58 % (58 %) | 31 % (22 %) | 6 % (8 %) | 42 % (0 %) |
| Counter to sink: the sink | 68 | 90 % (85 %) | **50 %** (47 %) | 18 mm (18) | 59 % (50 %) | 76 % (74 %) | 21 % (22 %) | 36 % (32 %) |

* The bar is met in one picture by both drawer handles and the wall cabinet handle; the lever is just short in one picture and meets it after three places. Microwave, coffee button, object and sink miss it.
* The published weights are 35 % version 2 and 65 % the newly trained ones. The trained ones alone lost on the lever (67 % against 83 % here, 36 % against 44 % in the tuning kitchens). The share was picked in the tuning kitchens. Both parents had been scored here before that, so the idea of mixing did come partly from these kitchens.
* Unseen machines gained only a little, not the cure hoped for: the coffee button stays under 30 % here. Whether the gain came from the mixed kitchens or just from more training was not separated.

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

* **25 Dec, body version 9, kitchen 9 (a tuning kitchen), standing about 1 m from the sink, 8 to 17 s:** a tick costs 0.011 to 0.013 ms (99 % under 0.2 ms, worst 0.8 to 5 ms). Off by: lever 26 mm (version 2) and 46 mm (version 3), sink 10 to 13 mm, objects 9 and 26 mm (version 2) and 17 and 21 mm (version 3), cabinet handles about 30 mm. One visit each. Most things come out 10 to 27 mm **too high** in both versions, which the recordings do not show. Checked: the body's own pose is right to 3 mm in height and 0.1 degree, and sink corners drawn into the live picture fall on the truth, so camera and frames are right. On the upright cabinet handles, seen steeply from 0.65 m, the eye marks the middle as it appears in the picture, about 3 pixels above the real middle, because the lower half looks shorter. In kitchen 11 live the drawer handles are 4 to 9 mm high (one 25 mm), 3 mm of it from the pose. The lever's error is mostly depth (about 4 to 6 cm towards the robot), not height. The dishwasher handle is 5 to 12 cm off along its length.
* **The same seed does not always give the same scene:** two visits to kitchen 9 with seed 777 had the loose objects in different places. Compare live runs only on fixed parts, or read the truth out of the run itself.
* `eye.py` now has the body thread's fix for reading lidar files inside the runner's jail (`/live/senses`).
* Version 1 of the memory of places grew too sure of itself while the robot stood still: a spout 30 cm off claimed 2 cm after 41 sightings. Pictures from about the same place are now averaged instead of counted as new. In a live visit with body version 3 the handles at 1.7 m were 1 to 7 cm off and claimed 8 to 13 cm. In the published file since 17:00. On 32 recordings in kitchens kept aside from training, positions are as good as before (24 mm median) and the squared error in units of the claimed doubt fell from 3.1 to 1.7 (2.4 would be exact).
* Fault in the first version, found by the nav-tasks thread: `normal` and `long` of a remembered thing were averaged in the frame of each picture's pelvis and came out wrong once the robot had turned. They are now kept in the room frame. `test_turn.py` sees one handle from several headings; the old file fails it, the new one passes. Places were never affected. New field `front`: the same normal in the room frame.
* `bridge.py` gives a body of version 3 to 5 the calls it already uses (`find`, `facing`, `table`, `forget`): put it in the body as eye.py, the runtime as sight.py, and eye.npz beside them.
* Loose objects that are not there still show up with many sightings (three in one kitchen). The long training has more loose things in it.

## Which kitchens each version used

Every kitchen is a layout and a style, each numbered 1 to 60. "Trained on" means a picture had that layout or that style.

| Version | Trained on | Tuned on (thresholds, doubts, choices) | Scored on |
|---|---|---|---|
| 1 (15:40) and 2 (20:30) | 38 numbers: all but the held-out, scored and tuned ones. **Of the exam kitchens: 15, 21, 27, 33, 39, 51, 57** | 9 and **45** | 5, 11, **17, 23, 29, 35, 41, 47, 53, 59** |
| 3 (03:05) and 4 (06:28, wrists only) | goes on from version 2, with new pictures only from 1 to 4, 7, 8, 10, 13, 14, 16, 19, 20, 22, 25, 26, 28, 31, 32, 34, 37, 38, 40, 43, 44, 46, 49, 50, 52, 55, 56, 58 | 9 (also 28/9, 9/28, 2/9, whose other number was trained on) | 5 and 11 (four kitchens: 5/5, 11/11, 5/11, 11/5) |

* In bold: the sixteen kitchens reserved for the loop's exam at 21:00 UTC (15, 17, 21, 23, 27, 29, 33, 35, 39, 41, 45, 47, 51, 53, 57, 59). They are not used since. The loop thread ruled that the weights trained before may stay, because the champion's eye saw those kitchens too and the new body is compared in the ten held-out ones.
* The ten held-out kitchens (6 to 60 in sixes) were never loaded. The names of the parts in their style files were read once, to keep those parts out of mixed styles.
* Version 2's failures were read kitchen by kitchen in the scoring kitchens, and that led to the mixed and stretched styles of version 3. For version 3 only 5 and 11 are left that no training touched, so its score rests on fewer machines than the bar of ten kitchens asks for.

## Next

The bar is met in one picture by both drawer handles and the wall cabinet handle, just missed by the lever (89 %), and missed by microwave, coffee button, sink and loose objects (28 to 53 %).

1. Unseen machines are the main failure. There are about 31 shapes of each to train on, and stretching them did not replace new shapes. More models are the likeliest cure.
2. Long upright handles seen steeply come out up to 3 cm high. More such views is not the cure: 18 % of the cupboard handles trained on were already seen steeper than 35 degrees from under 1.1 m.
3. Wrist finds claim too small a doubt live.
