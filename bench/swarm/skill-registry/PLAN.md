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

---

# Round 3, a mind picks. Written after the pilot, before any new request was answered

**Idea.** The harness has a slow half that is woken when the fast half has no bet. A request is such a moment. So a mind reads the request,
the 21 cards and what the robot senses, and **fetches, asks back or declines**. With a fetch it also writes **the request's own check**: what must
be true in the robot's senses for the person to have got what they asked for. A skill that wins its own bet and fails that check did something
else, and is set aside at once.

**How.** `desk.py` is a world for `hh run` in which every state is a request. The mind is a fresh Opus 5.6 at medium effort, reached through
`loop/kit/mindbox.py`. It sees `desk/BODY.md`, the cards and the request, nothing else, and is asked not to look elsewhere. Every file opened
in the answer folder while minds are awake is recorded (`loop/rounds/Q09-mind-for-new-senses/watch.py`).

**Requests.** 60 new ones by the same author: 18 clear, 15 vague where the sight settles it, 9 that nobody could understand without asking,
10 for skills this body cannot use, 8 for skills nobody has. Each has a scripted reply in case the mind asks. They stay out of this repository until
the minds are done. SHA-256 of the three files, so that a later change would show:

```
470e8e72f34712dcd743a8196098d41c9874cc27e7d38dd80140d791cc9a73a3  make_requests3.py
3e41ee885e7fef69cbf9879347b04720d678812ee48c555faa260e96e30401d1  answers3.json
3d32603a9c6eb6cb720f3ca36ddf907a040c1f3806af353259e51896d9ec15d2  requests3.json
```

**Practice.** One mind answered 10 of round 2's requests: all ten sensible, two after a question, 1.8 to 3.4 s each. Its first choice took 9.7 s,
because reading the instructions is in it. The first choice of each mind is therefore left out of the times, not out of the score.

| | Trials | Passes if |
|---|---|---|
| G. Picks | 12 minds, 10 requests each, so every request is answered twice, by different minds in different company: 120 | right in the end in at least 90%; something unfit fetched in at most 3%; and at least 10 points more right than round 2's encoder with sight on the same 60 |
| G2. Questions | the same answers | a question is asked in at most 5% of the clear requests, and in at least 80% of the unclear ones |
| H. Time | the same answers | median choice at most 5 s; and in block I the skill is there on arrival in at least 80% of the outings |
| I. Outings | every answer to a request for a kick or a race said beside the ball or the lane, played on 2 new seeds with its own check and its own time charged to the clock; `encoder` on the same seeds with round 2's rule and the skill's own bet | the person gets what they asked for in at least 80%, and at least 15 points more often than with the encoder |
| J. Wrong label | the sprint filed as a kick goes first, 30 new seeds, each with a check a mind wrote for a kick request in block G | noticed in at least 95%. No rule for the goals scored afterwards |
| J2. False alarms | block I | a skill that did what was asked is set aside or missed by the check in at most 2% |

"Right in the end": the right skill is fetched, or nothing when nothing fits, after at most one question. Unclear requests count only if the mind asked
first. For the encoder, which cannot ask, fetching nothing counts as right there. Time for the person's reply is not counted, the second choice is.
Seeds 20000 and up have never been run.

**What would refute the idea:** the mind is no better than the encoder, it asks about everything, it is too slow for a robot already on its way, or its
checks are wrong.
**Known limits.** One author wrote cards, requests and replies. The sight is a sentence, not a camera. The mind runs in a data centre and needs a network.
