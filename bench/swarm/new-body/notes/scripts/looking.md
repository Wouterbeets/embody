# Looking (gaze in `vision.py`, search in `tasks.py`)

## Role
Brings the task's fixture into view, moves the camera until its depth is known, and decides when to stop looking.

## What worked (keep the idea)
- **Start from the spawn.** The robot is usually laid down facing its fixture, with the pelvis about 45 cm behind the standing place. If nothing is seen there, step up to the expected stance, then turn on the spot through the room's other axes, nearest furniture first. This old advice was right, and so was snapping fronts to the room's axes. A front seen from the side looks turned by up to 45 degrees, so it takes more than about 66 degrees to believe in another wall.
- **Measure the room once.** The furniture distance ahead is read once from the straight ray. A goal that follows a live ray never settles.
- **Three viewpoints:** 1 m straight back, then 30 cm to either side, turned toward the target. Looking ends when doubt is small enough or all views are used.
- **Move the camera with the waist.** Leaning back about 0.34 rad lifts the view above 1.2 m, and swaying 0.2 rad gives sideways motion while the feet stay. One full look takes 3.2 s.
- **Companions confirm a find.** A microwave start button needs a handle near it, a faucet needs a spout or sink.
- **A look needs the heading, not the place.** A stool or counter that shoves the body off its spot no longer voids the look, and a viewpoint the ring shows inside furniture is skipped (K12, K54).

## What failed or cost time (do not repeat)
- Small estimate changes restarted the look. Let the viewpoint move 15 cm before walking again.
- A front seen from the side turned the anchor by 90 degrees.
- During the approach the eye switched to a vaguer thing nearby. Switch only for a clearly more certain sighting.
- Laid down turned away, the robot saw overhead fixtures only after stepping back.
- After the first touch a door carries its handle away. Keep the anchor from before the touch, also across restarts. For the microwave, the buttons give the handle's place within about 3 cm.
- When closing a drawer, it pushed shut neighbours (K7). A handle level with the others on its wall belongs to a shut drawer.

## What was still weak at the end
- **The camera is fixed to the torso and points about 48 degrees down.** With an upright trunk the top edge of the picture lies about 3 degrees below the horizon (computed from the mounting). Anything above camera height is out of view.
- **At the stance the robot cannot see an overhead handle it is reaching for** (above about 1.25 m: cabinets, microwave). It looks from 1 m back, walks in and reaches from memory. An error shows only when the hand meets something, or nothing.
- **It sees nothing behind or beside it.** Search means turning the whole body. Stepping back relies on one rear ray, with 40 cm kept free.
- Once the hand moves, the aim is fixed: nothing is corrected by sight in mid-reach.
- Pick and place suffered most. In K54 it took about 18 of the visit's 23 minutes, and the fixes made that day were about where the target stood after a miss.

## Refactor target
Keep the order of search. Make "what do I still need to see" one question for all tasks, and check the target from the stance itself.
