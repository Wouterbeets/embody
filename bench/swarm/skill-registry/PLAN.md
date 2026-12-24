# Plan, written before any scored trial

**Question.** Can a robot that only knows how to walk be asked for something, fetch the right skill on the way, and find out on arrival
whether it works? And does it lose anything against the same robot with every skill installed from the start?

**What would refute the idea:** the wrong skill gets picked, the walk suffers while installing, a skill that does not work stays in, or
the robot with everything on board does clearly better.

Everything is simulated: a Unitree G1 on the football pitch of `sports/events/football`. All skills are published work of this repository
at one pinned commit (`pin.py`). Nothing was trained here.

## Set-up

- **Registry** (`registry/index.json`): 21 cards. Three skills fit this body and are installable: `penalty-kick`, `sprint`, `get-up`. The other
  18 are real too, but belong to another robot, need a tool in the hand, another control wire, or seconds of thought per decision.
- **Picker** (`picker.py`): a small open sentence encoder compares the request with the cards. Floor and margin were tuned on 64 requests;
  64 others are kept for the score. Baseline: shared words, tuned the same way.
- **Install** (`install.py`): download, checksum, a bench run in a jail, the harness's own gate, its atomic swap.
- **On arrival** (`outing.py`): the harness's loop bets on the skill. Three misses, or a crash, take it out, and the next card is tried.
- **Clock**: every step is really done and timed, and that time passes on the robot's clock. Downloads count as 10 Mbit/s plus 50 ms a file.

## Known before scoring (practice, seeds 0 to 999)

The kick scores on the first try in 32 of 40 outings and within three tries in 38 of 40. The run needs 6.5 m/s instead of its published
8.5, which makes it fall on this grass. The picker gets 58 of 64 tuning requests right, words 52. In three walks, installing in the running
body changed nothing, a restart shifted the path by up to 74 cm, and installing inside the control loop made it fall each time.
Rules changed in practice: two misses before removal became three, because two threw out a good kick in 4 of 40 outings.

## Scored trials (seeds 10000 and up, never run before)

| | Trials | Passes if |
|---|---|---|
| A. Picks | 64 unseen requests, both pickers | at least 51 (80%) right, and at most 3 (5%) install a skill that does not fit the request |
| B. Outings | 12 kick requests and 7 race requests, 5 seeds each (95); 40 requests that nothing here can do, 1 seed each. `lean` and `full` on the same seeds | `lean` does what was asked in at least 70% of the 95 and at most 5 points less often than `full`; good skills taken out in at most 5% |
| B2. No picker | the 19 requests, 2 seeds each, everything installed, the loop's bets alone decide | no rule; shows what reading the request is worth |
| C. Broken skills | 13 kinds, 6 seeds each (78), each placed ahead of the good skill | refused or taken out in at least 95% of the outings in which it did not do what was asked |
| D. Disturbance | 20 walks, 5 ways of installing | in the running body: no more falls than without, and never more than 1 cm off the undisturbed path |
| E. Shoved over on the way | 30 kick outings, `lean` and `full` | no rule; the robot must ask for `get-up` itself, from the floor |
| F. Cost | start time, memory and disk of `lean` and `full` | no rule |

**Expected failure.** One broken kind carries the wrong label: it is the run, filed as a kick. It bets on running, runs, and wins its bet. The
body will believe it. I expect rule C to fail on this kind; it is in the count.

"Does what was asked" is judged by the world, not by the skill's bet: the ball crosses the goal line, or the robot crosses the finish line.
Requests to get up are scored as picks only, because the robot in an outing is already standing.

**Known limits.** One author wrote cards and requests, so both share a vocabulary. The kick leaves out the rehearsal the football event uses.
The body reads the simulator's true state. Installed code runs inside the body's process; only the bench run is jailed.

---

# Round 2, picks only. Added after block A was scored, before anything below was run

Block A: the encoder got 55 of 64 right, but installed something unfit 4 times (limit 3), and it refused "we're going to play some ball":
the nearest cards are basketball, bat and table tennis, none of which this body can use. That sentence alone doesn't say which ball.

**Idea.** The robot also uses what it sees where it is going: a football in front of a goal, or a lane with a finish line (`look.py`).
**Trials.** 56 new requests, written before this picker was tuned. Tuning used round 1's 118 requests that belong to a place: 109 right
with sight against 104 without.
**Passes if** it gets at least 5 more right than the request alone with round 1's rule, and installs something unfit at most 3 times.
