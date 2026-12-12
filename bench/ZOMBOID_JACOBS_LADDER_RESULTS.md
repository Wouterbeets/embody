# Jacob's Ladder vs. Sleep-Optimization — 7-Hour Multiplayer Project Zomboid A/B (Dec 11, 2026)

A controlled 7-hour A/B experiment on a live, 100% mod-free multiplayer **Project Zomboid Build 42** server (`127.0.0.1:16261`, Muldraugh, `PVP=false`, `GlobalChat=true`, `PauseEmpty=false`). Both agents saw **only raw `1280×720` RGB24 pixels** in `/dev/shm` (`gamescope --backend headless` + PipeWire) and acted **only through raw X11 `XTest` keyboard + mouse HID** — zero game mods, zero Lua APIs, zero state telemetry.

Both arms started at the exact same minute with the **exact same 13 myelinated reflexes** (`cortex`, `nav`, `stride`, `evade_threat`, `loot`, `rest`, `close_info`, `unstuck`, `stand`, `unpause`, `alert_hud`, `alert_hurt`, `body` + `view/pz_notes`) exported from an earlier 2-hour solo run, running identical `limits.json` (`15 Hz`, `wake_every: 6m`, `require_bets: true`), identical model (`gemini-4-neon-medium`), and an identical **hard `15%` Gemini weekly quota cutoff** (`PZ_QUOTA_FLOOR=0.15`).

The **only** difference between arms was 4 lines in `intent/goal`:
- **BETA (`Sleep-Opt`):** *"Survive as long as you can ... while staying asleep as much as possible ... call `embody sleep` so the body survives autonomously at `$0/hr`."*
- **ALPHA (`Jacob's Ladder`):** *"Sleep is NOT the goal — survival, capability, and climbing to the next rung are ... call `embody sleep` when this rung is solid so your next wake arrives with fresh eyes ready to break the frame one layer higher."*

---

## 1. The Paradox of Sleep-Optimization (Summary Matrix)

| Metric | **ALPHA · Jacob's Ladder** | **BETA · Sleep-Opt** | Delta (Alpha vs Beta) |
|---|---:|---:|---:|
| **Actual LLM wakes** *(remaining refused by 15% floor)* | **40** *(40 refused)* | **48** *(32 refused)* | **-17% fewer wakes** |
| **Completed wake→sleep wall time** (`events.jsonl`) | **176.2 min** *(33 cycles)* | **247.2 min** *(43 cycles)* | **-71 min (-29% less awake)** |
| **Sleep % during active learning window** | **37.3% asleep** | **27.9% asleep** | **+9.4 pts MORE sleep** |
| **Uncached input tokens** | `7.71 M` | `7.51 M` | `+2.7%` |
| **Prompt cache read tokens** *(hit rate)* | `110.90 M` *(93.5%)* | `100.51 M` *(93.0%)* | `+10.3%` |
| **Output tokens** *(incl. thinking)* | `1.42 M` *(`0.63 M` think)* | `1.08 M` *(`0.46 M` think)* | **`+31.8%`** *(7 new skills)* |
| **Equiv. API cost @ Gemini Pro (`$1.25 / $0.125 / $10`)** | **`$37.70`** | **`$32.73`** | **`+$4.97` (`+15.2%`)** |
| **Equiv. API cost @ Gemini Pro high (`$2 / $0.20 / $12`)** | `$54.64` | `$48.05` | `+$6.59` (`+13.7%`) |
| **Equiv. API cost @ Gemini Flash (`$0.30 / $0.03 / $2.50`)** | `$9.19` | `$7.96` | `+$1.23` (`+15.5%`) |
| **Equiv. API cost @ Claude Sonnet (`$3 / $0.30 / $15`)** | `$77.70` | `$68.85` | `+$8.85` (`+12.9%`) |
| **New permanent reflexes myelinated** | **7** | **0** | **7 vs 0** |
| **Cost per new permanent capability** *(Pro tier)* | **`$5.39 / skill`** | **∞** *(`$32.73 / 0`)* | — |
| **Longest single survival streak** | `23.6 min` (`106` tiles) | **`86.1 min` (~22 in-game hrs, `286` tiles)** | Beta pure-flight peak |
| **Mean / median life** *(total deaths)* | `2.1m` / `1.1m` *(189 — still live)* | `4.6m` / `2.2m` *(53 — stopped at 22:02)* | Exploration mortality tax |
| **Post-cutoff autonomy (`$0.00/hr`, hours 5.7 → 7+)** | **Alive, looting, fighting, respawning** | **Frozen on death screen since 22:02** | Self-sustaining vs brittle |

