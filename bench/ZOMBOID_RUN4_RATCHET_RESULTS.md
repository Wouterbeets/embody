# Project Zomboid Run 4: General Cognition, Perception-as-Views, and the Multi-Model Cultural Ratchet

**Date:** 2026-12-13 (`09:21 – 17:43 CET`, `8.33` wall hours, live Run 4 snapshot)  
**Agent:** `examples/zomboid-mp/agents/survivor` (fresh Day-1 Muldraugh dedicated server, Build 42, raw `1280×720` pixels + HID only, zero game-API/Lua hooks)  
**Ground-truth sources:** `server_home_run4/Logs/2026-12-13_09-21_PerkLog.txt` (104 completed lives), `agents/survivor/home/events.jsonl` (45 Engineer wakes, 345 Cognition ticks), `runs/trace.jsonl` (0 skipped ticks), `run4_watchdog.log`.

> [!NOTE]
> **Study design & honesty caveat:** Run 4 is an **annotated longitudinal case study**, not a blinded randomized trial. During the 8.33 hours, the operator made deliberate architectural interventions (unsealing `view/embody` + `cognition.py` at `14:29–14:52`, rotating the visiting mind across Claude Fable → Codex Astra 6.3 Low → Gemini 4 Neon, raising the Cognition→Engineer cooldown to `30m`, and fixing the `embody.held` wake-leak at `16:59`). Weather (heavy fog after `16:45`), day/night cycles, and random spawn houses also drive large life-to-life variance. Every number below is extracted verbatim from the authoritative server and `self` logs with no outliers dropped.

---

## 1. Headline Findings

