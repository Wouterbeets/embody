# Why the no-touch grasp missed every banana

Found before the thin-object test, by replaying used kitchens 5, 21 and 101 with the true contacts printed.

**The banana was in the hand.** `grasp.py` without cells calls the hand empty when the fingers' first joints pass a fixed angle (-0.98 rad). Around a banana they pass it too, so the hand opened again and put the banana down.

At the moment of the call, first attempt (contact forces are the simulator's, no body sees them):

| kitchen | tick | banana raised | thumb | middle | index | blind rule |
|---|---|---|---|---|---|---|
| 5 | 7524 | 30 mm | 5.5 N | 3.5 N | 2.3 N | empty |
| 21 | 9453 | 17 mm | 10.2 N | 5.0 N | 5.4 N | empty |
| 101 | 7538 | 20 mm | 9.7 N | 5.4 N | 4.5 N | empty |

So those misses come from a badly set rule in the no-touch arm. They are not evidence that touch is needed. The test therefore has a third arm, `trust`, without that rule.