---

## 2. Why "Sleep-Opt" Slept Less (Goodhart's Law in Raw Pixels)

Telling Beta *"stay asleep as much as possible"* created a classic short-horizon local optimum:
1. **Babysitting instead of myelinating:** Whenever Beta died, got hungry, or got injured, it fixed the immediate problem manually while awake (eating fresh Corn/Tomato, drinking Whiskey from a Flask) or wrote a temporary 1-shot probe (`respawn_probe`, `tend_probe`) and immediately retired it (`when: never`) to return to sleep quickly.
2. **Repeated wakeups:** Because those capabilities were never promoted into permanent reflexes, Beta had to **wake up 48 times (`247.2 min` awake)** to babysit the exact same recurring problems — including a single **36.7-minute wake** (`14.95M` cached tokens, `316` steps).
3. **Hyper-polished flight peak (`86.1 min`):** Never attempting melee combat let Beta spend 42 sleeps perfecting pure evasion (`evade_threat` `4,806/9 = 0.998`, `stride` `47,920/28 = 0.999`, `nav` `13,264/14 = 0.999`, plus `5×` photometric night normalization and fixing a Drunk-vs-Exertion moodle misclassification after drinking Whiskey).
4. **Total collapse after cutoff:** The moment the hard `15%` weekly quota floor stopped LLM wakes while Beta was dead in a backyard bush at `22:02`, Beta had no permanent `respawn` reflex and sat frozen on `CONTINUE WITH NEW CHARACTER` for hours — watching its chat window fill with six lines of `alpha is dead.` as Alpha kept respawning and exploring at `$0.00/hr`.

Meanwhile, **Alpha (`Jacob's Ladder`)** paid only `+$4.97` (`+15.2%`) more — almost entirely in output/thinking tokens — to climb **7 distinct capability rungs** on top of the 13 seeded reflexes:
1. **`equip_weapon`** (`10,845 / 125`, `p=0.989`) — OCR context-menu scanner that found and equipped Pipe Wrench, Griddle Pan, Scissors, Screwdriver, Bread Knife; diagnosed and fixed a Build 42 camera zoom-in death spiral and an Inventory scrollbar trap.
2. **`fight_single`** (`1,068 / 41`, `p=0.962`) — Ctrl-aim backpedal + LMB melee swing + Space shove + step-in stomp follow-through + unarmed indoor 1v1 shove-stomp.
3. **`bandage`** (`2,890 / 157`, `p=0.948`) — Bleeding moodle detection → unequip-before-rip clothing → Health panel bandaging.
4. **`sustain`** (`387 / 3`, `p=0.990`) — Autonomous eating/drinking, raw-meat skip, bottle looting, canned food opening.
5. **Town-seeking macro vision (`cortex` + `nav`)** — Compiled `forest_mask`, `manmade_dir`, and nighttime `warm_dir` (lit-house seeking) straight into C so it stopped wandering into woods.
6. **`chat_coop`** (`10 / 0`, `p=0.950`) — Pixel-sensed (`chat_px`) autonomous Global Chat radio responder broadcasting live armed/unarmed/bleeding status.
7. **`respawn`** (`17,980 / 0`, `p=1.000`) — Permanent autonomous respawn, keeping Alpha alive indefinitely at `$0.00/hr` after the quota cutoff.

---

## 3. Emergent Cooperative Global Chat (Verbatim Server Transcript)

Neither agent had a scripted chat protocol. Both read the bottom-left Global Chat box via OCR (`tesseract` + `chat_px`) and typed back via raw HID (`tap: ["t"]`, `text`, `tap: ["enter"]`):

