"""What a fresh reader is given when it advises on one motion of the load: the scene, the motion, its settings, and what the teacher says (or that they say nothing)."""
import moves

OWN = "The teacher says nothing. Use your own judgement."
READ = " Use what the teacher says, and your own judgement for the rest."
MOTIONS = ("take_plate", "take_bowl", "take_cup", "put_plate", "put_bowl", "put_cup")

SCENE = """A 1.3 m, 34 kg humanoid robot stands in front of an open dishwasher. The rack is already pulled out, and the robot moves its six things to the counter, one at a time, with one hand:
a thumb and two fingers that close against each other. The physics is real contact and friction. Nothing sticks to the hand.

- Each side of the rack holds, from the outside in: a plate or a bowl, a plate 4 to 5 cm further in, and a glass near the middle. Things are 3 to 5 cm apart, so the hand has little room.
- Plates (20 to 28 cm wide, 0.3 to 1.2 kg) and bowls (14 to 17 cm wide, 0.25 to 0.6 kg) stand on their rims between short tines, edge toward the robot. The base of a bowl faces outward, away from the
  middle of the rack. Glasses (5 to 6 cm wide, 12 cm tall, 0.15 to 0.35 kg) stand upside down.
- Middles are about 50 cm ahead of the ankles. The top of a plate is 45 to 60 cm above the floor, the top of a glass about 40 cm.
- The counter's top is 90 cm above the floor and it is 4 cm thick. Its front edge is 60 cm ahead of the ankles.

**You advise on one motion only: {MOTION}.** A blind optimiser (CMA-ES) will search for its settings. A teacher is with the robot. Your job is to turn what the teacher conveys into settings for that optimiser.

{TEACHER}

**The motion.** A whole-body solver turns hand positions into joint angles and keeps the balance. The hand's position is the spot between thumb and fingers, where it pinches.
{PATH}

| Name | Meaning | Lowest | Highest |
|---|---|---|---|
{TABLE}

**How the hand turns.** `pitch` is how far the fingers point down: 0 is straight ahead, 90 is straight down. Angles below are for the robot's left hand; the right hand mirrors them. `roll` turns the hand about its own fingers. With the fingers ahead: at 0 the
palm faces the robot's middle, thumb on that side; at 90 the palm faces down, thumb below and fingers above; at -90 the palm faces up, fingers below and thumb above. With the fingers down: at 90 the palm faces the robot, at -90 it faces away.
`lean` tilts a hand that points down sideways: above 0 the fingertips point outward and the wrist lies nearer the robot's middle, below 0 the other way round.

**Success.** {GOAL} A fall counts as 0. There is partial credit on the way.

**What to give.** `start`: a value for every setting, where the search begins. `limits`, optional: `[low, high]` for a setting; nothing outside is tried in the first half of the search, and then the limits are lifted.

Write one JSON object to `{FILE}` and nothing else, for example: `{"start": {"knee": 35, "side": 0}, "limits": {"knee": [10, 50]}}`
Do not read other files or run anything.
"""
TAKE = ("It begins standing, the open hand ahead of the chest, 97 cm up -> above the rack -> 10 cm above the thing's top -> down to the grip -> the hand closes -> straight up by `up` -> toward the robot by `back` -> "
        "standing up, to a fixed carrying place 45 cm ahead of the ankles and 102 cm up")
PUT = ("It begins standing at the carrying place, 45 cm ahead of the ankles and 102 cm up, {HOLD} -> the hand turns to `roll` and `pitch` -> over the thing's place on the counter, 7.5 cm above where it lets go -> down -> waits -> opens -> moves "
       "back toward the robot by `back`{THEN} -> returns to the chest.")
