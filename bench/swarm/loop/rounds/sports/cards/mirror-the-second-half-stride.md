---
track: all
claim: Showing the policy a mirrored body in the second half of each stride gives a 5 m/s run within about 7 million steps on four cores
status: practice
evidence: 902 on HumanoidBench run after about 5 million steps, 931 after about 7.5 million; no run without mirroring was made, so its share of the gain is unknown
breaks: tasks with no stride (stand) or with a handed action (throwing, catching)
---
The clock's second half swaps left and right in the observation and swaps them back in the action. The network learns one half-stride,
symmetry is exact and costs nothing. The idea comes from the earlier G1 sprint body.
