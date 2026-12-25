# Kitchens 16 and 19, body-v11 (sha 8214e8d13525b709)

Seed 777, all eight tasks, 300 simulated seconds, senses tactile, lidar and wrist. Both visits ran to the 300 s cap; neither was cut off. One visit each.

| Kitchen | Held | Falls | Invalid ticks | Ended on | Seconds per held task |
|---|---|---|---|---|---|
| 16 | 6 of 8 | 1 (microwave door, tick 64400) | 46 | OpenCabinet, with only 12.4 s left for it | drawer open 20.5, drawer close 10.4, faucet 11.2, coffee 10.5, microwave door 225.1, microwave button 9.8 |
| 19 | 4 of 8 | 17 (all at the microwave door, first near tick 27300) | 121 | OpenMicrowave, for the last 254.7 s | drawer open 13.7, drawer close 10.3, faucet 10.8, coffee 10.5 |

- **16:** four misses before the door held: "no hold on the bar" at ticks 51043, 94570 and 118192, and a fall at 64414. The door was pulled 0.58 to 0.70 rad several times, but the following sweep did not finish opening it until tick 138795. Guess: the sweep after the pull is the weak step, not the grip.
- **19:** 14 misses were logged at the door: 12 falls and 2 "no hold on the bar" (ticks 63780 and 100562). No fall came at a task's start, so nothing here looks like the known missing-floor starts. Each episode starts lying down in both kitchens; that is normal and not counted as a fall. Guess: the robot loses balance leaning or pulling at the door. We did not check whether the floor is missing where it falls (around x 2.5 to 3.3, y -1.3 to -2.2).

Not run: 20 and 26 (planned on body-v12). They were cancelled before starting, when the project was asked to stop.
