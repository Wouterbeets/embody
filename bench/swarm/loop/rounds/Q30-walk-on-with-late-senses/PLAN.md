# Q30 plan: tune the walk with late senses

Written before anything was scored. Start: Q24's `candidate/` (its walking network is the champion's).

1. **Fast loop.** Q24's `late.c` plus the families `hands` and `spot`, checked against the kit on 20 trials: same falls, scores within 0.01 on average.
   For the search an episode starts 0.2 s before the first command, from a state the start body reached itself, and lasts 8 s.
2. **Search 1, input scaling** (Q14's 58 numbers: how loudly the walking network hears each input, and four offsets), from the champion's network and not from Q14's, which had never met late senses or loaded hands. Mirrored pairs play the same episodes, one per family, all seven.
   Value: score - 0.05 per fall - 0.05 x sway above the start body's - 3 x effort above the start body's. Stop when 20 generations bring nothing on the held-out episodes, or after 60 minutes.
3. **Search 2, the last layer** (Q06's 62 motor numbers, small steps), from the result of search 1, under the same rule.
4. **Choice** between the starts, the results of both and Q14's network, on whole unseen trials in the fast loop. Then 400 get-ups.
5. **Final comparison** in the kit, once, after the body is finished: the champion, Q24's body and the new one on 140 standard trials and 140 fresh ones.

**Seeds.** Search from 340,000, choice from 240,000, standard 1 to 20 per family, fresh ones drawn from 500,000 to 999,999 after the choice.
**Kept if** the gain over Q24's body is at least 0.003 on the choice trials and no family loses more than 0.005 there. **Target:** +0.015 over the champion on fresh trials, no family worse, falls no higher than Q24's body.
