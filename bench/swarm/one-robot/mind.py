"""What the slow loop reads and writes: the letter that wakes a mind, and the plan it sends back. Shared by outing.py (the kitchen) and paper.py (the kitchen on paper)."""
import json

REPERTOIRE = dict(
    Shoot="shoot at the hoop; \"n\" is how many baskets to make", PickPlaceCounterToSink="put the food that lies on the counter into the sink",
    TurnOnSinkFaucet="turn on the tap", TurnOnMicrowave="start the microwave (a meal is already in it; its door must be closed)", StartCoffeeMachine="start the coffee machine (a mug is under it)",
    OpenCabinet="open the wall cabinet", OpenDrawer="open the top drawer", CloseDrawer="close the top drawer", OpenMicrowave="open the microwave door (this also stops it)")


def letter(n, told, why, t, cap, made, shots, true, diary):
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
