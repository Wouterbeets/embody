# `vision.py`, tracks (where things are in the room)

## Role
Turns single sightings into fixed points in the room, each with a front direction, votes (does it exist) and a doubt in metres (how well is it placed).

## What worked (keep the idea)
- **Pair picture and pose by frame number.** The first state line that carries a new picture number was sampled on the tick that rendered it, so its pose is the capture pose. If a state line was skipped, the frame is dropped. The old clock alignment, latency regression and pose interpolation became unnecessary.
- **Tight across the ray, loose along it.** The old anisotropic filter was right: sideways motion of the camera fixes the depth.
- **Votes and doubt are separate.** Standing still adds votes but hardly reduces doubt. Views within 4 cm share their errors, and returning to a place counts less each time. Before that, tracks drifted while the robot marched on the spot. Doubt never goes below 1 cm. The hand was sent out at 4.5 cm or better, or after all looks were used.
- **Matching by statistical distance** was right; a greedy match, best pair first, was enough.
- **Voting beats averaging for small parts.** For the faucet lever and the coffee button, the point that explains the most rays wins, and the model knows about the look-alike beside it. This removed a 10 cm depth error on the faucet (no trial count in the log).
- **Loose objects come from crossing lines of sight,** solved afresh after every frame. This ended the phantoms that short depth readings hung in front of the real thing.
- **Microwave handle and buttons share one flat front,** so they pool their depth.
- **A door is open when its handle's place stays bare** for five views in a row. In 8 recordings a closed handle was never missing for more than 3 frames.

## What failed or cost time (do not repeat)
- The two handles of a cabinet fused into a ghost in front of the doors. Remember left and right.
- A stray second vote on one coffee machine overruled the first, and the hand aimed 18 to 21 cm too deep (K11). With stacked buttons the answer fell between the two (K10).
- A full memory that dropped its oldest frames forgot objects seen before a long walk. Drop from the most crowded viewpoint instead.
- Averaging both cabinet handles gained nothing: depth error stayed at 1.5 cm over 15 paired sightings.
- Old positions mislead after contact. Forget objects after a sweep and handles after a pull, but keep the anchor of a cabinet the hand has already held: forgetting it made the eye take the neighbour's handles (K54).

## What was still weak at the end
- Coffee sightings came 10 to 14 cm short, so the probe was made long enough to absorb it. A faucet anchor 1.5 cm short let the finger sweep past the lever.
- Tracks are static points. A moving door or object is forgotten, not followed.
- **Cost of a single eye:** depth needs the whole body to move, so uncertain and overhead targets cost extra walking and swaying before a reach. Near depth at the hand was never measured by sight, so depth errors became missed reaches, probing strokes and retries.
- The pelvis pose came from the simulator.

## Refactor target
Keep frame-number pairing, separate votes and doubt, and ray voting. Use one mechanism for all classes instead of three. Check doubt against true error for each class.
