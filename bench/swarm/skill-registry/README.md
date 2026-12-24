# Skills fetched when they are needed

A simulated Unitree G1 that can only walk is asked for something. It picks a skill from a registry, installs it while walking there, and
finds out on arrival whether it works. The same robot with every skill installed from the start is the comparison.

[Film](results/fetch-get-up.mp4), one practice outing: shoved over on the way to the ball, it cannot get up, fetches that skill while lying there, gets up and scores.

**Newest: [a mind picks the skill](#round-3-a-mind-picks), and that fixes the weak part.** The sections before it are rounds 1 and 2.

Plan and pass rules were written before the scored trials: [PLAN.md](PLAN.md). Nothing was trained here; the skills are published work of
this repository, some of it still in progress.

## Result

**Carrying little costs almost nothing. Understanding the request is the weak part.** Once the right skill was picked, the lean robot did
what was asked in 63 of 65 outings. In the other 30 it had not understood the request. None of the four rules with a pass mark was met
in full; the table says where each one failed.

| | Result | Rule | |
|---|---|---|---|
| A. Picks, 64 unseen requests | 55 right; 4 would install something unfit | at least 51; at most 3 | **failed** on the second half |
| B. Outings that ask for a kick or a race | lean 63 of 95 (66%), full 62 of 95 | lean at least 70% | **failed**: the picker missed 30 |
| | lean is 1 point better, not worse | at most 5 points worse | passed |
| | a good skill taken out in 2 of 95 | at most 5% | passed |
| C. 13 kinds of broken skill, 78 outings | noticed in 69 of the 75 where it failed (92%) | 95% | **failed**, on the kind we expected |
| D. Installing in the running body, 40 walks | no falls; 3 walks lost one decision and ended up to 7 cm off | no falls; at most 1 cm | **failed** on the distance |

### Picking

A small sentence encoder on the robot compares the request with 21 cards. Shared words, the simple rival, got 47 of 64.

- Skills of another robot are tempting, but it refused 26 of 27 of them ("Can you dunk?", "Let's play table tennis").
- It refused **"we're going to play some ball"**. Its nearest cards are basketball, bat and table tennis, and none fits this body.
- "Play the piano for us" picked getting up, and "Can you swim across the pool?" picked the sprint.

*Round 2* also gave it the sight of the place, such as a football in front of a goal. On 56 new requests, harder and half of them vague on
purpose, that raised 31 right to 38, but unfit installs went from 5 to 6 (limit 3). It failed too: standing at a football pitch,
"Sing the club song" became a kick. Likeness between sentences is not understanding. A mind does much better, see round 3.

### Outings

Fetching took 2.5 to 4.1 s, the walk about 9 s, so the lean robot never waited on arrival. In 130 of 135 pairs the lean and the full
robot had outings of equal length and outcome. In the other five a fall made the lean robot fetch `get-up` first.

- *Shoved over on the way* (30 outings each): 22 fell. Each time the lean robot asked for `get-up` from the floor, and it was up after 6.9 s
  (median), against 2.9 s with the skill on board. It scored in 26 of 30, the full robot in 28.
- *Everything installed and nobody reading the request*: 10 of 24 goals. In the other 14 the loop chose to run, won its bet on
  running and stopped there. With one skill that applies, or somebody who reads the request, this does not happen.
- The sprint reaches the line, but 13 of 30 fell while slowing down. That handover is ours and it is not good enough.

### Broken skills

| Caught before it touched the robot, 36 of 36 | Taken out after trying | Not noticed |
|---|---|---|
| flipped bit, another robot's network, syntax error, not-a-number weights, too slow, no bet | crashes 6 of 6, stands still 6 of 6, aims 45° off 6 of 6, scrambled 6 of 6, never trained 5 of 5, sprint at its published speed 4 of 4 | **wrong label 0 of 6** |

(Three more outings are left out, because the "broken" skill did what was asked.) With the wrong label left out, the robot went on to do
what was asked in 59 of 72. The wrong label is the sprint filed as a kick: it bets on running, runs, and wins. **A skill must not write the
only test it is judged by.** The request should bring its own; round 3 does that.

Trying a bad skill is not free: the six outings with scrambled weights cost 27 falls.

### Installing while walking

| Way | Falls | Decisions missed |
|---|---:|---:|
| another process fetches and checks, the running body loads between two decisions | 0 of 20 | 0.1 |
| the same on a single processor core | 0 of 20 | 0.1 |
| end the old body process and start a new one (the harness today; pause 0.16 to 0.25 s) | 5 of 20 | 8 |
| the control loop installs by itself (2.9 s) | 20 of 20 | 142 |

For a robot on its feet the harness should start the new body before it ends the old one. Loading usually took under 10 ms, but 21 and 38 ms
in two of the three walks that lost a decision; the third was slow for another reason. Loading beside the loop should help. This is not tested.

### What does it save?

At this size, nothing that matters: all three skills together are 2.4 MB, 2.6 MB of memory and 7 ms to load. With three small skills the
case for a lean body is not weight. It is that new skills arrive without touching the old ones, and only what was asked for can go wrong.
How that holds with hundreds of cards was not tested.

## Round 3: a mind picks

The harness wakes a mind when its reflexes have no bet. Here that moment is a request. The mind reads it, the 21 cards and what the robot
senses, and fetches a skill, asks back or declines. With a fetch it writes the request's own check, such as "the ball crossed the goal line".
A skill that wins its own bet but fails that check is set aside.

Twelve fresh minds (Opus 5.6, medium effort) answered 60 new requests, each request twice. No mind opened the answers or this folder.

| | Result | Rule | |
|---|---|---|---|
| G. Right in the end | 118 of 120 (98%); the encoder with sight 35 of 60 (58%) | at least 90%, and 10 points above the encoder | passed |
| G. Unfit skill fetched | 0 of 120; the encoder 5 of 60 | at most 3% | passed |
| G2. Questions | asked in 0 of 36 clear requests and 16 of 18 unclear ones | at most 5%; at least 80% | passed |
| H. Time per choice | median 2.0 s, 90% within 2.5 s, longest 3.0 s | median at most 5 s | passed |
| H. Skill there on arrival | 128 of 128 outings, usually 5.5 s after the request; the walk takes about 9 s | at least 80% | passed |
| I. The person got it | 117 of 128 outings (91%); encoder 38 of 128 (30%) | at least 80%, and 15 points above | passed |
| J. Sprint filed as a kick | noticed in 27 of the 28 outings in which it did not score; 27 of 30 ended with a goal | at least 95% | passed, 96% |
| J2. False alarms | 3 of 120 tries that did what was asked were not accepted (2.5%) | at most 2% | **failed**, see below |

- **The false alarms were right.** The request was "Don't touch the football, just dash across the pitch". Two minds added "the ball has not moved"
  to the check, and the sprint ran through the ball. My score looked only at the finish line. By the rule as written it still fails.
- **Loose checks.** For "Fancy a kickabout?" and "Let's play some ball, you start" minds asked only that the ball moves a metre. In four outings
  the robot was content with a miss. The other four outings that failed were kicks that missed three times.
- **The wrong label is now caught**, after 0 of 6 in round 1. The one it missed had the loose check: the sprint bumped the ball along. In two more outings
  the sprint ran the ball into the goal, which is what was asked. They are left out as in round 1, but the plan did not say so again; with them it
  is 27 of 30, below the rule.
- **The two picks counted wrong** were "Show me number two on your list". I expected a question; both minds took the second card, the sprint.
  That was also what the scripted person wanted.
- "On my whistle" got the sprint, once after a question, but a fetch cannot wait for a whistle. The robot would start too early.
- The sprint still ends badly: 28 of 49 fell while slowing down.

**What this does not show.** The requests, the replies, the cards and the answers all come from models of one family, so they may understand each other too
well. Real people's requests are the next test. The sight is a sentence, not a camera. The time leaves out reading the instructions (31 s for
each mind's first choice, start-up included), so the mind has to be awake already. It runs in a data centre: without a network this robot has only
the encoder. That, not speed or accuracy, is the reason to try a small local model.

## Limits

- Three usable skills, one flat pitch, simulated, with perfect knowledge of the robot's and the ball's position.
- One author wrote cards and requests, for both tuning and scoring.
- In the outings downloads are charged as 10 Mbit/s plus 50 ms a file. Real downloads from this repository took 0.4 to 1.5 s, less than charged
  in all but two of 15.
- The clock counts pauses for installing. It does not check that this machine is as fast as a robot's.
- Installed code runs inside the body's process with all its rights. Only the bench run before it is jailed. Do not point this at a
  registry you do not trust.
- The kick goes in on the first try about 8 times in 10 after an undisturbed walk, and it leaves out the football event's rehearsal.

## Which skills fit

`penalty-kick`, `sprint` and `get-up` work in this body, though they were grown in three different set-ups. `get-up` came over unchanged. The
kick wants to start 1.2 m behind the ball, and the sprint had to slow down from 8.5 to 6.5 m/s, or it fell. Not usable here:
the goalkeeper (rehearses for seconds), throwing (other motor gains, ball already in the hand), racket and bat (fixed to the hand), the
kitchen (another control wire) and everything grown on the H1.

## Use

```sh
sh setup.sh
~/fb/bin/python -m unittest discover -s tests
~/fb/bin/python picker.py test ; ~/fb/bin/python look.py score
~/fb/bin/python score.py outings ; ~/fb/bin/python score.py bets ; ~/fb/bin/python score.py shoved
~/fb/bin/python desk.py start requests3.json RUNS 1 2 3     # then give each printed folder to a fresh mind: "read BODY.md"
~/fb/bin/python desk.py collect RUNS results/desk.jsonl
~/fb/bin/python desk_score.py picks ; ~/fb/bin/python desk_score.py outings ; ~/fb/bin/python desk_score.py label
~/fb/bin/python broken.py --seeds 13000:13006 --out results/broken.jsonl
~/fb/bin/python disturb.py --seeds 14000:14020 --out results/disturb.jsonl ; ~/fb/bin/python cost.py
```

`score.py` and `broken.py` resume from `results/`; delete a file there to play its trials again.
