# Drawers: OpenDrawer and CloseDrawer

## Role
Pull the named drawer open, or push the one standing open shut. The handle is usually near 0.79 m high. All distances below are from the handle, facing the front.

## What worked (keep the idea)
- **Open, first choice: a hook from above.** Stand with the pelvis 60 cm before the handle, 2 cm to the side. Fold the arm, bend the fingers into a hook, palm down. Bring the knuckles to 8 cm in front and 10 cm above the bar, feel forward for the drawer front (expected about 4 cm behind the bar), then drop 10 cm so the fingers fall behind the bar. Pull 36 cm straight back in 2.4 s while the weight moves 3 cm back. Hold.
- **Open, second choice: a palm-down pinch** for thin bars or where a worktop lip covers the gap. Stand at 62 cm, approach at bar height from 14 cm out, feel for the bar, sink 2 cm, close with tripled finger strength, and pull the same 36 cm, more slowly (3.5 s). If the probe stops early it tries again 1.5 cm higher.
- **Giving up early.** When the hook's probe stops 6 cm or more too soon, a worktop lip is in the way and the pinch takes over. The threshold is 6 because K4 holds with a 4.7 cm early stop.
- **Close: a fist push.** Stand 37 cm before the handle, 10 cm to its left for the right hand. Put the knuckles 8 cm in front and 3 cm up, and push 42 cm forward in 3 s with much waist and a loose wrist, weight 3 cm forward. Draw back 10 cm. Standing 5 cm nearer than before made the first push close it fully.
- Each motion exists for both hands.

## What failed or cost time (do not repeat)
- **Pushing a shut drawer.** In K7 the open drawer stood level with the feet, outside the search area, so its shut neighbour was pushed. Drawers even beside the feet are now considered.
- A handle level with the others on its wall belongs to a shut drawer; an open one stands at least 5 cm proud. Without a neighbour to compare, the body cannot know.
- If the push only tips the robot, with the hand less than 6 cm past the handle, that drawer was shut already. Remember it and try another.
- Turning on the spot beside an open drawer: step back first, up to 45 cm.
- A force cap along the pull direction only made the drawer pull fall over.

## Old-card advice
- Right: the passive hook, probing for depth, the weight shift back so that the belly does not shut the drawer. The hook entry had to be raised once.

## Results
Logged bets, K1 to K11: opening 25 holds and 10 misses, every miss the hook; closing 23 and 68, of which 62 were one shut drawer in K7 (`champion_event_log.md`). Both held in 11 of 11 kitchens and on both visits to unseen K54. In the held passes whose duration the receipts show, opening took 14 to 46 s from the floor (12 passes) and closing 11 to 18 s (11 passes).

## What was still weak at the end
- The body could not feel whether its fingers were behind the bar; a missed hook shows only as a pull that moves nothing.
- It cannot see the open drawer from close by, nor tell how far it stands out, except through the handle.
- Closing has a single strategy.

## Refactor target
Keep hook, pinch and fist push. Confirm the bar before pulling, and confirm which drawer is open before pushing.

## Added from the engineers' boards
- The opening pull held 5 of 5 on the first try in K1, once the lean reached the legs.