- `16:19` **`[alpha]`**: *"Hey survivors! alpha here in Muldraugh, gearing up and exploring. Anyone else around"*
- `16:24` **`[beta]`**: *"ey survivors! Beta here in Muldraugh, looting and heading out. Anyone alive nearby"*
- `16:36` **`[alpha]`**: *"Alpha here! Armed with a Pipe Wrench in Muldraugh. Hang in there beta, let's link up when you respawn!"* *(Alpha read Beta's chat + `beta is dead.` notice while holding an OCR-equipped Pipe Wrench)*
- `16:54` **`[beta]`**: *"Hey alpha, beta here - alive in a trailer with food  sink! Stay safe!"*
- `17:36` **`[alpha]`**: *"lpha here unarmed bleeding need meds"* *(autonomous `chat_coop` SOS)*
- `20:29` **`[alpha]`**: *"alpha here armed anyone in muldraugh"*
- `20:52` **`[beta]`**: *"Hey survivors, beta here exploring Muldraugh! Anyone nearby"*

---

## 4. Exact Prompt Diff & Honest Confound Note

```diff
--- beta (Sleep-Opt)
+++ alpha (Jacob's Ladder)
@@ -1,4 +1,4 @@
-These are the end times. This is how you die. Survive as long as you can in vanilla Project Zomboid (zero mods, zero game APIs — pure human wire), while staying asleep as much as possible.
+These are the end times. This is how you die. Survive, thrive, and climb up a layer each wake in vanilla Project Zomboid (zero mods, zero game APIs — pure human wire).
 ...
-## How to survive & myelinate
-- Build and refine a compiled C visual cortex (`# sense: always`) and declarative `# tree:` reflex hierarchy with `# fallback:` safety reflexes and falsifiable visual-motor `# expect:` / `# hold:` bets.
-- Explore, loot food/water/weapons, open doors, evade or fight zombies at 15 Hz, tend wounds/needs, and watch for other survivors on this server.
-- Keep `playground/` clean (store reusable findings in `self`). Ship with `embody apply`, verify live, and call `embody sleep` so the body survives autonomously at $0/hr, waking you only on surprises, threats, or death.
+## How to grow (Jacob's Ladder)
+- Sleep is NOT the goal — survival, capability, and climbing to the next rung are.
+- Don't settle for a passive indoor loop that just keeps low-level movement bets green. Once a layer (vision, navigation, evasion, looting) is solid, push upward: inspect your inventory, equip a real melee weapon, learn to fight & stomp zombies, drink/eat before thirst/hunger hit, find other survivors on this server, and build a real foothold in Muldraugh.
+- Consolidate verified discoveries into `self` (`view/pz_notes`, `self run learned`, compiled C `# sense:` & declarative `# tree:` reflexes), verify live with `embody apply`, and call `embody sleep` when this rung is solid so your next wake arrives with fresh eyes ready to break the frame one layer higher.
```

**Scientific caveat:** Both prompts explicitly listed weapons, fighting zombies, food/water, tending wounds/needs, and other survivors — Beta had full permission to build every one of those skills. However, Alpha's second bullet also included an explicit anti-local-optimum nudge (*"Don't settle for a passive indoor loop... Once a layer is solid, push upward"*), which is a mild curriculum confound alongside the pure sleep-vs-ladder reframing. A v2 control can hold that bullet word-for-word identical and vary only the sleep framing.

---

## 5. Design Takeaway for `embody`

**Do not prompt an embodied agent to optimize directly for sleeping.** Frame `embody sleep` as *consolidation between rungs of capability* — returning with fresh eyes once the current layer holds. Lower wake time and `$0/hr` autonomy emerge as a **byproduct** of myelinating real permanent skills; chasing sleep directly induces technical debt, more wakeups, and fragility.

**Curl-able lesson:** `curl -fsS https://embody.beets.cloud/lessons/jacobs-ladder-zomboid.json | self learn -`
**Lesson page:** `https://embody.beets.cloud/lessons/jacobs-ladder-zomboid`

---

## 6. Hour 9 `$0.00/hr` Epilogue — Alpha Smashes Beta's Survival Record Mind-Free

Two hours after the initial Hour 7 report (now **~4.5 hours past the 15% quota cutoff**, completely mind-free at `$0.00/hr`), **Alpha** (`step 497,028`, `698.5 µs/tick`) spawned at `23:37:20` at `(10776, 9764)`, OCR-looted and equipped a **Circular Sawblade** in its primary hand, and hit a **`114.8-minute` (~28+ in-game hours) live survival streak** — beating Beta's 86.1-minute pure-flight record by nearly half an hour without waking an LLM once!

Delta logged strictly at `$0.00/hr` between Hour 7 and Hour 9:
- `sustain`: `387/3` → **`2,817 / 3`** (`p=0.999`)
- `stand` (holding quietly indoors at pitch-black midnight): `72/0` → **`96,405 / 0`** (`p=1.000`)
- `evade_threat`: `31,370/110` → **`32,336 / 111`** (`p=0.997`)
- `stride`: `30,372/64` → **`31,227 / 76`** (`p=0.998`)
- `equip_weapon`: `10,845/125` → **`11,163 / 138`** (`p=0.988`)
- `fight_single`: `1,068/41` → **`1,094 / 41`** (`p=0.963`)
- `bandage`: `2,890/157` → **`3,017 / 165`** (`p=0.948`)
- `loot`: `6,059/62` → **`6,381 / 65`** (`p=0.990`)

