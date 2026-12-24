# Microwave and coffee machine: StartCoffeeMachine, TurnOnMicrowave, OpenMicrowave

## Role
Two button pokes and one hinged door. Usual heights: coffee button 1.15 m, microwave start button 1.46 m, microwave handle 1.61 m.

## What worked (keep the idea)
- **Coffee button.** Stand 43 cm before it and 30 cm to its left, so that the raised arm clears a fridge beside the machine. Index finger straight, hand level, start 8 cm in front, creep in up to 26 cm until 5 N push back, withdraw 22 cm. The second motion stands at 50 cm and pokes a small cross, 1.6 cm to every side. A third stands only 12 cm to the left, for when the left is walled in. In a corner the body may stop up to 50 cm further right.
- **Microwave button.** The same poke from 38 cm away and 14 cm to the left, with the finger pointing up about 30 degrees. The second motion searches around it, first 2.8 cm above, then 1.6 cm to the sides and below. Standing 4 cm nearer stopped the arm sagging.
- **Microwave door, in one attempt.** Stand 34 cm before the handle. The right hand comes in 6 cm below its middle, feels for the door, clamps the bar and swings 40 degrees about a hinge 57 cm to the left. It then lets go, goes round the door's free edge and pushes from inside. The left hand takes over and sweeps it wide.
- **Fallbacks:** the same from 42 cm with straighter knees and a 4 cm lean; for a half-open door, going straight in behind its edge; and a left-hand finish from 78 cm, which clears an open oven door below.
- **An empty grip** is noticed during the pull. The anchor then moves 2.4 cm toward the hinge, twice at most, because the eye mistook a bright door edge for the bar (K5) and was up to 5.3 cm off.
- With the door ajar, the closed handle's place is worked out from the buttons, which never move (about 3 cm uncertain).

## What failed or cost time (do not repeat)
- Coffee sightings came 10 to 14 cm short in depth, and in K11 18 to 21 cm too deep. Of two buttons one above the other, take the upper, not a point between them (K10).
- Steps of 4.8 cm toward the bar jumped over small errors (K2).
- Pushing the door past 60 degrees with the right hand: the arm jammed on the torso at 100 N and the release tipped the robot. A commit also halved the pulling arm's stiffness, but the final skill file no longer shows it.
- The second hand pushing an ajar door shut (K9). It must go round the free edge.

## Old-card advice
- Right: a second microwave-button motion, and probing by touch.

## Results
All three held in 11 of 11 kitchens and twice in K54. Logged bets, K1 to K11, holds and misses: coffee 20 and 22, microwave button 19 and 7, door 20 and 138 (`champion_event_log.md`). Held passes from the floor: coffee 16 to 38 s (10 passes), microwave button 19 to 76 s (12 passes), door 41 to 184 s in 11 of 13 passes, with two that took 1299 s (K9) and 2552 s (K2).

## What was still weak at the end
- The body cannot see the handle or button from its stance; the approach is blind after the last look from 1 m back.
- It could not feel the bar between its fingers, nor a door panel under its palm.
- The poke counts any 5 N contact as the button.
- The door motion has 20 steps.

## Refactor target
Keep poke, search cross, and pull then push from inside.

## Added from the engineers' boards
- The K10 pull ended in a physics kick in 3 of 4 bench tries, and 0 of 4 with a half-stiff arm. In K9 the same change still kicked 4 of 4.
