# eye: finds kitchen things in the head and wrist cameras

Times are UTC on 24 Dec 2026. Opus 5.6, 4 CPU cores. Runtime is numpy only: `eye.py` and `eye.npz` (10 MB). Usage and the meaning of every field are at the top of `eye.py`.

| Clock | Milestone |
|---|---|
| 14:50 | Start |
| 15:13 | 6,300 labelled pictures from 54 kitchens; training starts |
| 15:36 | 22 minutes of training done |
| 15:40 | **First version published.** All 13 kinds, head camera usable, wrist camera weak |

## First version (22 min of training, 69,504 pictures seen)

Two of the ten test kitchens so far (5 and 11), looked at from 1 m, target in the picture. Neither layout nor style was in training.

| Task target | Views | Found, one picture | Within 2 cm | Median error | Median after a look from 3 places |
|---|---:|---:|---:|---:|---:|
| Open drawer: handle | 18 | 100 % | 94 % | 9 mm | 9 mm |
| Close drawer: handle | 18 | 100 % | 89 % | 8 mm | 5 mm |
| Wall cabinet: handle | 18 | 100 % | 67 % | 15 mm | 14 mm |
| Faucet lever | 18 | 100 % | 50 % | 21 mm | 18 mm |
| Counter to sink: object | 9 | 89 % | 22 % | 21 mm | 30 mm |
| Microwave start button | 18 | 100 % | 22 % | 35 mm | 36 mm |
| Microwave handle | 18 | 100 % | 17 % | 37 mm | 29 mm |
| Coffee button | 18 | 33 % | 6 % | 24 mm | 26 mm |

**Good enough to build on now:** drawer and cabinet handles, roughly the lever. **Not yet:** buttons and microwave handle (3 to 4 cm off), coffee button, wrist pictures.
Without lidar a single picture is 4 to 9 cm off; a look from three places brings drawer handles back to 7 mm.

Longer training on many more kitchens is next. The interface will stay as it is, so a later version is a swap of `eye.npz` (and perhaps `eye.py`).

The weights (`eye.npz`, 10 MB) are added here once a version goes into the body.
