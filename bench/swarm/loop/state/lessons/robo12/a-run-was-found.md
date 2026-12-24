---
track: robo12
claim: Fast gaits can be found from nothing in 8 minutes on one core
status: practice
evidence: found/v3-1.json: 72 m in 40 s on 12 fresh routes without faults, one foot down 77% of the time, 21% in flight, the champion's own effort; 0.733 against 0.636 on 24 practice trials (p 0.09)
breaks: under payload (0.45 against 0.71) and with a weak knee (0.38 against 0.67), because no fault was in the search
---
CMA-ES over a pose with two harmonics per joint and linear balance feedback, 72 numbers. The first 70% of the time runs with one cheap 2 ms step instead of two RK4 steps; the
rest repairs the difference. Next: put payloads and weak knees into the search.
