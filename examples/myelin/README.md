# MYELIN

A 30 FPS 24-bit TrueColor terminal boss-rush game built **purely as an embodied `self`**, with **three real nested `embody` agents** running live and **zero side scripts**.

```sh
embody run examples/myelin
```

## No Cheating: What Is In This Folder?

Only the four official `embody` files:

- `world` — a minimal dumb TTY wire (raw keyboard in -> JSON tick, `acts[].tty` -> `/dev/tty` out, zero game logic or state).
- `init.jsonl` — seeds the **entire game** into `home/` as native `self` capabilities (resident sense `sim`, slots `player`, `tactic`, `attack`, `wingman`, `sentinel`, and final `world` slot `render`).
- `limits.json` — `embody`'s real Bayesian surprise (`3.2` bits), strikes (`3`), re-arm cooldown (`12s`), and Mind escalation threshold (`18.0`).
- `mind` — woken **only** by real `embody` impasses; inspects the live body and compiles + hot-swaps brand-new `attack.*` reflexes into `home/` mid-fight via `self make command ... --resident jsonl` (set `MYELIN_LLM=claude` or `gemini` to let a live LLM write novel boss attacks on the fly).

## How Every `embody` Primitive Is Gameplay

1. **Real Bets (`# expect: player_hits>@0`)**: Every boss attack (`attack.lunge`, `attack.fan`, `attack.beam`, `attack.spiral`, `attack.nova`) is its own `self` reflex betting that it hits you within its animation window.
   - **Dodge or Parry it** -> the bet **MISSES** -> real `embody.surprised` -> precision drops!
   - **Get hit** -> the bet is **KEPT** -> the boss heals a strike and regains precision (it literally re-myelinates!).
2. **Real Fallbacks (`# fallback: attack.stagger`)**: When a reflex's surprise reaches `3.2` bits, `embody` withdraws it (`embody.withdrawn`) and hands control to `attack.stagger` — exposing a **2-second golden STAGGER window (3× CRIT damage!)**.
3. **Real Strikes & Severing (`strikes: 3`)**: Break the same reflex 3 times and `embody` takes it off the menu permanently (`rearm: false`), triggering a **-24 Neural Shatter** burst.
4. **Live Mind Awakening (`embody.woke` -> `embody.installed`)**: Breaking reflexes fills the real `state.embody.signal` bar. When it crosses `18.0`, `./mind` wakes up asynchronously while combat keeps running at 30 FPS and hot-swaps new attacks (`attack.crossfire`, `attack.pincer`, `attack.twin_beam`, `attack.snare_nova`) straight into the arena.
5. **Three Real Nested `self` Subsystems**:
   - **THE BODY** (`home/`): the Boss + Arena.
   - **WINGMAN** (`home/sub/wingman/home/`): your autonomous ally drone (`◇`) running its own `embody` loop with competing reflexes (`drone.intercept`, `drone.flank`, `drone.shield`, `drone.fallback`) and its own real bet ledger.
   - **SENTINEL** (`home/sub/sentinel/home/`): the Boss's autonomous turret minion (`⬡`) running its own `embody` loop (`sentinel.harass`, `sentinel.suppress`, `sentinel.mend`, `sentinel.evade`). Destroy it for a `+1 ♥` heart drop!

## Controls

| Key | Action |
|---|---|
| `W A S D` / Arrows | Move |
| `SPACE` | Phase Dash (invulnerability frames — pass through bullets, beams & shockwaves!) |
| `K` / `J` / `Z` | Blade Slash (cleaves bullets, deals **3× CRIT** during Boss `STAGGER`!) |
| `L` / `X` | Golden Parry Shield (reflects enemy bullets back at the Boss & counters Lunges!) |
| `P` | Pause |
| `R` | Next Wave / Rematch (the Boss keeps every Mind-compiled mutation across waves!) |
| `Q` / `Ctrl+C` | Quit cleanly (flushes all 3 `self` ledgers) |

## Inspect Any Agent's Real Brain After Playing

```sh
SELF_HOME=examples/myelin/home self view graph
SELF_HOME=examples/myelin/home self view ledger
SELF_HOME=examples/myelin/home/sub/wingman/home self view ledger
SELF_HOME=examples/myelin/home/sub/sentinel/home self view ledger
```

Delete `examples/myelin/home` anytime to start against a fresh un-evolved body.
