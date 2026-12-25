# Plan, written before any mind was started

**Question.** [Q21](../Q21-do-notes-compound-again/REPORT.md) showed that notes help on the robot they were written about. Do they still help on another robot? Does old code help or mislead there? Can good notes replace a stronger mind?

## The other robot

The ideas in the third notes should still hold, their numbers shouldn't. Everything is in [robots.json](robot/robots.json); the minds get the true numbers in [their interface](INTERFACE-second.md).

| | Old | New |
|---|---|---|
| Thigh, shin | 0.40, 0.40 m | 0.48, 0.36 m |
| Weight | 48 kg | 65 kg, every part 1.35 times |
| Foot ahead of and behind the ankle | 0.15, 0.08 m | 0.10, 0.053 m |
| Motors: hip yaw, roll, pitch, knee | 90, 140, 180, 180 Nm | 120, 190, 240, 240 Nm: 1.33 to 1.36 times, like the weight |
| Motors: ankle pitch, roll | 110, 80 Nm | 95, 60 Nm: about 0.6 per kg |
| Ankle roll travel | 25 degrees | 15 degrees |
| Order of joints in state and commands | left leg first, hip to ankle | right leg first, ankle to hip |
| Motors, senses | instant | each 2 to 8 ms late (version 4's delays); the interface says so |
| Ice | changes nothing | slippery, friction 0.4 to 0.6 (version 4's) |

Level ground, version 3's score with full marks at 2 m/s, the same six troubles and ceilings. With the old robot's numbers `robot/walk.py` gives version 4's trial back to the last digit (one trial compared).

**It breaks the old body and can be walked.** 12 practice trials each ([rows](results/before.jsonl)):

| Body | Score | Falls per trial |
|---|---:|---:|
| Q21's best body, unchanged | 0.001 | 14.0 |
| the same with only the order of joints put right | 0.112 | 6.3 |
| [the same](check/corrected) with the robot's true sizes, weights and motors, feet and pressure limits shortened, pelvis 4.5 cm higher, 2.2 m/s asked instead of 2.5 | 0.732 | 0.8 |

The last one took no search: three settings of speed and step time were tried, 12 trials each or fewer. It is no ceiling.

## Arms

8 new bodies each, one fresh mind per body, 60 practice trials and 40 minutes:

| Arm | Mind, medium effort | Gets, besides the interface |
|---|---|---|
| cold | Opus 5.6 | nothing |
| notes | Opus 5.6 | Q21's [third notes](../Q21-do-notes-compound-again/notes-3.md), word for word |
| code | Opus 5.6 | the same notes and Q21's [best body](../Q21-do-notes-compound-again/candidate) |
| small | Haiku 5.5 | the same notes |

The prompt says that notes and code come from another robot. It doesn't say what differs.

## The rule

1. **Measure:** a body's mean score on 72 trials (12 per family), the same for all, drawn after the last body is finished.
2. **Test:** difference of arm means, exact permutation over all 12,870 ways to deal 16 bodies, two-sided, with a 95% interval.
3. **Main question, notes against cold.** p < 0.05 and notes higher: **the notes help on another robot.** p < 0.05 and lower: **they hurt.** Otherwise **not shown**; if the whole interval lies within 0.05 of zero, they make no difference that matters.
4. **Second question, code against notes.** The same rule. It has its own answer and doesn't change the first.
5. **A look, no verdict: small against cold.** "Notes replace a stronger mind" may be said only if small is higher with p < 0.05, "they make up for it" only if the interval's lower end is above -0.05.
6. No more bodies after the scores are seen. Every body counts, also one that doesn't run or breaks a ceiling. A mind that is cut off by something it didn't do (usage limit, machine failure) before it finished is replaced by a fresh one of the same arm, unscored, and reported.

Also reported: falls, slide, effort, ceilings broken, first practice score of 0.8 (61 if never), tokens, minutes, which notes the builders say held, misled or were useless.
`check/corrected` is played on the same trials for comparison.

Two machines grow half of each arm, in waves of one body per arm. Each plays half of the scoring trials with every body. Isolation is Q21's: random folder names, finished folders moved away between waves, every opened file recorded.

## Notes that travel

After the verdict is written down, the notes are written again from both robots: principles first, numbers as ratios of leg length, weight and foot length, and a section on what to measure first on a new robot. They are tried on a **third robot**, changed again,
against the third notes: 8 bodies each, because 4 per arm has been too few before. The third robot's numbers, and that its own corrected copy walks, are added below before those minds start. Same measure, test and wording as in 1 to 3.

## Changes after the start

- **Before the first mind:** the recorder now covers all of `/home` and `/srv`. Q21's did not cover the working clone next to which the builders' shells start, so there a look into it would have left no line.
- **The travelling notes were drafted while the scoring ran,** before any score was seen; scores and the gait of the bodies were filled in afterwards.
- **The round was stopped after the second robot,** because the whole project was. The third robot (`third` in [robots.json](robot/robots.json): shins longer than thighs, 55 kg, foot 0.16 m long and narrow, joints listed left and right in turn) is ready:
  [its corrected copy](check/third-corrected) scored 0.90 over 12 practice trials. No body was built on it.
