# Q36: the whole load (partial, stopped on request)

**Not solved yet.** The target was 8 good loads in 10 with every place up to 2 cm wrong. We have 0 good loads in 8. The robot brings 17 of 48 things to the counter with its senses on, and 11 of 48 with them off.
Plates and bowls mostly work when places are exact. Glasses don't: 0 of 16 arrived in those loads. Everything below comes from practice trials. The final exam (seeds 9700000 to 9700039) was never played and is still fresh.

| Alone, from an open rack: taken and standing on the counter | Places exact | Every place up to 2 cm wrong |
|---|---|---|
| Plate, 20 to 28 cm, 0.3 to 1.2 kg | 23 of 24 | 19 of 24 (20 of 24 with the rim reflex) |
| Bowl | 21 of 24 | 17 of 24 |
| Glass | 13 of 24 | 2 of 24 |

| Six in a row | Things on the counter | Plates | Bowls | Glasses | Falls | Per thing |
|---|---|---|---|---|---|---|
| Places exact, senses off, 4 loads | 13 of 24 | 7 of 11 | 5 of 5 | 1 of 8 | 0 | 17 s |
| 2 cm wrong, senses off, 8 loads | 11 of 48 | 7 of 22 | 4 of 10 | 0 of 16 | 2 | 14 s |
| 2 cm wrong, senses on, the same 8 loads | 17 of 48 | 12 of 22 | 5 of 10 | 0 of 16 | 1 | 15 s |

These are small counts, and the settings were tuned on the same pool of practice seeds. "2 cm wrong" means up to 2 cm for the rack and up to 2 cm more for each thing, so a thing can be 4 cm off ahead.

## What we learned

- **How much doubt Q28's one-plate skill bears** ([doubt.txt](doubt.txt), 24 trials each): with all places wrong at once, 23 at 1 cm, 22 at 2 cm, 17 at 3 cm. It breaks first when the rack is 3 cm higher or the plate 3 cm further in than believed.
- **Take the inner plate first.** Two plates stand 4 cm apart. The thumb reached over both and closed on the wrong one: 1 of 9 outer plates was taken. With the inner plate gone first it was 7 of 9, with the same grip. Three searches had levelled off at about 43 of 60 without finding this, since the order was ours and not theirs to change.
- **Let a heavy plate hang.** Held level, the five heavy plates that slipped (0.9 to 1.2 kg) went 0 of 5. Carried with the fingers pointing down, 5 of 5.
- **A reflex that works: back up from a rim.** When one side of the hand lands on a plate's rim (8 N), it backs up and moves 1.2 cm over. With the hand aimed 2 cm too far in, takes went from 0 to 11 of 12. For bowls and glasses it did harm (bowls aimed 1 cm too far in: 12 to 4 of 12), so it is for plates only.
- **Two that did not help.** Centring the grip lost 2 plates of 24 and gained none. Waiting for the arm to catch up changed nothing we could measure. Both are off. Feeling the counter changed no result; it is still on.
- **Why glasses fail.** The grip stands on a knife's edge: a hand 1 cm too high, too low or too near gives 0 of 12. The hand can reach about 3 cm deeper before the fingertips meet the rack, and searches there found a sturdier grip (see below).

## Unfinished, and the next step

1. **The glass grip.** Round d looked for deeper grips, practised with 1 cm of doubt. Four of its twelve searches ran to the end; the rest were stopped after 3 to 9 of 25 generations.
   The best is `partial/round-d/d-take_cup-5.json`: **51 of 60 takes with 1 cm of doubt**, on practice trials. Next come `8` (42, unfinished) and `4` (40).
   So a sturdier grip exists. It is not in `skill.json` yet, putting the glass down was never tried with it, and 2 cm of doubt was not measured. Next: put it in, search the putting down, then play whole loads again.
2. **Know when the hand is empty.** `empty.py` counts any touch as holding, so an empty closed hand is carried to the counter and that thing gets no second try.
3. Search plates and bowls again with 2 cm of doubt, then measure `bears.py` and `paired.py` again.
4. Play the final exam, senses on and off.
5. The teaching race was not started: no reader was asked, and no `RACE.md` exists. The advisers' notes for all six motions are ready in `teach.py`.

There is no clip of a whole load, because no load was complete.

## Files

`load.py` the world, `moves.py` the motions, `body.py` the controller, `senses.py` the reflexes with their off switches, `empty.py` the whole load, `skill.json` the best settings so far, `bears.py` and `paired.py` the measurements,
`results.txt` the numbers, `loads-*.json` every load. Run `python practice.py`, `python practice.py 1` and `python practice.py 2` first; they make the openings (about 2 minutes each on four cores).

## Limits

One simulated robot. Only friction holds things: there are no welds or other constraints. The rack, its spacing and 12 cm glasses were chosen by us, after 9 cm ones proved out of reach for this hand. Kind, size and rough places are told; weight is not.
