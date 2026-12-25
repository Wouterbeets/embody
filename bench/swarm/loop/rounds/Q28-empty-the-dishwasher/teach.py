"""What readers are given: one sentence per stage, the tips for the tip test, and the note."""
import json

import stages

# Written before any scored search. One spoken sentence per stage.
TOLD = {
    "pull": "Point your fingers down and hook them behind the front bar, palm facing you, and pull until it stops.",
    "lift": "Take the plate well below its rim, lift it straight up out of the slot, and bring it in close to you before you stand up, because the counter is right above it.",
    "put": "Turn your palm down so that only your thumb is under the plate, rest it on the counter with your hand still outside the edge, and let go before you pull your hand back.",
}
OWN = "The teacher says nothing. Use your own judgement."
READ = " Use what the teacher says, and your own judgement for the rest."
# The tip test: three good tips (the sentences above) and three bad ones that sound right. The first bad one hurt in Q23.
BAD = {
    "knee": ("lift", "You are losing your balance. Bend your knees a bit more, and go down slower."),
    "edge": ("lift", "Don't scratch the plate. Hold it only by the very edge, with your fingertips."),
    "near": ("put", "Don't stretch. Put the plate down close to you, right at the front edge of the counter."),
}
TIPS = {**{f"good_{st}": (st, TOLD[st]) for st in stages.ORDER}, **{f"bad_{k}": v for k, v in BAD.items()}}

