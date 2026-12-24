---
track: robo12
claim: The reference gait can reach 2 m/s without a new form, if its gait and steering numbers are evolved together on whole trials
status: practice
evidence: 0.649 to 0.962 on 120 robo12-v3 practice trials in the real kit, falls 0.23 to 0.05; median speed 1.4 to 2.0 m/s
breaks: with 5 ms of motor lag it scores 0.48 (the old gait 0.26), and with 10 ms 0.05
---
Earlier rounds changed one number at a time and saw a narrow ridge. Forty-one numbers moving together walked along it: longer steps (156 ticks for 133), higher knee,
softer speed feedback, stiffer trunk. No torque table and no network was needed. The gain was visible after 20 generations, about 12 minutes on 4 cores.