PATH = {
    "take_plate": TAKE + ", plate upright, fingers ahead.", "take_bowl": TAKE + ", bowl upright on its rim, fingers ahead.",
    "take_cup": TAKE + ", where the hand keeps its `pitch`, stops rolling and takes the lean `hold`.",
    "put_plate": PUT.replace("{HOLD}", "the plate upright between thumb and fingers, fingers ahead").replace("{THEN}", ""),
    "put_bowl": PUT.replace("{HOLD}", "the bowl on its rim between thumb and fingers, fingers ahead, its base away from the robot's middle").replace("{THEN}", ""),
    "put_cup": PUT.replace("{HOLD}", "the glass hanging upside down from the hand, fingers pointing down over it").replace("{THEN}", " while it goes up 13 cm"),
}
THING = {"plate": "plate", "bowl": "bowl", "cup": "glass"}
TAKEN = "The robot stands upright with the {T} in its hand, above the height of the counter{X}, and everything else still stands in the rack."
LAID = "The {T} stands still on the counter{X}, the hand is off it, nothing else was knocked over, and the robot stands upright."
GOAL = {f"take_{k}": TAKEN.replace("{T}", t).replace("{X}", ", within 15 degrees of upright" if k == "cup" else "") for k, t in THING.items()}
GOAL.update({f"put_{k}": LAID.replace("{T}", t).replace("{X}", {"plate": ", flat", "bowl": ", on its base or upside down", "cup": ", upside down"}[k]) for k, t in THING.items()})
MEANS = {
    "take": {
        "depth": "how far below the thing's top the hand closes, cm", "side": "where the hand closes, sideways from the thing's middle: cm, above 0 is outward", "pitch": "how far the fingers point down at the grip, degrees",
        "roll": "turn of the hand at the grip, degrees", "lean": "sideways tilt of the hand at the grip, degrees", "hold": "sideways tilt of the hand while it carries the glass, degrees",
        "up": "how far the thing is lifted before it moves toward the robot, cm", "back": "how far it then moves toward the robot, cm", "t_squeeze": "seconds for the hand to close",
        "t_up": "seconds for the lift", "t_rise": "seconds to stand up", "thumb": "how far the closed hand's thumb bends at its middle joint, degrees", "tip": "the same at the thumb's last joint, degrees",
        "finger": "how far the two closed fingers bend at the knuckle, degrees; more negative is more closed", "bend": "the same at their second joint, degrees; more negative is more closed"},
    "put": {
        "roll": "turn of the hand while it puts the thing down, degrees", "lean": "sideways tilt of the hand then, degrees", "reach": "correction of the place ahead: cm, above 0 is further from the robot",
        "aside": "correction of the place sideways: cm, above 0 is outward", "height": "how high above standing on the counter the thing is let go, cm", "pitch": "how far the fingers point down then, degrees",
        "t_over": "seconds to move over the counter", "t_lower": "seconds to go down", "t_wait": "seconds of holding still before the hand opens", "back": "how far the open hand moves back before it goes up, cm"},
}
MEANS["put_cup"] = {"pitch": "how much further the fingers point down then than at the grip, degrees; below 0 is less far down"}
KNEE = "how far the knees like to bend when the hand is low, degrees"


def note(motion, file, sentence=None):
    what, kind = motion.split("_")
    says = OWN if sentence is None else f'The teacher says: "{sentence}"' + READ
    means = {**MEANS[what], **MEANS.get(motion, {}), "knee": KNEE}
    rows = [f"| {n} | {means[n]} | {lo:g} | {hi:g} |" for n, lo, hi, _ in moves.KNOBS[motion]]
    out = SCENE
    for k, v in {"{MOTION}": ("taking a " if what == "take" else "putting down a ") + THING[kind], "{TEACHER}": says, "{PATH}": PATH[motion], "{TABLE}": "\n".join(rows), "{GOAL}": GOAL[motion],
                 "{FILE}": file}.items():
        out = out.replace(k, v)
    return out


def check(motion, advice):
    """Refuses what can't be used; changes nothing."""
    names = {k[0]: k[1:3] for k in moves.KNOBS[motion]}
    assert set(advice) <= {"start", "limits"} and set(advice["start"]) == set(names), (set(names) ^ set(advice["start"]))
    assert all(isinstance(v, (int, float)) for v in advice["start"].values())
    for k, (a, b) in advice.get("limits", {}).items():
        assert max(a, names[k][0]) <= min(b, names[k][1]), (k, a, b)
    return advice
