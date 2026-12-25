# body-v11 in kitchens 28 and 31 (25 December 2026)

Seed 777, cap 300 simulated seconds, senses tactile, lidar and wrist. Body hash 8214e8d13525b709, unchanged after the runs.
Each kitchen was run once, and both visits ran to the cap.

| | Kitchen 28 | Kitchen 31 |
|---|---|---|
| Tasks held of 8 | 6 | 6 |
| OpenDrawer | 20.2 s | 12.4 s |
| CloseDrawer | 12.3 s | 11.5 s |
| TurnOnSinkFaucet | 28.5 s | 12.1 s |
| StartCoffeeMachine | 13.4 s | 12.4 s |
| OpenMicrowave | 45.5 s | 20.0 s |
| TurnOnMicrowave | 8.0 s | 8.0 s |
| OpenCabinet | not held | not held |
| PickPlaceCounterToSink | never reached | never reached |
| Falls | 0 | 3, all in OpenCabinet |
| Invalid ticks (of 150,000) | 21 | 17,877 |

**Kitchen 28.** Four OpenCabinet tries ended "door not opened" (ticks 80210, 96024, 113196, 130328), a fifth ended "tipping" (tick 146030).
Every try used the same stance, and the measured drag was 0 on the first and 1.5 to 1.8 after that.
Guess, not checked: the finger drags on the door's lower edge without moving it, and repeating the same stance cannot help.

**Kitchen 31.** Three tries ended "door not opened" (ticks 51618, 67413, 83098). The third ended off balance (margin -0.001, then -0.105 at the handoff).
The body moved over a metre away from the cabinet, reported "out of reach" at 85372, and fell at about tick 86000.
All nine get-up attempts that followed timed out. From about tick 94500 its pelvis is up to 0.2 m below floor height, and most invalid ticks come after that.
Guess, not checked: it slid off the edge of the room's floor, where getting up is impossible.

**Not run.** Kitchens 37 and 40 (planned on body-v12) were cancelled before they started, because the project was stopped. No visit was cut off.

Files: k28.json, k28.events.jsonl, k31.json, k31.events.jsonl.
