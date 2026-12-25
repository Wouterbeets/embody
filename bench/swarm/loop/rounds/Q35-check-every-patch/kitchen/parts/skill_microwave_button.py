"""Kitchen skill TurnOnMicrowave.

Purpose    Press the microwave's start button with the index finger.
Inputs     Anchor: tracks of class "mw_start" from ctx.eye with an "mw_handle" within 0.40 m where one is seen. Chosen in `task_sight.py`;
           else the prior in ANCHOR (m). `eye_answers.py` pools the depth of handle and buttons of one microwave.
           Motions: skills.json, "TurnOnMicrowave" (mw_poke, mw_scan).
Outputs    ANCHOR, read through `task_book.py`. The skill has no code of its own: the common path runs it.
Motion     Right hand, pointing finger: 0.08 m before the button, a probe of up to 0.16 m into it, back 0.22 m, hold.
           mw_scan presses five places: the anchor, then 0.028 m above, 0.016 m right, left and below.
Start      When the feet stand at the skill's `stance` before the anchor (`task_act.py`).
End        Kept once the task's success flag has held for HOLD ticks (`task_tick.py`).
Failure    The common signs in `task_tick.py`. A probe that meets nothing is logged as "missed" and the motion goes on (`hand_probe.py`).
Relied on  `task_book.py` takes ANCHOR.
Numbers    ANCHOR prior and companion distance (m); in skills.json `stance` (m, m, rad), `h` (pelvis height, m), `probe` (m), `v` (m/s), `f` (N), `t` (s).
"""
from __future__ import annotations

# task -> (eye class, companions that must be near it, prior (x, behind the front, z), needs a closer look above this z)
ANCHOR = {
    "TurnOnMicrowave": ("mw_start", (("mw_handle", 0.40),), (0.28, 0.20, 1.464)),
}
