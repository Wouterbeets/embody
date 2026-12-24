# `bet_loop.py` + `bus.py` + `motor.py`

## Role
How modules compete for the body. `bet_loop` adapts the untouched 95-line `embody` kernel to a 500 Hz robot. `bus` holds the navigation goal, the shared context and the alarm that calls the engineers. `motor` senses once, asks each module for proposals and sends one action.

## What worked (keep the idea)
- **Tiers first, then want × trust inside a tier.** Recovery 3, reaching hand 2.5, looking 2.2, walking 2, idle below everything and never betting. Reaching was put above walking because walking must not interrupt a hand in contact.
- **Symmetric preemption:** a challenger must beat the incumbent's want × trust by 0.08.
- **The bet stays, the action streams.** A bet opens once; its command refreshes every tick.
- **Cancel without blame** when a module withdraws, and a miss at once on a stated failure (down, jam, blocked).
- **Bet on the real score.** Task attempts expect the hold (495 consecutive valid ticks), not the first true tick.
- **Trust remembers about 20 results per skill**, so a repaired skill recovers.
- **Trust belongs to a motion, not a name.** A rewritten faucet motion and a rewritten microwave pull each got a new id, because the new motion inherited the old one's distrust.
- **Typed navigation goal with a revision number.** Any change, pure yaw included, is a new revision, and reports about older revisions are ignored.
- **Fault containment.** A module that raises or sends a malformed proposal is benched for 500 ticks and logged; the robot stays up. A missing weights file falls back to the next stand-in; a module that is present but broken fails loudly. On invalid telemetry only a soft damping command goes out.
- **Two kinds of reset:** a new scene clears everything, a telemetry fault does not. Originally a fault left the task idle in mid-reach; now one attempt survives three faults and the fourth is a miss.

## What failed or cost time (do not repeat)
- The kernel raises on an invalid want or duration, so check proposals before they reach it.

## The alarm
Trust is frozen when trouble starts (capped at 0.8). Each miss multiplies "luck" by one minus that trust; the call goes out below 0.01, and each unanswered call lowers the bar a hundredfold. Every third navigation miss, every fall after the first, and each 60 s without a kept attempt halve luck. An arm joint 0.3 rad past its limit for 2 s mutes it. By that arithmetic a fresh skill needs seven misses, a trusted one three. The driver also woke engineers on its own rules (stall over 4 minutes, six falls in 3 minutes). The logs read here do not say how often the body's own call came first.

## Old cards
`lean_adapter`, `motor` and `prim_wake` were right and followed closely. `live_question` was irrelevant, except its idea of structured incident events, now in task-miss and missed-walk records.

## What was still weak at the end
- Predicates relative to bet opening, "must hold throughout" bets, and extra channels exist but no module uses them.
- A fall while walking cancels the walk without blame, so walking trust never learns from falls (inferred from the code).
- Trust bottoms out near 0.05. In K4 both sweeps sat there and took turns for 108 misses (`champion_event_log.md`).
- Trust was erased between kitchens: the driver deleted the checkpoint and result events.
- "Jam" is inferred from a hand that lags or stops, because there was no contact sensor.

## Refactor target
Keep the kernel verbatim, the tiers, the revisioned goal and the benching. Delete unused predicate and channel code, or give it a user.
