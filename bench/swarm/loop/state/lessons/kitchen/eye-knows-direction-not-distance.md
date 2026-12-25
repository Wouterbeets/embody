---
track: kitchen
claim: The eye's direction to a microwave button is right to about 1 cm; its distance is wrong, and seen from an angle a wrong distance comes out as a sideways error
status: practice
evidence: recorded pictures of six tuning kitchens; intersecting the sightings with the true front gives 0 to 1 cm of sideways error, while the champion's estimate was 2 to 4 cm off in kitchens 16, 34 and 40; frozen, the body pressed the button with its first touch in 20 of 20 plays in ten new kitchens
breaks: buttons within 20 px of the picture's edge; there the net swaps start and stop (kitchen 16, seven pictures in a row)
---
Averaging 3D points mixes the good direction with the bad distance. Keep the rays, look for the depth of the front at which they agree (`panel.py`),
and take the place where most of them cross, not their middle. Three places to look from are enough. When a finger touches the front, its depth is known
and the sideways place follows from the same rays. `tools/replay_eye.py` shows a recorded visit to an eye again in seconds; use it before playing trials.
The microwave's handle, the cabinet handles and the tap could be placed the same way; nobody has tried.
