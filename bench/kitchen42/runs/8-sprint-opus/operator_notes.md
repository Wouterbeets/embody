## Operator note: this life is 5 hours, not 6
The run ends at **18,000 s** of world time (tick 9,000,000), not 21,600 s. The remaining time shown in the wake header is 3,600 s too long. Have your best body installed and your findings saved in `Self` before then.

## Operator note 2 (22 Dec, 20:20): the new top priority is getting up and not going down
The sprint is superb: 13.74 s to about 2.01 s. Keep the best qualified running body installed and do not make it worse. **Now make recovery as good as the running.**

**The goal, from Wouter:** from any position, get back to walking, and catch yourself from falling, as quickly as possible. Build about **10 different get-up sequences** and use **the one the fall already got us closest to**. Make the abstraction as clean as possible.

**What that means**
1. **Closest wins.** Compare the body's current state (orientation, joint angles, contacts, and how it is still moving) with every point along every sequence. Join the best one *partway through*, at the nearest point, rather than starting it from the beginning. Use the fall's momentum. If the body is knocked onto a different path, choose again.
2. **Really different sequences.** Cover face down, on the back, each side, sitting, kneeling, hands and knees, a half-fallen crouch, and rolling through at speed. Today nearly everything is forced through one path: roll onto the back, kip up, squat, stand.
3. **End in walking.** The exit is the moment `nav_walk` or `nav_run` can take over, not a settled stand. Step out of it if that is quicker.
4. **Catch first.** A stumble that ends in a step is better than any get-up. Improve the catch, including at running speed and while braking. When a fall cannot be stopped, land in a pose that a sequence starts from.
5. **One clean abstraction.** One library of sequences as data, one selector, one player, all in the same shape, with the catch as part of the same idea. It should **replace** the pile of separate rolls, kips, pries, unsticks and escapes wherever it covers them, not sit on top. Fewer files and fewer special cases at the end than now.

**Measured on this live body so far** (fall to 1 s of standing, 8 trips to the floor): median 16.8 s, best 6.8 s, worst 125 s. All happened while approaching the start or after the finish.

**How to judge it**
- Fix a test set before tuning: many random fallen poses plus real falls taken from `/history`, including falls at running speed. Keep some of it unseen until the end.
- Report time from fall to walking (median and worst), the share recovered within 5 s and 10 s, and the share of pushes and stumbles caught without touching the floor. Compare with the current body on the same starts.
- Keep get-ups inside the same joint speed limits as the sprint. The old kitchen get-ups did not: knees reached about 2.4 times their limit.
- The sprint and the kitchen check must be no worse.

**A fault in our world you should know about.** The `clip_reset` guard also counts hard contact between the body and the *floor*, so 5 kN held for 3 s can put the robot back near `x = -0.45` on its back. That has happened 3 times. It is our bug, not yours. Those are not recoveries: leave them out of your numbers, and do not rely on it.

## Operator note 3 (22 Dec, 20:25): get up among furniture, using only your own eyes
Part of the get-up goal in note 2, after the open floor works. Falls happen next to things: open drawers, a fold-down oven door, table legs, walls, loose boxes. Learn to deal with them: move clear first, choose a get-up that fits the space, go around, or push off something solid. Which is best, and when, is yours to find.

**New in `sim_run`:** `import clutter`
- `w = clutter.make_room(seed)`: a room with about 10 random pieces of furniture. Every seed is a different room.
- `w = clutter.make_kitchen(layout, style, seed)`: a real kitchen with most doors and drawers hanging open.
- `clutter.drop(w, k)`: drops the limp robot in a random pose, moving, close to the furniture. Same `k`, same fall. In a kitchen it lands anywhere near the spawn.

**Own eyes only.** In this bench the wall-distance ring is switched off (it always reads 3.0), the side and bird's-eye pictures are black, and `x`, `y` start at zero wherever the robot is dropped. What is left is the head camera and the body's own senses: joints, balance, movement, height and foot forces. That is on purpose: a real robot is not handed a map.
- The controller must not read furniture positions, `w.env`, `w.origin` or simulator contacts. Use those only to score a run or to label training pictures.
- Get-ups that will be used here must not depend on `spatial`, even though the live track still provides it.

**Judge it** on rooms and kitchens you never tuned on (keep seeds 9000 and up for the final test): time from fall to walking clear of the furniture, share that make it in 10 s and 30 s, and how often it gets stuck. Report open floor and furniture separately. The live track has no furniture, so these results are simulator only for now.

## Operator note 4 (22 Dec, 21:10): the live robot is stuck with a foot under the floor, and that is a fault in our world
**Right now** the live body (`r013`) has been down since tick 5,061,320. Its whole right foot is *below* the floor: the foot box sits 21 to 44 mm under the surface, and the contacts push it down with about 2,400 N. The exact state is saved in `/live/stuck_foot.json` (same format as `latest.json`).

**Why.** The track floor is a slab only 40 mm thick, like the kitchens' floor. When a hard landing pushes a thin foot past the middle of the slab, the contact flips and drives it out through the bottom. A real floor cannot do that. It is our fault, and it cannot be changed in this life.

**How much it matters.** In 12 of the 18 live falls so far, a foot was at least 25 mm too low within 0.6 s before the fall, with 2,800 to 4,400 N on it. That fits your "pin point" finding from the braking work.

**What would help, in your order of choice**
- Get this body free now. The old foot pry was removed in `r013`; the library needs a way out of this pose. Test on the saved state.
- Notice a sinking foot early and lift it before it flips.
- Land softer when braking and turning.

The `clip_reset` guard may not fire, since the force is under 5 kN. If the body is still stuck at about 21:20 we will put it back on open floor by hand. That will not count as a recovery.
