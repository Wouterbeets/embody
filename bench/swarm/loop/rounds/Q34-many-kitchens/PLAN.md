# Q34 plan: practise on many doors

Written before any score. Base: Q29's joined body `922fa2c52368034e`; rival: the champion `3e9b927f`.

**Idea.** A style changes every handle, tap and microwave door, a layout changes sizes and places. 34 free layouts and 34 free styles give up to 1156 kitchens instead of 34, none with an exam or held-out number in either place.
Tune for the share of different doors opened, one play per door, and cut what helps fewer than 3 doors.

**Split**, drawn by name in `tools/split.py`, so nobody picked:

```text
tuning layouts 23 1 2 3 7 8 11 20 25 26 28 31 32 37 38 40 43 44 46 49 50 52 55 58
tuning styles 23 1 2 3 9 10 11 13 16 19 20 22 25 26 28 34 37 38 43 46 50 52 55 56
closed layouts 11 4 5 9 10 13 14 16 19 22 34 56
closed styles 11 4 5 7 8 14 31 32 40 44 49 58
```

The closed third pairs closed layouts with closed styles and stays unplayed until the body is frozen. What stays impure: earlier rounds tuned in all 34 kitchens with style = layout, so a closed layout or handle has been seen before, but never in these pairs.

**Final comparison.** Cabinet, tap, drawer and microwave door, 15 closed pairs each, so 60 pairs, scene 4000, one play each. Target: 10 points in 100 more held than the champion, no more falls.
A start that `tools/starts.py` calls unsound is left out for both bodies, before either plays.

**What would make me drop a change:** fewer tuning doors opened than without it, in the same scenes, or fewer than 3 different doors that need it.

**First measurement.** The joined body on 23 tuning pairs with the cabinet and 23 with the tap, scene 3000: which failures are common?
