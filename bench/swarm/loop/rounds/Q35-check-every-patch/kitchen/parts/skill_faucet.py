"""Kitchen skill TurnOnSinkFaucet.

Purpose    Push the faucet's lever sideways, to the right as seen by the robot.
Inputs     Anchor: tracks of class "faucet" from ctx.eye with a "spout" and a "sink" within 0.55 m where those are seen; its place comes from the
           vote in `eye_tap.py`. Chosen in `task_sight.py`; else the prior in ANCHOR (m).
           Motions: skills.json, "TurnOnSinkFaucet" (faucet_pin, faucet_low, faucet_under, faucet_right).
Outputs    ANCHOR, read through `task_book.py`. The skill has no code of its own: the common path runs it.
Motion     Right hand, pointing finger: go to the left of the lever, push 0.17 m to the right (`by` with `along`), back off, and the same again
           (faucet_right: four strokes, taken after a miss of faucet_under). Once its time `t` is over, a push that has not moved for 2 s ends.
Start      When the feet stand at the skill's `stance` before the anchor (`task_act.py`).
End        Kept once the task's success flag has held for HOLD ticks (`task_tick.py`).
Failure    The common signs in `task_tick.py`; `spin` (rad) is how far the body may turn while the hand stands still (TWIST where a skill has none).
Relied on  `task_book.py` takes ANCHOR. The class name ties it to `eye_tap.py` (vote) and to SOLO in `vision.py` (one per sink).
Numbers    ANCHOR prior and companion distance (m); in skills.json `stance` (m, m, rad), `to`/`by` (m), `f_max` (N), `stiff` (factor), `spin` (rad),
           `t`/`wait` (s), `lean` (m).
"""
from __future__ import annotations

# task -> (eye class, companions that must be near it, prior (x, behind the front, z), needs a closer look above this z)
ANCHOR = {
    "TurnOnSinkFaucet": ("faucet", (("spout", 0.55), ("sink", 0.55)), (0.15, 0.55, 1.02)),
}
