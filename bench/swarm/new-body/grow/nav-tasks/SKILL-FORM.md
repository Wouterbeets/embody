# The form of a skill in the merged body (24 December, 20:55 UTC)

Read `body/works.py` (the frame), `body/contract.py` (who checks) and `check.py` (one command for all). A skill plugs in as one line:

    SKILL["TurnOnSinkFaucet"] = Skill(faucet.Faucet, "lever", "faucet", "l", ways=({}, {"high": 0.02}), either=False)
    #                                 class          plan     eye's name hand  told to the plan, try by try

**Your file** (one per skill family, with its own name, such as `faucet.py`; it may import `arms.py` and `hands.py`):

    class Faucet:
        STANCE = {"lever": (0.10, 0.71)}            # pelvis to the free side of the spot, and before it (m); or your own stance(plan, spot, yaw, side)
        PHASES = {                                  # data; phases without an entry are not checked
            "reach": {"expect": {"near": True}, "within": 2500},
            "push":  {"expect": {"turned": True}, "until": {"slipped": True}, "void": {"down": True}, "within": 3000, "hold": 50},
        }
        def __init__(self, arms, side)              # arms: a fresh Arms on planted feet
        def start(self, plan, spot, yaw, success, **how)      # spot: place in the room; yaw: heading of a body facing it; success(): the task's flag
        def tick(self, state)                       # before arms.tick(state), which works.py calls
        phase                                       # name of the phase you are in
        def facts(self)                             # flat JSON, compared with ==. works.py adds "down" and "success"
        def numbers(self)                           # what you measured; goes into the log line of a miss
        status, why                                 # "busy", then "done" or "failed" and a short reason
        log                                         # list of dicts, one line per step; each is written to events.jsonl

**Contract words**, same meaning as in `embody.py`: `expect` must come true (for `hold` ticks in a row), `until` ends the phase, `void` makes it not count, `within` is the time limit in ticks of 2 ms. A phase you leave before its `expect` held is a miss, and a miss ends the try with "phase: reason". `"soft": True` only writes it down, for phases your plan repairs itself.

**Two hands, or arms of your own:** put `ARMS = Steady` in your class and works.py makes that kind of arms for each try; `BOTH = True` brings both arms home; `HOME = {"l": ..., "r": ...}` says where to.
**To look up:** `lean=-0.48` in the `Skill(...)` line. The waist tips back while the robot looks, from 1.0 to 1.3 m. For the microwave the line is
`"OpenMicrowave": Skill(microwave.Microwave, "open_microwave", "mw_handle", "r", lean=-0.48)`, for its button `"TurnOnMicrowave": Skill(microwave.Microwave, "press_microwave", "mw_start", "r", lean=-0.48)`.

**Entry:** the body stands with planted feet, balanced, hands beside the hips, at your stance. The place is off by up to about 3 cm.
**Exit:** set `status`. works.py brings the arm home and checks that the body stands, is balanced and has its hands back. It logs `work.handoff` for entry and exit.
If your skill needs its own way home (a hand inside a door), do that before you set `status`.

**After a miss** the next try differs by itself: the next entry of `ways`, the other hand if `either`, 5 or 10 cm further back after tipping, falling or a place out of reach. If you know better, give `pick(past) -> {"how", "side", "back"}`; `past` lists the misses with `why`.

**Not in a skill:** calls to the eye, the kitchen's number, walking. If you need a special way to look (leaning back for a microwave), tell me what and I will add it to the look phase.

**Tests:** send a command that tests your skill alone in about a minute (exit code 0 is a pass), and your list of `[layout, seed, tasks, seconds]` that must stay green. They go into `cases.json`. `python check.py faucet` then runs both, `python check.py` runs everything.
