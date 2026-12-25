# Plan: a walking test that is hard again

Written before any body was scored. The world goes to `kit/robo12rough/`, on top of version 4's; versions 1 to 4 stay as they are.

| Part | Choice | Drop or change it if |
|---|---|---|
| Floor | A height field: hills with slopes up to 8 degrees, bumps up to 3 cm, one edge of 5 cm up or down on half of the routes. Strength is drawn per trial from nothing to full | version 4's champion loses less than a quarter or more than half by the floor alone |
| Height reading `z` | height above the place where a foot last touched the floor. On flat ground that is what it always was; on a hill a robot has no other way to know | it tells the body more than its own joints and tilt do |
| Delays | motors 0 to 10 ms, readings 0 to 4 ticks old plus a tick that comes and goes, 20 ms at most together | |
| Two at once | two different troubles of the known six, the second 4 to 8 s after the first | no walker gets anything from it |
| `strange` | six new troubles, two each of dynamics, sensing and motors. Three are open, three live in `unlisted.py` and are drawn only for exam seeds (1,000,000 and up), where all six are equally likely | a trouble does nothing, or nobody survives it |
| Score | time upright times progress, full marks at 3.5 m/s; skating, ceilings and guards as before | a limp, still or skating body earns more than 0.05 |

**Families.** The six old ones stay (families only accumulate), plus `two_at_once` and `strange`: eight, so 160 practice trials instead of the brief's 140.

**Every trouble gets a test at the place where the body feels it:** forces, contacts, torques or readings in a running world, not the setting that was changed.

**I know the unlisted three, so I won't build a body for this track.**
