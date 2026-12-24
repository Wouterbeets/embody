# Task flow (champion: `tasks.py`, with `bet_loop.py`)

## Role
Runs one task from standing up to a held success: find the fixture, walk to a stance, run one motion, judge it, and choose what comes next.

## What worked (keep the idea)
- **A small explicit state machine:** SEARCH, TRIANGULATE, APPROACH, ACT, plus BACKOFF when a stance is blocked. Overhead or doubtful anchors (more than 4.5 cm) get views from two or three places, about 1 m back and 30 cm to each side.
- **A spawn prior.** The scene lays the robot down before its fixture, with the pelvis 45 cm behind the implied standing spot. That spot, the forward ray and a usual height per task give a first anchor. Failing a sighting, the robot steps up, then turns.
- **Every motion is a bet.** It expects the full hold, and loses at once on a fall, a jam, or the capture point leaving the feet for 15 ticks. Trust is kept / (kept + missed), starts at one half and remembers about 20 results. The choice is prior worth times trust.
- **After a miss, another motion goes first.** The same motion in the same place meets the same thing: it is marked down to a quarter, and each blocked walk halves a strategy.
- **Second steps** (finish a half-open door) run only after their first step missed, or when no first step can be walked to.
- **Holding.** A success must last 500 ticks. After 150 true ticks the arm freezes at its measured pose and the weight moves 3 cm back; if success slips, the motion resumes. After 200 true ticks the tipping guard is off.
- **Touch corrects the next attempt.** Learned depth carries over, up to 8 cm. Every third miss forces a new look. A door's anchor from before the first touch is kept, since the handle leaves with the door.
- **Memory across restarts:** spawn, last motion, miss count, anchor, and a hand still reaching are saved within half a second.

## What failed or cost time (do not repeat)
- Rewriting a motion under its old name: it inherits the distrust. Trust belongs to a motion, so give a new one a new id.
- Restarting an attempt after a short physics fault. It now carries on; more than three faults is a miss.
- Letting a vaguer sighting move the goal.
- Turning the anchor by 90 degrees because a front was seen from the side.
- Forgetting a cabinet anchor after three misses (K54). Its handles had swung away, so the eye took the neighbouring cabinet and the robot walked to another wall.

## Old-card advice
- Right: a falling robot is a miss, one state machine instead of 15 flags, trust for all tasks, data-only skills checked at load.
- Mostly followed: two approaches per task. Closing a drawer still has one motion, in mirrored form.

## Results
All eight tasks held in all eleven kitchens, and five (K3, K5, K6, K9, K10) without a restart before the eighth hold, so without new code; K10 was quickest (399 s). In unseen K54 six of eight held cold in 178 s; the cabinet and the sink task needed new patches.

## What was still weak at the end
- Success comes from the simulator's task flag. The body has no judgement of its own beyond door handles vanishing from view.
- Many retries are blind repeats with small shifts. With eight horizontal rays and one head camera it often could not tell why a stance was blocked or what stood behind it.
- Special rules per task had crept back into the general flow.

## Refactor target
Keep states, bets and holding. Move task-specific rules out.
