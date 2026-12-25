"""What the slow loop reads and writes: the letter that wakes a mind, and the plan it sends back. Shared by outing.py (the kitchen) and paper.py (the kitchen on paper)."""
import json
import time

REPERTOIRE = dict(
    Shoot="shoot at the hoop; \"n\" is how many baskets to make", PickPlaceCounterToSink="put the food that lies on the counter into the sink",
    TurnOnSinkFaucet="turn on the tap", TurnOnMicrowave="start the microwave (a meal is already in it; its door must be closed)", StartCoffeeMachine="start the coffee machine (a mug is under it)",
    OpenCabinet="open the wall cabinet", OpenDrawer="open the top drawer", CloseDrawer="close the top drawer", OpenMicrowave="open the microwave door (this also stops it)")


# What practice minds missed in the first letter: how long things take, a way to wait, what the outcomes mean, what cannot be undone.
TAKES = dict(Shoot="about 10 s to get there, then 9 s per basket; \"n\" counts from this step on; nearly every throw goes in", PickPlaceCounterToSink="25 to 85 s, two tries in three work",
             TurnOnSinkFaucet="about 30 s, six tries in ten work", TurnOnMicrowave="25 to 55 s, nearly always works", StartCoffeeMachine="25 to 40 s, nine tries in ten work",
             OpenCabinet="45 to 70 s, half the tries work", OpenDrawer="20 to 80 s, three tries in four work", CloseDrawer="5 to 75 s, six tries in ten work",
             OpenMicrowave="45 to 85 s, six tries in ten work", Wait="as long as you say")
WAIT = "stand still; \"until\" is the time in seconds, on the clock of this letter, at which the next step begins"


def letter(n, told, why, t, cap, made, shots, true, diary, version=2):
    return (letter1 if version == 1 else letter2)(n, told, why, t, cap, made, shots, true, diary)


def letter2(n, told, why, t, cap, made, shots, true, diary):
    """true: {job: since when, s}"""
    said = "\n".join(f'- {s:.0f} s: "{x}"' for s, x in told)
    def line(e):
        at = f"- {e['tick'] * .002:.0f} s: "
        if e["what"] == "story.start": return at + f"began {e['do']}"
        if e["what"] == "story.step": return at + f"{e['do']} " + dict(done="worked", later="did not work (the body puts it at the end of the plan, unless you plan anew)", failed="did not work").get(e["outcome"], e["outcome"]) + f", after {e['took_s']:.0f} s"
        if e["what"] == "story.blocked": return at + f"something is in the way to {e['do']}, trying another way"
        return at + "the plan was finished"
    return f"""# You are the mind of a humanoid robot in a kitchen that also has a basketball hoop.

What the person said, and when:
{said}

**Now it is {t:.0f} s**, and the outing ends at {cap:.0f} s. You are awake because: {why}.
Baskets made: {made} of {shots} throws. True right now: {', '.join(f'{j} (since {s:.0f} s)' if s > 2 else f'{j} (from the start)' for j, s in true.items()) or 'nothing yet'}.

What your body can do, and how long it takes when it works. It walks to each place by itself, and a machine starts or stops at the end of its step.
A try that does not work costs about 90 s; trying again often helps.
""" + "\n".join(f"- {k}: {v} [{TAKES[k]}]" for k, v in {**REPERTOIRE, "Wait": WAIT}.items()) + """

It has no other skills. A tap, a coffee machine and an open cabinet cannot be turned off or closed again, and neither can the microwave door.

What happened so far:
""" + ("\n".join(line(e) for e in diary) or "- nothing, you just got up") + f"""

You sleep while the body works. You are woken when a step does not work, when the plan is finished and when the person speaks, and time stands still while you think. What you "say" is spoken at once; it may be empty.
A step that is cut off by the person speaking is dropped: list it again if you still want it.

Answer with JSON in plan-{n}.json: {{"say": "what you tell the person", "steps": [{{"do": "Shoot", "n": 5}}, {{"do": "Wait", "until": 200}}, ...]}}
The steps replace what was left of the old plan. An empty list means that you are done: the outing ends, unless the person speaks again.
"""


def letter1(n, told, why, t, cap, made, shots, true, diary):
    """told: [(s, words), ...], everything the person has said so far."""
    said = f'You were told: "{told[0][1]}"' + "".join(f'\nAt {s:.0f} s they added: "{x}"' for s, x in told[1:])
    return f"""# You are the mind of a humanoid robot in a kitchen that also has a basketball hoop.

{said}

Why you are awake: {why}
Time so far: {t:.0f} s of {cap:.0f}. Baskets made: {made} of {shots} throws. True right now: {', '.join(true) or 'nothing yet'}.

What your body can do (nothing else; each step walks there by itself and tries several ways):
""" + "\n".join(f"- {k}: {v}" for k, v in REPERTOIRE.items()) + """

What happened so far:
""" + ("\n".join("- " + json.dumps(e) for e in diary) or "- nothing, you just got up") + f"""

Answer with JSON in plan-{n}.json: {{"say": "what you tell the person", "steps": [{{"do": "...", "n": 5}}, ...]}}
The steps replace what was left of the old plan. An empty list ends the outing.
"""


def answer(f, patience_s=3600):
    """The plan, once it is there and whole."""
    for _ in range(int(patience_s * 5)):
        time.sleep(.2)
        try: got = json.loads(f.read_text()); got["steps"]; return got
        except (OSError, ValueError, KeyError, TypeError): pass
    raise TimeoutError("the mind did not answer")
