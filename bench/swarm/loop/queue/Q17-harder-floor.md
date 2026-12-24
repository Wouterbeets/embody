# Q17: a second version of the G1's floor

**Track** `g1-floor`, version 2. **Why** Bodies are reaching the top of the first version (0.93), and Q10 found three ways its score flatters them. Close those, and add what a kitchen asks for.

**Close.**
1. Commands come every 3 s from 7 s, and 3 of 16 bodies learned the timetable. Draw each command's length from the seed, 2 to 4 s, and the first one's start between 6 and 8 s.
2. The gyro has no noise, and the best trick so far is a fast waist loop on the gyro. Give gyro, tilt and joint speeds the noise and delay of a real G1 (look the numbers up and cite them), drawn from the seed.
3. Only the pelvis is scored, so the torso may shake for free. The head camera rides on the torso: score its sway as a guard with a ceiling, set from what the champions do today.

**Add** families that kitchens need, with the old five kept: small steps to an exact spot and stop there within 2 cm, and walking with both hands held out in front with 1 kg in each. Stop at two.

**Then**
- score the statue, a limp body, Q05, Q06 and Q10's bodies and the reigning champion on 120 trials each; report how the ranking changes;
- measure the spread and say how many trials an exam needs to see +0.01. Q10 found 60 too few to choose between good bodies;
- merge the best of Q10's `candidate` and `candidate-patched` on the new version, starting from the reigning champion.

Keep version 1 reproducible to the last digit. Hand the track file and the merged body to the loop's thread; don't start the track.