| Metric | Value | Source |
|---|---:|---|
| Wall-clock duration | `8.33 h` (`09:21 → 17:43`) | `run4_watchdog.log` |
| Completed lives | `104` (105th live) | `PerkLog.txt` |
| Total in-game hours survived | `83 h` | `PerkLog.txt` |
| Longest single life | **`52.1 min` (`13` in-game hrs)** — Life #77 (`14:56 → 15:48`) | `PerkLog.txt` |
| Longest distance traversed in one life | `639` map tiles (Life #86, `26.9 min` / `7` in-game hrs overnight) | `PerkLog.txt` |
| Total Engineer wakes (`./mind`) | `45` (`40` Neon-Med, `1` Fable, `4` Astra-6.3-Low) | `events.jsonl` |
| Total Cognition ticks (`command/cognition`) | `345` (protected `# async:` slot, zero code tools) | `events.jsonl` |
| Skipped world ticks (`trace.jsonl`) | `0` across >395,000 ticks | `trace.jsonl` |
| **Monolith plateau length** (`W05 → W32`) | **`4.72 h` / `28` consecutive Neon wakes with `0` new commands & `0` new views** | `events.jsonl` |
| **Frame-break unlock** (`W33`, Fable) | **`1` wake (`10.6 min`) → `3` new commands (`odo`, `scene`, `read_moodle`) + `1` pure `view/scene` + `nav` homing** | `events.jsonl` |
| **Fast succession relay** (`W34 → W37`, Astra-6.3-Low) | **`4` wakes (`1.9–4.2 min` each) → `1` new `# sense:` (`tooltip_ack`) + `scene.roof_dir` + `thirst_red`/`burden` glyphs** | `events.jsonl` |
| **Post-unlock Neon fluency** (`W38 → W45`) | **Same Neon model immediately upgrades `view/scene` (`scene.reset`), `tooltip_ack → scene`, and wires `body`/`sustain`/`equip_weapon` to `scene.*` semantics** | `events.jsonl` |

---

## 2. The Core Phenomenon: Plateau → Frame-Break → Cultural Ratchet

### Phase-by-phase comparison

| Epoch (CET) | Duration | Visiting Engineer(s) | Cognition Model | Wakes (`/hr`) | New Commands / Views Created | Lives | Mean Life | Max Life (In-Game Hrs) | Total In-Game Hrs |
|---|---:|---|---|---:|---|---:|---:|---:|---:|
| **E1: Monolith Plateau** (`09:21 → 14:29`) | `5.13 h` | Gemini 4 Neon (Med) | Gemini 4 Carbon (Low), sealed 7-key frame | `31` (`6.0/hr`) | Seeded 20 + `cognition` + `close_curtains` at `09:56`; **then `0` new for `4.7h` (`28` wakes)** | `69` | `4.3 m` | `38.3 m` (`10 h`) | `49 h` |
| **E2: Unsealed Stack** (`14:29 → 15:18`) | `0.82 h` | Gemini 4 Neon (Med) *(404 abort at `14:39`)* | Carbon-Low → Neon-Low → **Fable** (`15:03`) | `1` (`1.2/hr`) | `0` *(Cognition invents `close_curtains:1`, `loot_ok:0`, declares `intent/cog/spatial-affordance-slot`)* | `8` | **`8.5 m`** | **`52.1 m` (`13 h`)** | `15 h` |
| **E3: Fable Frame-Break** (`15:18 → 15:38`) | `0.33 h` | **Claude Fable** (`W33`, `10.6 m`) + Astra `W34` start | **Fable** *(auto-discovers `view/scene` + `odo` at `15:27`!)* | `2` (`6.0/hr`) | **`command/odo` (C), `# async:` `command/scene`, `view/scene`, `command/read_moodle`** | `0`* | *(Life #77 still alive)* | *(52.1 m ongoing)* | — |
| **E4: Astra 6.3 Low Relay** (`15:38 → 15:55`) | `0.28 h` | **Codex Astra 6.3 Low** (`W34–W37`, `1.9–4.2 m`) | Fable *(hit usage cap `15:31`)* → Neon-Low (`15:49`) | `3` (`10.6/hr`) | **`command/tooltip_ack` (`# sense:`)**, `scene.roof_dir`, `thirst_red`/`burden` glyphs, badge memory | `6` | `1.1 m` | `2.8 m` (`0 h`) | `0 h` |
| **E5: Post-Unlock Neon Relay** (`15:55 → 17:43`) | `1.83 h` | **Gemini 4 Neon (Med)** (`W38–W45`) | Gemini 4 Neon (Low) | `8` (`4.4/hr`; **`2` in last `43m`** after `16:59` fix) | `0` new files, **deep cross-layer upgrades**: `view/scene` `scene.reset`, `body`/`sustain`/`equip_weapon` wired directly to `scene.thirsty`, `scene.hungry`, `scene.inv_weapon` | `21` | `4.9 m` (`11.5 m` in `16:00–17:00`) | `27.3 m` (`7 h`) | `19 h` |

*\*Life #77 started at `14:56` (in E2) and stayed alive continuously through all of E3 until `15:48` (`52.1` wall min, `13` in-game hrs).*

---

## 3. Hourly Survival Metrics vs. Skills & Wakes

| Hour (CET) | Lives Started | Mean Survival | Max Survival | Max In-Game Hrs | Total In-Game Hrs | Engineer Wakes | Key Architectural Events |
|---|---:|---:|---:|---:|---:|---:|---|
| `09:00–10:00` | `7` | `5.6 m` | `12.2 m` | `3 h` | `7 h` | `4` (Neon) | Seeded 20 skills; added `command/cognition` + `command/close_curtains` (`09:56`) |
| `10:00–11:00` | `10` | `5.6 m` | `17.7 m` | `4 h` | `9 h` | `6` (Neon) | Monolith plateau begins: patching `cortex`, `nav`, `stride`, `close_curtains` |
| `11:00–12:00` | `15` | `3.6 m` | `19.8 m` | `5 h` | `10 h` | `6` (Neon) | Plateau continues; Cognition spots 6-min hallway wedge (`11:46`) |
| `12:00–13:00` | `13` | `4.4 m` | `21.8 m` | `5 h` | `8 h` | `5` (Neon) | Plateau continues; `cortex` blind to dark kitchen / moodles / outdoor fence |
| `13:00–14:00` | `22` | `2.5 m` | `20.2 m` | `5 h` | `5 h` | `7` (Neon) | Plateau trough: 22 short lives, still `0` new commands/views |
| `14:00–15:00` | `10` | **`10.7 m`** | **`52.1 m`** | **`13 h`** | **`25 h`** | `4` (Neon) | **Unsealed `view/embody` (`8000B`) + `view/craft` + domain-free `cognition.py` (`14:29–14:52`)**; Cognition declares `intent/cog/spatial-affordance-slot` (`14:58`) |
| `15:00–16:00` | `8` | `2.4 m` | `10.5 m` | `2 h` | `2 h` | **`1` Fable + `4` Astra + `1` Neon** | **Fable breaks frame (`15:18`)**: `odo`, `# async:` `scene`, `view/scene`, `read_moodle`; **Astra adds `tooltip_ack`, `roof_dir`, `thirst_red`** (`15:35–15:50`) |
| `16:00–17:00` | `5` | **`11.5 m`** | **`27.3 m`** | **`7 h`** | **`14 h`** | `5` (Neon) | Post-unlock Neon adds `scene.reset`, `tooltip_ack→scene` B42 titles; `639`-tile overnight trek (`#86`); **`16:59` `embody.held` fix (`962ee20`)** |
| `17:00–17:43` | `15` | `2.1 m` | `8.8 m` | `2 h` | `3 h` | **`2` (Neon)** | Only `2` wakes in `43m` (`0` phantom holds); Neon wires `body`/`sustain`/`equip_weapon` directly to `scene.thirsty`/`scene.hungry`/`scene.inv_weapon` |

```mermaid
xychart-beta
    title "Run 4 Max Single-Life Survival (Minutes) by Start Hour"
    x-axis ["09h", "10h", "11h", "12h", "13h", "14h (Unseal)", "15h (Surgery)", "16h (Post-Unlock)", "17h (Fog)"]
    y-axis "Max Survival (min)" 0 --> 56
    bar [12.2, 17.7, 19.8, 21.8, 20.2, 52.1, 10.5, 27.3, 8.8]
```

```mermaid
xychart-beta
    title "Run 4 Total In-Game Hours Survived per Wall Hour"
    x-axis ["09h", "10h", "11h", "12h", "13h", "14h (Unseal)", "15h (Surgery)", "16h (Post-Unlock)", "17h (43m)"]
    y-axis "In-Game Hours" 0 --> 28
    line [7, 9, 10, 8, 5, 25, 2, 14, 3]
```

---

## 4. Top 10 Longest Lives (Authoritative `PerkLog.txt`)

| Rank | Life # | Start → End (CET) | Wall Duration | In-Game Hours | Net Displacement | Epoch / Notable Behavior |
|---:|---:|---|---:|---:|---:|---|
| 1 | `#77` | `14:56 → 15:48` | **`52.1 min`** | **`13 h`** | `44` tiles | Claimed 2-story safehouse, armed with **JS-2000 Shotgun** + food, closed curtains, **survived entire night into full daylight**, Fable built `odo`+`scene` live during this life |
| 2 | `#69` | `14:00 → 14:38` | **`38.3 min`** | **`10 h`** | `83` tiles | Trekked past Bert's Garage into commercial diner, armed Kitchen Knife, ate food clearing hunger, broke free from 12-min chair trap after `stride` patch |
| 3 | `#90` | `16:42 → 17:09` | **`27.3 min`** | **`7 h`** | `23` tiles | Heavy fog survival upstairs in 2-story suburban house, armed with Plunger, `view/scene` mapped 4 rooms/containers with 2D odometry |
| 4 | `#86` | `16:11 → 16:38` | **`26.9 min`** | **`7 h`** | **`639` tiles** | Survived full pitch-black night (`avg_luma 1.2–1.5`) trekking woods & pond by odometry (`odo 794,-5494 → -664,-6511`), entered kitchen at dawn |
| 5 | `#39` | `12:22 → 12:43` | `21.8 min` | `5 h` | `105` tiles | E1 plateau peak |
| 6 | `#63` | `13:33 → 13:53` | `20.2 min` | `5 h` | `16` tiles | E1 plateau |
| 7 | `#26` | `11:34 → 11:54` | `19.8 min` | `5 h` | `63` tiles | Claimed orange-walled safehouse, Frying Pan, `7.45/12` loot; Cognition caught 6-min hallway wedge and dispatched Neon |
| 8 | `#14` | `10:27 → 10:44` | `17.7 min` | `4 h` | `3` tiles | Early safehouse defense |
| 9 | `#6` | `09:41 → 09:53` | `12.2 min` | `3 h` | `56` tiles | Early boot |
| 10 | `#85` | `15:59 → 16:09` | `10.5 min` | `2 h` | `273` tiles | Escaped & bandaged bleeding outdoors cleanly; first post-unlock Neon life |

---

## 5. Anatomy of the Plateau vs. the Fable → Astra → Neon Unlock

### Why the `4.7`-hour plateau happened (`W05 → W32`)
Between `09:56` and `14:39`, Gemini 4 Neon woke **28 consecutive times** without creating a single new command or `self view`:
1. **Hidden stack capability:** `view/embody` did not yet document `# async:` slots or `self hear → self view → # owns: <slot>` perception layers (and a brief `2000`-byte cap clipped the first update until fixed to `8000` bytes at `14:52`).
2. **Sealed Cognition interface:** `cognition.py` hardcoded 14 `cortex` keys in `VALID_GUARD_KEYS` and a fixed 7-key Zomboid `frame`, preventing Cognition from betting on new `state.<slot>.*` fields or reading newly built `self view`s.
3. **Resulting Jacob's ladder:** Every wake took the lowest-activation local move — tweaking one more pixel offset or HSV threshold inside `cortex`, `nav`, `stride`, `close_info`, or `close_curtains`.

### What broke the plateau (`14:29 → 15:50`)
Zero Zomboid-specific code was written by the operator. We only:
1. Documented `# async:`, `embody.last_bet`, and **perception-as-views** (`self hear → self view → # owns: <slot>`) in `init.jsonl` (`view/embody`, `view/craft`) and `PROTOCOL.md`.
2. Unsealed `cognition.py` to discover all live state + dotted `slot.field` guard keys dynamically, emit an open `state.cognition.*` frame, and automatically read all non-system `self view`s.

Immediately after:
- **`14:58:53` (Cognition):** Autonomously invented `"close_curtains": 1` in `state.cognition.*` and declared `intent/cog/spatial-affordance-slot` (*"Build async perception/world-model slot for UI items, room affordances & homing"*).
- **`15:18 → 15:28` (`W33`, Claude Fable — `10.6 min`):** Built the entire missing middle layer in **one wake**:
  - `command/odo` (`# sense: always`): compiled C visual odometry (`odo_x`, `odo_y`) via block matching.
  - `command/scene` (`# owns: scene`, `# async:`): ~3s non-blocking OCR + spatial memory slot (`0` skipped ticks).
  - `view/scene`: pure `self view` folding inventory items, container contents with 2D `container_odo` coordinates, live moodle tooltip text (`"slightly thirsty"`), and base anchor (`{"x": 296, "y": 114}`).
  - `command/read_moodle`: active perceptual motor reflex hovering moodle icons and betting on the async slot (`scene.moodle_unread=0`).
  - `command/nav`: wired to home on `scene.home_dir`.
- **`15:27` (Zero-glue composition):** On its very next tick, Cognition automatically discovered `view/scene` + `odo_x/odo_y` and began 2D spatial reasoning (*"body wandered into forest at `odo 247,470`, ~356px south of base `296,114`"*).
- **`15:35 → 15:50` (`W34–W37`, Codex Astra 6.3 Low — `1.9–4.2 min` each):** Inherited Fable's organs with zero re-discovery overhead and shipped 4 rapid cross-layer upgrades: a new `command/tooltip_ack` (`# sense: always`) bridging fast hover to delayed OCR, `burden`/`thirst_red` glyph separation in `cortex`, badge memory in `view/scene`, and a shingle/roof bearing detector (`scene.roof_dir`) inside `command/scene`.
- **`15:55 → 17:40` (`W38–W45`, Gemini 4 Neon — `2.9–6.7 min` each):** The **exact same Neon model** that spent 4.7 hours trapped in the monolith plateau now operated fluently inside the multi-layer stack — adding respawn `scene.reset` to `view/scene`, fixing the `tooltip_ack → read_moodle → scene` pipeline, and wiring 15 Hz `body`, `sustain`, and `equip_weapon` directly to `# async:` `scene.thirsty`, `scene.hungry`, `scene.inv_weapon`, and `scene.loot_weapon`.

---

## 6. Architectural & Economic Takeaway

1. **Ratchet economics:** Breaking a frame took **one** `10.6`-minute frontier wake (`Fable`). Every cheaper/faster visiting model (`Astra 6.3 Low`, `Gemini 4 Neon`) permanently inherited the compiled C odometry, async semantic OCR slot, and pure `view/scene` — and saw a concrete working frame-break in its own event log.
2. **Stuck-detection & metabolic escalation (`intent/embody/hypothesis/metabolic-ladder`):** The `4.7`-hour monolith plateau was trivially detectable domain-free from `events.jsonl` alone (28 consecutive wakes with `0` new commands, `0` new views, `0` closed intents, and flat/shrinking mean survival). Pairing a domain-free stuck detector with a fixed weekly energy budget (`0€ → Qwen → Haiku/Carbon → Astra-Low/Neon → Fable`) lets an embodied agent stay near `$0/hr` by default, summon a frontier model *only* to break a stalled rung, and snap straight back down once the new organ lands.
3. **Runtime bug caught & fixed (`962ee20`):** Prior to `16:59`, `cognition`'s own `hold` `wake_bet` misses fired `embody.held` (no `# fallback:`), waking the Code Engineer every few minutes despite the `30m` cooldown. Exempting protected `# async:` slots from `embody.held` on bet misses dropped wake frequency from `6.0/hr` to `2` wakes in `43` minutes (`0` phantom holds) and weekly Gemini burn to `~1.0–1.5%/hr`.
