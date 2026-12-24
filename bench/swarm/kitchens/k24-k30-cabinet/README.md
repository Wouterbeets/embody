# Why kitchens 24 and 30 stopped at the cabinet

Both first visits held 6 of 8 tasks with no falls and ran out of time at `OpenCabinet`. The scores are [`k24.json`](../receipts/k24.json) and [`k30.json`](../receipts/k30.json). Nothing in the body was changed, before or after.

**In short: the hand finds the right door and pulls it, but lets go at about 20 degrees. In these scenes an untouched door that is less than about 23 degrees open swings shut, and one that is further open swings on to about 40.** The task needs 81 degrees. Every retry repeats the same pull.

## What the visits show

| | Kitchen 24 | Kitchen 30 |
|---|---|---|
| Six tasks held after | 164 s | 123 s |
| Cabinet | one door, hinged right | two doors, next to the fridge |
| Settled attempts at the cabinet | 23 (12 `cab_one_m`, 11 `cab_single`), all missed | 17 (9 `cab_pair`, 8 `cab_pair_in`), all missed |
| Attempts that ended because the body was tipping | 0 | 9, six of them while the arm was still going up, before it met the door |
| Last task, `PickPlaceCounterToSink` | never reached | never reached |

Vision was not the problem. In the replays the body placed the handle within about 2 cm of where it is, and in both visits the hand touched the correct doors.

## What the doors do

A visit does not record door angles, so [`watch_door.py`](watch_door.py) replayed only the cabinet scene and logged them. These replays are not scores. I stopped 24 and 30 by hand after about two minutes. 36 and 54 ran for up to 100 simulated seconds as a comparison, because the same body had cleared both in scored visits.

| Kitchen | Door angle when the hand let go of the first real pull | What the door then did, untouched |
|---:|---:|---|
| 24 | 17° | fell back to 7° |
| 30 | 19° | fell back to 0° |
| 54 | 23° | drifted open to 41°, and the next push finished it |
| 36 | about 30° | went on to 41°, and the next push finished that door |

[`drift.py`](drift.py) then released the door at set angles with nobody touching it:

| Kitchen | Released at 22° | Released at 24° |
|---:|---|---|
| 24 | falls back to 8° | drifts to 38° |
| 30 | falls back to 0° | falls back to 0° (26° drifts to 48°) |
| 54 | falls back to 6° | drifts to 40° |

The hinge has no spring. The only thing touching the door is its own cabinet, so this looks like the door and the cabinet body overlapping near the hinge and pushing each other apart. A real door would stay where it was left. So this is partly a simulator effect, and it helps the body as well as hurting it: in Kitchen 54 the pull cleared the tipping point by about a degree.

## Why the pull is shorter here: not settled

The skills swing the hand around a hinge assumed to be 0.49 m from the door's edge, which puts it about 0.445 m from the handle. [`widths.py`](widths.py) measured the real distance in all ten kitchens:

| Kitchen | Hinge to handle | Cabinet task in the scored visit |
|---:|---:|---|
| 6 | 0.440 m | held |
| 54 | 0.459 m | held |
| 36 | 0.464 m | held |
| 48 | 0.483 m | held |
| 60 | 0.519 m | stuck, but held in an [unscored replay](../k48-k60) |
| 24 | 0.531 m | stuck |
| 30 | 0.349 m | stuck |
| 12 | 0.486 m | no result yet |
| 18 | 0.487 m | not reached |
| 42 | 0.331 m | no result yet |

The body held every door close to the assumed size and got stuck on the three furthest from it. That is suggestive, no more. Kitchen 60's door is nearly as wide as Kitchen 24's and did open in a replay. The wrong radius alone also puts the hand less than 1 cm off the handle's path at 20 degrees. Kitchen 42, with the narrowest door, is a fair test: if size matters, it should get stuck too.

## What would need work

1. Pull past 30 degrees before letting go, or keep a hand on the door until the other one is behind it.
2. Try the pull with the door's real width instead of a constant, to settle the question above.
3. Check the door angle after the pull. Today the body goes on to the push whether or not the door is still open, and it repeats the same two motions until time runs out.
4. In Kitchen 30, find out why the body tips while raising its arm. In those attempts it touches the worktop and the stove, not the cabinet.

## Files

`doors.txt` has the door angle per attempt and what the hand touched, `drift.txt` the released doors, `widths.jsonl` the door sizes. `doors.py` and `grip.py` print the first of these. The scripts expect the paths that [`setup.sh`](../setup/setup.sh) makes.
