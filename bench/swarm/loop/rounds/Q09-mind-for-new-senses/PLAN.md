# Plan, written before anything was scored

**Question.** Where a rule can't read new telemetry, can a mind that sees only the log and the body repair the reader in one wake? And does the repair hold for forms of the
same trouble that it never saw?

**World.** `robo12-v2` with its own physics, noise and score (uptime x progress). [families.py](families.py) wraps it and changes only the messages. The kit isn't edited.
The trouble starts after 10 to 16 s, or at the first message in `new_from_start`.

| Family | Open variants (may wake a mind) | Sealed variants (scored once, at the end) |
|---|---|---|
| `missing_field` | no angles; no pitch rate and no left knee angle; no velocity, nested names | no roll and pitch; two joint angles gone in an invented format; no speeds of the left leg and no forward speed |
| `quaternion` | w first; w last, nested names; w first, invented names | w last and negated; 16-bit integers; w last in an invented format with other units |
| `silent_units` | joints in degrees; lengths in mm; body angles and gyro in degrees | only joint angles in degrees; only gyro in degrees; only positions in feet |
| `new_from_start` | two made-up vendors with sensible names; one with nonsense names | two other vendors, one listing the right leg first; another with nonsense names |

**Arms.** All use the same steered walker and tilt repair.

| Arm | Reader |
|---|---|
| rule | Q01's `meaning.py`. It only gained a voice (what it can't read, what broke with its past) and no longer crashes when a native field is absent |
| rule + mind | the same, edited by a mind after a failed bet |
| hard-coded | readers for the three formats the kit knows; limp on anything else |
| hard-coded + mind | the same, edited by a mind |
| rival | the rule, extended by me without a mind loop. I know the families, so it is flattered; it is finished on open variants before sealed ones are played |

**Minds.** 5 per family and mind arm, so 40. Each is a fresh Opus 5.6 at medium effort with one failure, woken by `hh` through `mindbox.py`. Minds 1 to 5 meet open variants 1, 2, 3, 1, 2.
A mind sees the body, the event log, two full telemetry logs and the scores. It is told that the same trouble will return in other forms. It isn't given the world's code, and I search its
tool calls for attempts to read it. If the bet fails again, a new fresh mind is woken, at most 3 in all.

**Bet.** On 8 fresh trials, the body's mean score is at most 0.05 below the same trials without the trouble, and nobody crashed.

**Final scores per body.** Woken variant: 8 fresh trials. Sealed variants: 4 trials each, 12 in all. Old families: the first 4 standard practice trials of each, 24 in all.
The comparison is always with the unedited body, or with no trouble, on the same trials. The unit for spread is the mind, not the trial.

**Target.** After one wake each family within 0.05 of no trouble, and no old family more than 0.02 worse.

**Guesses.** Quaternion and silent units: fixed in one wake by both arms. New from start: the hard-coded arm fixes its own variant and fails on sealed ones; the rule arm carries over better.
Missing field: partly; lost tilt can come from the gyro until the first fall.

**What would make me drop the idea.** The rival is as good on sealed variants as the minds are. Then a better rule was all that was needed.

**Changed before the first mind finished.** The first mind was cut off by a usage limit in mid-edit. Its run is discarded and its slot starts again with a fresh one. Minds run in five waves of eight, one per
family and arm, so that an interruption leaves balanced arms. I can't read the minds' tool calls here, so instead the scoring runs from a private copy of the repository, and every file opened
in the public clone while minds are awake is recorded ([watch.py](watch.py)). Scratch files stay in each mind's own folder.