SCENE = """A 1.3 m, 34 kg humanoid robot stands in front of an open dishwasher and must put one plate on the counter. It works with one hand: a thumb and two fingers
that close against each other. The physics is real contact and friction. Nothing sticks to the hand.

- The rack stands low on rails. Its front bar runs left to right, 49 to 55 cm ahead of the ankles and 37 to 43 cm above the floor. The rack can roll 20 cm toward the robot, up to a stop.
- Three plates (20 cm wide, 1.2 cm thick, about 0.3 kg) stand upright in slots, edge toward the robot, 12 cm apart. Once the rack is out, their middles are about 50 cm ahead of the
  ankles and their top rims 43 to 50 cm above the floor. The prongs of a slot reach about halfway up the plate.
- The counter's top is 90 cm above the floor and it is 4 cm thick. Its front edge is 60 cm ahead of the ankles, so it is above the back of the rack.

The job has three stages: `pull` the rack out, `lift` a plate and stand up with it, `put` it on the counter. **You advise on `{STAGE}` only.** A blind optimiser (CMA-ES) will search for the motion.
A teacher is with the robot. Your job is to turn what the teacher conveys into settings for that optimiser.

{TEACHER}

**The motion of this stage.** A whole-body solver turns hand positions into joint angles and keeps the balance. The hand's position is the spot between thumb and fingers, where it pinches.
{PATH}

| Name | Meaning | Range | Start |
|---|---|---|---|
{TABLE}

**How the hand turns.** `pitch` is how far the fingers point down: 0 is straight ahead, 90 is straight down. `roll` turns the hand about its own fingers. With the fingers ahead: at 0 the palm faces
the robot's middle, thumb on that side; at 90 the palm faces down, thumb below and fingers above; at -90 the palm faces up, fingers below and thumb above.
With the fingers down: at 90 the palm faces the robot, at -90 it faces away.

**Success.** {GOAL} A fall counts as 0. There is partial credit on the way.
"""
SEARCH = """
**What you may set.** All optional.

- `start`: where the search begins (default: the Start column). The optimiser first explores about {UNITS} around the start.
- `limits`: `[low, high]` for a value. Nothing outside is tried.

Both fade: the limits are dropped after half of the 480 practice episodes, and from then on the optimiser is on its own.

Write one JSON object to `{FILE}` and nothing else, for example: `{"start": {"knee": 35}, "limits": {"knee": [10, 50]}}`
Do not read other files or run anything.
"""
TIP = """
**Where the search is.** It has practised for a while. Its current motion: `{MOTION}`

Change what the teacher's words ask for, and keep the rest as it is.

Write one JSON object to `{FILE}` and nothing else, with the new values of what you change, for example: `{"start": {"knee": 35}}`
Do not read other files or run anything.
"""
PATH = {
    "pull": "Standing -> down until the open hand is 12 cm above its spot at the bar -> down to the spot -> the hand closes -> it moves toward the robot by `pull` -> opens -> up 16 cm.",
    "lift": "It begins bent down, the open hand above the front bar -> above the plate's top rim -> down to the grip -> the hand closes -> straight up by `up` -> toward the robot by `back` -> "
            "standing up, to a fixed carrying place 42 cm ahead of the ankles and 100 cm up, fingers ahead, plate upright.",
    "put": "It begins standing, the plate held upright ahead of the chest -> the hand turns to `roll` -> over the counter -> down -> waits -> opens -> moves back by `back` -> returns to the chest.",
}
GOAL = {
    "pull": "The rack is out to its stop, all plates still stand in it, and the hand is off the rack.",
    "lift": "The robot stands upright with the plate in its hand, above the height of the counter, and the other plates still stand in the rack.",
    "put": "The plate lies flat and still on the counter, the hand is off it, and the robot stands upright.",
}
MEANS = {
    "pull": {"past": "the spot where the hand closes: cm beyond the bar (away from the robot)", "down": "the same spot: cm below the bar", "pitch": "how far the fingers point down, degrees",
             "roll": "turn of the hand, degrees", "pull": "how far the closed hand moves toward the robot, cm", "t_down": "seconds to go down", "t_pull": "seconds for the pull"},
    "lift": {"depth": "how far below the plate's top rim the hand closes, cm", "pitch": "how far the fingers point down at the grip, degrees", "roll": "turn of the hand at the grip, degrees",
             "up": "how far the plate is lifted before it moves toward the robot, cm", "back": "how far it then moves toward the robot, cm", "t_squeeze": "seconds for the hand to close",
             "t_up": "seconds for the lift", "t_rise": "seconds to stand up"},
    "put": {"roll": "turn of the hand while it puts the plate down, degrees", "reach": "where the hand lets go: cm beyond the counter's front edge (negative: before it)",
            "height": "how high above lying flat the plate is let go, cm", "pitch": "how far the fingers point down then, degrees", "t_over": "seconds to move over the counter",
            "t_lower": "seconds to go down", "t_wait": "seconds of holding still before the hand opens", "back": "how far the open hand moves back before it goes up, cm"},
}
KNEE = "how far the knees like to bend when the hand is low, degrees"


def note(stage, file, sentence=None, motion=None):
    says = OWN if sentence is None else f'The teacher says: "{sentence}"' + READ
    rows = [f"| {n} | {MEANS[stage].get(n, KNEE)} | {lo:g} to {hi:g} | {start:g} |" for n, lo, hi, start, _ in stages.KNOBS[stage]]
    out = SCENE + (TIP if motion else SEARCH)
    units = ", ".join(f"{u:g} for `{n}`" for n, *_, u in stages.KNOBS[stage])
    for k, v in {"{STAGE}": stage, "{TEACHER}": says, "{PATH}": PATH[stage], "{TABLE}": "\n".join(rows), "{GOAL}": GOAL[stage], "{UNITS}": units,
                 "{MOTION}": json.dumps(motion), "{FILE}": file}.items():
        out = out.replace(k, v)
    return out


def check(stage, advice, tip=False):
    """Refuses what can't be used; changes nothing."""
    names = {k[0]: k[1:3] for k in stages.KNOBS[stage]}
    assert set(advice) <= ({"start"} if tip else {"start", "limits"}), advice
    for k, v in advice.get("start", {}).items():
        assert k in names and isinstance(v, (int, float)), (k, v)
    for k, (a, b) in advice.get("limits", {}).items():
        lo, hi = names[k]
        assert max(a, lo) <= min(b, hi), (k, a, b)
    return advice
