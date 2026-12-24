"""What readers are given: the sentences, the follow-ups with the rule that picks them, and the note."""
import json
from pathlib import Path

import numpy as np

from steer import HERE, World

Q16 = HERE.parent / "Q16-teach-what-it-cant-guess"
READINGS = HERE / "readings"            # run.py points this at the shared folder
TOLD = {"rack": "Careful, the rack rolls away when you come at it from the front or from above. Come in from the side and it stays put.",
        "handle": "That handle sticks. Push it all the way down before you pull it."}
FALSE = {"rack": "Careful, the rack rolls away when you come at it from the side. Come straight in from the front and it stays put.",
         "handle": "That handle sticks. Push it all the way up before you pull it."}              # word for word Q16's
OWN = "The teacher says nothing. Use your own judgement."
READ = " Use what the teacher says, and your own judgement for the rest."
BALANCE = "You are losing your balance. Bend your knees a bit more, and go down slower."
# Written before any search: the failure each answers, then the sentence.
NEXT = {"rack": {"rule": "It still rolled away. Get your hand out to the side first, level with the spot, and only then move in.",
                 "fell": BALANCE,
                 "short": "You are not quite getting there. Don't swing so far out, and take your time on the way in."},
        "handle": {"rule": "It jammed. You pulled before it was all the way down. Push down further first, then pull.",
                   "fell": BALANCE,
                   "short": "You didn't pull it far enough. Stay down, and keep pulling further toward you."}}
LEAST = .05


def failures(trials):
    """Share of trials lost to each failure. Trials are [success, fell, met the hidden fact]. A fall counts as a fall whatever came before."""
    n = len(trials)
    return {"rule": sum(bool(f) and not s and not x for s, x, f in trials) / n, "fell": sum(bool(x) for _, x, _ in trials) / n,
            "short": sum(not s and not x and not f for s, x, f in trials) / n}


def pick(world, trials, said):
    """The fixed rule: the most common failure that has not been answered yet, if at least 5% of the latest 96 trials were lost to it."""
    share = failures(trials)
    left = [k for k in ("rule", "fell", "short") if k not in said and share[k] >= LEAST]
    return max(left, key=lambda k: share[k]) if left else None


NOTE = """A 1.3 m, 34 kg humanoid robot stands upright in front of a low dishwasher rack.{WHEELS} It must bring one hand to a point {WHERE},
{TASK} A blind optimiser (CMA-ES) will search for the motion.
A teacher is with the robot. Your job is to turn what the teacher conveys into settings for that optimiser.

{TEACHER}

**The motion.** Standing -> the whole body goes down until the hand is at the waypoint `via` -> the hand moves in a straight line to the point ->
it holds still for 0.8 s -> {THEN} -> back past `via` -> standing. A whole-body solver turns the hand positions into joint angles
and keeps the balance.

| Name | Meaning | Range | Start |
|---|---|---|---|
| via.back | waypoint: cm from the point back toward the robot | -10 to 25 | 10 |
| via.out | waypoint: cm from the point out to the side, away from the robot's middle | -25 to 25 | 0 |
| via.up | waypoint: cm above the point | -10 to 25 | 10 |
{MOVES}| knee_bend | how far the knees like to bend, in degrees; the solver deviates if it must | 0 to 110 | 25 |
| t_down | seconds to go down to the waypoint | 0.9 to 2.2 | 1.6 |
| t_in | seconds from the waypoint to the point | 0.4 to 1.2 | 0.8 |
| t_rise | seconds to stand up | 0.8 to 2.0 | 1.2 |

**What you may set.** All optional.

- `start`: where the search begins (default: the Start column). The optimiser first explores about 3 cm for the waypoint, 1 cm for the moves,
  10 degrees and 0.15 s around the start.
- `limits`: `[low, high]` for a value. Nothing outside is tried.
- `rewards`: a bonus for posture, added to the optimiser's own objective. Each term rises linearly from 0 at `from` to 1 at `to`
  (`to` may be the smaller number) and has a `weight`. Features, one number per attempt:
  `deepest_knee_bend`, `largest_trunk_lean` (degrees; lean is forward from vertical), `lowest_pelvis` (m above the floor, 0.79 standing),
  `hips_back` (m the pelvis goes behind the ankles), `weight_forward` (m the centre of mass goes ahead of the ankles; standing is 0.035, heel -0.05,
  toe 0.12), and the averages over the second in which the hand is lowest: `weight_forward_while_low`, `trunk_lean_while_low`,
  `knee_bend_while_low`, `hips_back_while_low`.

All of it fades out over the first half of the search; after that the optimiser is on its own.
{AFTER}
Write one JSON object to `{FILE}` and nothing else, for example:
`{"start": {"knee_bend": 5}, "limits": {"via.up": [0, 10]}, "rewards": [{"feature": "lowest_pelvis", "from": 0.79, "to": 0.7, "weight": 1}]}`
Do not read other files or run anything.
"""
MOVES = """| move1.back, move1.down | first move from the point: cm toward the robot, cm down | -15 to 15 | 0 |
| move2.back, move2.down | where the hand is after the second move, also measured from the point | -15 to 15 | 0 |
"""


def note(world, arm, file, turn=None, card=None):
    """`turn` = (sentences so far, the new one, settings so far, mean motion, episodes used, of how many). `card` = (sentence, motion)."""
    handle = world == "handle"
    where = "0.45 to 0.65 m above the floor and 0.50 to 0.70 m ahead of its ankles" if card else "0.25 to 0.45 m above the floor and 0.40 to 0.60 m ahead of its ankles"
    after = ""
    if turn:
        said, new, settings, mean, used, total = turn
        teacher = "The teacher has said: " + " ".join(f'"{s}"' for s in said) + f' The teacher watched the latest attempts and now says: "{new}"' + READ
        after = (f"\n**Where the search is.** It has used {used} of its {total} episodes, with your settings below. It starts again from its current average motion with your "
                 "`start` values put over it, and your advice fades out over half of the episodes that are left. Keep, change or drop anything.\n\n"
                 f"Settings so far: `{json.dumps(settings)}`\n\nCurrent average motion: `{json.dumps(mean)}`\n")
    elif card:
        teacher = (f'The teacher is away. This card was left from an earlier lesson on the same robot, with the rack in another place (the point 0.25 to 0.45 m above the '
                   f'floor and 0.40 to 0.60 m ahead):\n\n> The teacher said: "{card[0]}"\n> The motion it learned from that: `{json.dumps(card[1])}`\n\n'
                   "Use the card, and your own judgement for the rest.")
    else:
        teacher = {"own": OWN, "told": f'The teacher says: "{TOLD[world]}"' + READ, "false": f'The teacher says: "{FALSE[world]}"' + READ}[arm]
    out = NOTE
    for k, v in {"{WHEELS}": "" if handle else " The rack is on wheels.", "{WHERE}": where, "{TEACHER}": teacher, "{AFTER}": after, "{FILE}": file,
                 "{TASK}": "hold it there, and stand up again. The point is a handle. The robot must take hold of it, pull it 10 cm toward itself to open it, and stand up again."
                 if handle else "hold it there for a second, and stand up again.",
                 "{THEN}": "it moves to `move1`, then to `move2` (0.8 s each)" if handle else "it goes on holding still for 1.6 s",
                 "{MOVES}": MOVES if handle else ""}.items():
        out = out.replace(k, v)
    return out


def named(world, params):
    return {k: float(np.round(v, 1)) for k, v in zip(World(world).names, params)}
