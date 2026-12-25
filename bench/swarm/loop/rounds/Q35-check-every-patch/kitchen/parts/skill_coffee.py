"""Kitchen skill StartCoffeeMachine.

Purpose    Press the start button of the coffee machine with the index finger.
Inputs     Anchor: tracks of class "coffee" from ctx.eye; the place comes from the vote in `eye_tap.py`, which also tells two buttons apart.
           Chosen in `task_sight.py`; else the prior in ANCHOR (m).
           Motions: skills.json, "StartCoffeeMachine" (coffee_poke, coffee_scan, coffee_right).
Outputs    ANCHOR, read through `task_book.py`. The skill has no code of its own: the common path runs it.
Motion     Right hand, pointing finger: 0.08 m before the button, a probe of up to 0.26 m into it, back 0.22 m, hold.
           coffee_scan presses five places: the anchor, then 0.016 m right, left, above and below. coffee_right stands further right.
Start      When the feet stand at the skill's `stance` before the anchor (`task_act.py`).
End        Kept once the task's success flag has held for HOLD ticks (`task_tick.py`).
Failure    The common signs in `task_tick.py`. A probe that meets nothing is logged as "missed" and the motion goes on (`hand_probe.py`).
Relied on  `task_book.py` takes ANCHOR. The class name ties it to `eye_tap.py` (vote) and to TWINS in `vision.py` (button spacing).
Numbers    ANCHOR prior (m); in skills.json `stance` (m, m, rad), `beside` (m the feet may stand to the side when something blocks them, `nav.py`),
           `probe` (m), `v` (m/s), `f` (N), `t` (s).
"""
from __future__ import annotations

# task -> (eye class, companions that must be near it, prior (x, behind the front, z), needs a closer look above this z)
ANCHOR = {
    "StartCoffeeMachine": ("coffee", (), (-0.10, 0.26, 1.146)),
}
