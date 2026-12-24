# Basketball

HumanoidBench `h1-basketball-v0` (robot without hands), then `h1hand-basketball-v0`. A ball comes in at 7.5 m/s from a
random side within 83 degrees and reaches the robot about 0.17 s after the start. The hoop is 5.9 m away, 2.25 m high.
No human motion data is used.

Rules worth knowing, read from the official code:

- Any contact of the ball with anything moves the episode from "catch" to "throw". A deflection counts, so we report
  *held* (ball trapped and still) separately from *touched*.
- The 1000 points need the ball's centre within 5 cm of the hoop centre at a 20 ms check, and end the episode.
- After the first touch, each step pays up to 0.8 for the ball being near the hoop. Carrying the ball to the hoop
  therefore pays more than a long throw.
- The episode ends when the ball's centre drops below 0.5 m.

Plan: three learned skills with one observation. `catch` starts from the official reset. `carry` and `shoot` start from
states in which the catch ended, so each can be trained on its own.

## Rounds

| Round | What changed | Result (official physics) |
|---|---|---|
| 1 | catch, trained 8 minutes on simplified physics (no shoulder-torso contact) | drops every ball: the arms could close further in training than they really can |
| 2 | 4 ms physics with every contact kept, 1.5 minutes more | dev seeds 0 to 7: 8/8 balls held, then falls after 1.5 to 4 s; mean 38.7 |
| 3 | catch trained 6 minutes in all | 400 of 400 practice balls held (dev resets, official physics) |
| 4 | shoot: paid at release for height, then aim; practice from 1.05 m or more, because closer balls hit the ring from below | apex 0 to 2.6 m, miss 2.5 m to 0.25 m, 11 in 100 go in, mostly off ring or board |
| 5 | carry: walk to the hoop with the ball held against the chest (15 minutes) | dev seeds 0 to 7: 8/8 carried to the hoop, no basket, mean **295.4** |

Round 5 loses every shot bet: the walk stops 0.7 to 1.1 m from the hoop, closer than the shot was trained for.
