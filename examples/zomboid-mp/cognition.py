#!/usr/bin/env python3
"""Domain-free General Cognition (PFC) layer for embody.

Runs as a protected, non-blocking # async: slow slot (# owns: cognition).
No fixed polling timer: Cognition chooses its OWN next wake by staking a
long-timeframe `expect` bet on any live state key (including dotted `slot.field`
keys emitted by new perception/world-model slots). While that bet is open,
Cognition sleeps at $0/hr while fast reflex layers execute underneath.

Zero sidecar files — memory lives strictly in self events (`cognition.thought`,
`intent.declared`, `intent.closed`) projected through `view/cognition`, and any
perception/world-model views created by the Engineer are discovered and read
automatically via `self brief` + `self view <name>`.
"""
from __future__ import annotations

import base64
import json
import os
import re
import struct
import subprocess
import sys
import time
import urllib.request
from datetime import datetime
from pathlib import Path

try:
    from PIL import Image
except Exception:
    Image = None  # type: ignore

HEADER_FMT = "<IIQIIIIQ24s"
HEADER_SIZE = struct.calcsize(HEADER_FMT)

AGENT_ID = os.environ.get("EMBODY_AGENT_ID") or os.environ.get("PZ_AGENT_ID", "agent")
RETINA_ENV = os.environ.get("EMBODY_RETINA") or os.environ.get("PZ_RETINA", "")
MODEL = os.environ.get("EMBODY_COG_MODEL") or os.environ.get("PZ_COG_MODEL", "gemini-4-neon-low")
COG_EFFORT = os.environ.get("EMBODY_COG_EFFORT") or os.environ.get("PZ_COG_EFFORT", "low")
LOCAL_API = os.environ.get("EMBODY_LOCAL_API", "http://127.0.0.1:8080/v1")
IS_CLAUDE = MODEL in ("fable", "opus", "sonnet", "haiku") or MODEL.startswith("claude")
IS_CODEX = MODEL.startswith("gpt-") or "astra" in MODEL or "codex" in MODEL
IS_LOCAL = MODEL.startswith("llamacpp/") or MODEL.startswith("local:")
QUOTA_FLOOR = float(os.environ.get("EMBODY_QUOTA_FLOOR") or os.environ.get("PZ_QUOTA_FLOOR", "0.15"))
SELF_HOME = os.environ.get("SELF_HOME", "")
IMG_PATH = Path(f"/tmp/embody_cog_{AGENT_ID}.jpg")

SYSTEM_VIEWS = {"embody", "craft", "graph", "ledger", "cognition", "log"}
SKIP_GUARD_ROOTS = {"embody", "cognition", "retina", "retina_seq", "seq", "t", "t_ms", "dt", "w", "h"}
DUR_RE = re.compile(r"^(\d+)(s|m)$")

SYSTEM_PROMPT = """You are General Cognition (prefrontal cortex) for an embodied agent running on `embody` + `self`.
Do NOT run shell commands and do NOT edit files. If a visual snapshot path is given below, read it; inspect your live telemetry, slot frames, perception views, installed skills, and open intents; then respond with a SINGLE valid JSON object (no markdown fences).

Your mission comes from the open intents in `self` below. You have TWO jobs — nothing else:
1. **Steer the reflex hierarchy, intents, and your own wake schedule:**
   - Maintain higher-order goals as `self` intents (`intent/cog/*`, max 4 open at once). Close intents once visually/empirically verified complete or superseded.
   - Publish a flat directive `frame` object into `state.cognition.*` for downstream slots and reflexes to obey. Preserve keys existing reflexes already consume (check `last_frame`), and feel free to add clean flat scalar/short-string keys when coordinating new skills or targets (max 24 keys).
   - **Choose your OWN next wake via `wake_bet` (a long-timeframe `embody` bet):**
     While your `wake_bet` is open, you sleep at $0/hr and wake IMMEDIATELY when it settles (goal reached, invariant broken, or horizon expires):
     - Goal wake (`"hold": false`): waits until ALL guards hold (or times out at `within`). NEVER pick a guard that already holds right now!
     - Guard/cruise wake (`"hold": true`): sleeps calmly up to `within`, waking instantly if any guard breaks.
     - Use ONLY keys from the `Available wake_bet guard keys` list below (including dotted `slot.field` keys from any perception/map/UI slot). Use `within` between `45s` and `6m`.
2. **Escalate missing architectural layers to the Code Engineer (`wake_engineer`):**
   - Inspect `last_bet` (why you just woke!), the installed skill graph, and available `self` views.
   - Set `wake_engineer` ONLY when an open intent genuinely requires a new capability or a layer is broken/blind. Otherwise leave `wake_engineer` as `""`.
   - Think architecturally, not just micro-tweaks: if the fast body is repeatedly blind to something you clearly see (semantics, UI text, objects, spatial layout/homing, or interactive affordances), ask the Engineer to build a **dedicated `# async:` `# owns: <slot>` perception/world-model layer backed by `self hear` + a pure `self view`**, publishing clean `state.<slot>.*` fields that fast reflexes below can target and you can bet on — rather than stuffing more fragile thresholds into one monolith.

Return ONLY this JSON object:
{
  "scene": "<concise 10-20 word description of the current world state / view>",
  "journal": "<1 concise episodic memory line>",
  "base": {"claimed": false, "landmark": "", "notes": ""},
  "declare_intents": [{"name": "cog/...", "summary": "<=80 chars", "description": "<1-2 sentences>"}],
  "close_intents": [{"name": "cog/...", "reason": "<why done or dropped>"}],
  "frame": {
    "intent": "cog/...",
    "note": "<=100 chars"
  },
  "wake_bet": {"guards": ["<key>=<val>"], "hold": true, "within": "3m"},
  "wake_engineer": ""
}
"""


def run_self(*args: str, stdin_text: str | None = None) -> str:
    env = dict(os.environ)
    if SELF_HOME:
        env["SELF_HOME"] = SELF_HOME
    try:
        r = subprocess.run(["self", *args], input=stdin_text, text=True, capture_output=True, timeout=8, env=env)
        return r.stdout if r.returncode == 0 else ""
    except Exception:
        return ""


def load_view() -> dict:
    raw = run_self("view", "cognition").strip()
    if raw:
        try:
            obj = json.loads(raw)
            if isinstance(obj, dict):
                return obj
        except Exception:
            pass
    return {
        "ticks": 0,
        "base": {"claimed": False, "landmark": "", "notes": ""},
        "journal": [],
        "last_frame": {},
        "last_wake_ts": 0.0,
    }


def discover_world_views() -> dict[str, str]:
    """Discover and read any non-system views created in self (perception, spatial, memory)."""
    brief = run_self("brief")
    names: list[str] = []
    in_views = False
    for line in brief.splitlines():
        if line.startswith("## views"):
            in_views = True
            continue
        if in_views and line.startswith("## "):
            break
        if in_views and line.startswith("- "):
            name = line[2:].split("—", 1)[0].split(" ", 1)[0].strip()
            if name and name not in SYSTEM_VIEWS:
                names.append(name)
    out: dict[str, str] = {}
    for name in names[:6]:
        body = run_self("view", name).strip()
        if not body:
            continue
        if len(body) > 1000:
            body = body[:450] + "\n...\n" + body[-450:]
        out[name] = body
    return out


def collect_guard_keys(obj: dict, prefix: str = "", depth: int = 0) -> dict[str, object]:
    """Collect all guardable scalar keys (top-level and dotted slot.field) from live state."""
    out: dict[str, object] = {}
    if depth > 2:
        return out
    for k, v in obj.items():
        if depth == 0 and k in SKIP_GUARD_ROOTS:
            continue
        path = f"{prefix}.{k}" if prefix else k
        if isinstance(v, bool):
            out[path] = 1 if v else 0
        elif isinstance(v, (int, float)):
            out[path] = round(v, 3) if isinstance(v, float) else v
        elif isinstance(v, str) and len(v) <= 48 and " " not in v and "/" not in v:
            out[path] = v
        elif isinstance(v, dict) and depth < 2:
            out.update(collect_guard_keys(v, path, depth + 1))
    return out


def compact_state(st: dict) -> dict:
    """Compact telemetry + nested slot frames for the prompt."""
    out: dict[str, object] = {}
    for k, v in st.items():
        if k in ("embody", "retina", "retina_seq", "seq", "t_ms"):
            continue
        if isinstance(v, (int, float, bool)):
            out[k] = round(v, 3) if isinstance(v, float) else v
        elif isinstance(v, str) and len(v) <= 80:
            out[k] = v
        elif isinstance(v, dict):
            sub: dict[str, object] = {}
            for sk, sv in list(v.items())[:24]:
                if isinstance(sv, (int, float, bool)):
                    sub[sk] = round(sv, 3) if isinstance(sv, float) else sv
                elif isinstance(sv, str):
                    sub[sk] = sv[:100]
            if sub:
                out[k] = sub
    return out


def quota_ok() -> bool:
    try:
        r = subprocess.run(["agy", "usage", "--json"], capture_output=True, text=True, timeout=15)
        if r.returncode != 0:
            return True
        data = json.loads(r.stdout)
        groups = ((data.get("command") or {}).get("data") or {}).get("groups") or []
        mins = [
            float(b["remaining_fraction"])
            for g in groups if "gemini" in (g.get("name") or "").lower()
            for b in (g.get("buckets") or []) if isinstance(b.get("remaining_fraction"), (int, float))
        ]
        return (not mins) or (min(mins) > QUOTA_FLOOR)
    except Exception:
        return True


def grab_frame(st: dict) -> bool:
    if Image is None:
        return False
    retina_path = str(st.get("retina") or RETINA_ENV or "").strip()
    if not retina_path:
        return False
    p = Path(retina_path)
    if not p.exists():
        return False
    w = int(st.get("w") or 1280)
    h = int(st.get("h") or 720)
    need = HEADER_SIZE + w * h * 3
    raw = p.read_bytes()
    if len(raw) < need:
        return False
    im = Image.frombytes("RGB", (w, h), raw[HEADER_SIZE:need])
    im.resize((min(640, w), min(360, h)), Image.Resampling.LANCZOS).save(IMG_PATH, quality=80)
    return True


def parse_json_obj(text: str) -> dict | None:
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.S).strip()
    if text.startswith("```"):
        text = re.sub(r"^```[a-zA-Z]*\n?", "", text)
        text = re.sub(r"\n?```$", "", text.strip())
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end <= start:
        return None
    try:
        obj = json.loads(text[start : end + 1])
        return obj if isinstance(obj, dict) else None
    except Exception:
        return None


def default_wake_bet(valid_keys: dict[str, object]) -> dict | None:
    if "hud_ok" in valid_keys and "bleeding" in valid_keys:
        return {"guards": ["hud_ok=1", "bleeding=0"], "hold": True, "within": "3m"}
    if "hud_ok" in valid_keys:
        return {"guards": ["hud_ok=1"], "hold": True, "within": "3m"}
    return None


def _guard_holds_now(gs: str, valid_keys: dict[str, object]) -> bool | None:
    """Best-effort check whether a simple guard holds on the current state."""
    m = re.match(r"^(!?)([A-Za-z0-9_.]+)(?:(==|=|!=|>=|<=|>|<)(.+))?$", gs)
    if not m:
        return None
    neg, key, op, rhs = m.groups()
    if key not in valid_keys:
        return None
    val = valid_keys[key]
    if op is None:
        truthy = bool(val)
        return (not truthy) if neg else truthy
    if rhs.startswith("@0"):
        return False
    try:
        fv = float(val)  # type: ignore[arg-type]
        fr = float(rhs)
        if op in ("=", "=="):
            return fv == fr
        if op == "!=":
            return fv != fr
        if op == ">":
            return fv > fr
        if op == ">=":
            return fv >= fr
        if op == "<":
            return fv < fr
        if op == "<=":
            return fv <= fr
    except Exception:
        sv = str(val)
        if op in ("=", "=="):
            return sv in rhs.split("|")
        if op == "!=":
            return sv not in rhs.split("|")
    return None


def sanitize_wake_bet(raw: object, valid_keys: dict[str, object]) -> dict | None:
    if not isinstance(raw, dict):
        return default_wake_bet(valid_keys)
    hold = bool(raw.get("hold", False))
    guards: list[str] = []
    for g in (raw.get("guards") or [])[:4]:
        gs = str(g).strip()
        if not gs or " " in gs:
            continue
        key = re.split(r"[!=<>]", gs, maxsplit=1)[0].lstrip("!")
        if key not in valid_keys:
            continue
        now_ok = _guard_holds_now(gs, valid_keys)
        if hold and now_ok is False:
            # A hold invariant that is already false would immediately miss on tick 1.
            continue
        guards.append(gs)
    if not guards:
        return default_wake_bet(valid_keys)
    if not hold and all(_guard_holds_now(g, valid_keys) is True for g in guards):
        # A goal bet whose guards already all hold would settle immediately on tick 1.
        return default_wake_bet(valid_keys)
    within = str(raw.get("within", "3m")).strip()
    m = DUR_RE.match(within)
    if not m:
        within = "180s"
    else:
        val, unit = int(m.group(1)), m.group(2)
        secs = val if unit == "s" else val * 60
        secs = max(45, min(secs, 360))
        within = f"{secs}s"
    return {"guards": guards, "hold": hold, "within": within}


def sanitize_frame(raw: object, fallback: dict, jline: str, base_claimed: bool) -> dict:
    """Open-ended flat scalar/short-string frame for state.cognition.*."""
    src = raw if isinstance(raw, dict) and raw else fallback
    out: dict[str, object] = {}
    for k, v in list(src.items())[:24]:
        ks = str(k).strip()[:32]
        if not ks or not re.match(r"^[A-Za-z_][A-Za-z0-9_]*$", ks):
            continue
        if isinstance(v, bool):
            out[ks] = 1 if v else 0
        elif isinstance(v, int):
            out[ks] = v
        elif isinstance(v, float):
            out[ks] = round(v, 4)
        elif isinstance(v, str):
            out[ks] = v.strip()[:120]
    if "intent" not in out:
        out["intent"] = str(fallback.get("intent") or "cog/orient")[:64]
    if "note" not in out and jline:
        out["note"] = jline[:120]
    if base_claimed and "base_claimed" in out:
        out["base_claimed"] = 1
    return out


def emit_proposal(frame: dict, wake_bet: dict | None, wake_mind: str = "") -> None:
    prop: dict[str, object] = {"want": 1.0, "acts": [frame]}
    if wake_bet:
        prop["expect"] = wake_bet
    if wake_mind:
        prop["wake_mind"] = wake_mind
    print(json.dumps(prop), flush=True)


def main() -> int:
    raw_in = sys.stdin.read().strip()
    try:
        st = json.loads(raw_in) if raw_in else {}
    except Exception:
        st = {}

    mem = load_view()
    last_frame = mem.get("last_frame") if isinstance(mem.get("last_frame"), dict) else {}
    valid_keys = collect_guard_keys(st)

    if not IS_CLAUDE and not IS_CODEX and not IS_LOCAL and not quota_ok():
        emit_proposal(last_frame or {"intent": "cog/quota-hold"}, default_wake_bet(valid_keys))
        return 0

    has_img = grab_frame(st)
    telem = compact_state(st)
    last_bet = (st.get("embody") or {}).get("last_bet")
    open_intents = run_self("brief", "intent/").strip()[:1800]
    skills = sorted({ln.split("\t", 1)[0] for ln in run_self("view", "graph").splitlines() if "\t" in ln})
    world_views = discover_world_views()

    views_block = ""
    if world_views:
        parts = [f"### view/{k}\n{v}" for k, v in world_views.items()]
        views_block = "Other self views (perception / world models / notes):\n" + "\n\n".join(parts) + "\n\n"

    prompt = (
        f"{SYSTEM_PROMPT}\n\n"
        f"Current time: {datetime.now().strftime('%H:%M:%S')}\n"
        f"Why you woke (previous wake_bet outcome): {json.dumps(last_bet) if last_bet else 'initial boot / fallback'}\n"
        f"Visual snapshot path: {IMG_PATH if has_img else '(none)'}\n"
        f"Live state & slot frames: {json.dumps(telem)}\n"
        f"Available wake_bet guard keys: {json.dumps(sorted(valid_keys.keys()))}\n"
        f"Installed body skills & slots: {json.dumps(skills)}\n"
        f"Current open intents in self:\n{open_intents or '(none)'}\n\n"
        f"{views_block}"
        f"Memory (self view cognition):\n"
        f"  base: {json.dumps(mem.get('base', {}))}\n"
        f"  last_frame: {json.dumps(last_frame)}\n"
        f"  recent journal:\n" + "\n".join(mem.get("journal", [])[-8:]) + "\n"
    )

    try:
        if IS_LOCAL:
            model_id = MODEL.split("/", 1)[1] if "/" in MODEL else MODEL.split(":", 1)[1]
            content: list[dict[str, object]] = [{"type": "text", "text": prompt}]
            if has_img and IMG_PATH.exists():
                b64 = base64.b64encode(IMG_PATH.read_bytes()).decode("ascii")
                content.append({"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}"}})
            body = json.dumps({
                "model": model_id,
                "messages": [{"role": "user", "content": content}],
                "temperature": 0.2,
                "max_tokens": 1600,
                "chat_template_kwargs": {"enable_thinking": False},
            }).encode("utf-8")
            req = urllib.request.Request(
                f"{LOCAL_API.rstrip('/')}/chat/completions",
                data=body,
                headers={"Content-Type": "application/json", "Authorization": "Bearer local"},
            )
            with urllib.request.urlopen(req, timeout=180) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            msg = ((data.get("choices") or [{}])[0].get("message") or {})
            dec = parse_json_obj(str(msg.get("content") or ""))
        elif IS_CODEX:
            cmd = [
                "codex", "exec",
                "--sandbox", "read-only",
                "--ephemeral",
                "--skip-git-repo-check",
                "--json",
                "-m", MODEL,
                "-c", f"model_reasoning_effort={COG_EFFORT}",
                "-c", 'approval_policy="never"',
            ]
            if has_img:
                cmd.extend(["-i", str(IMG_PATH)])
            cmd.append("-")
            r = subprocess.run(cmd, input=prompt, capture_output=True, text=True, timeout=60)
            last_text = ""
            if r.returncode == 0 and r.stdout.strip():
                for ln in r.stdout.splitlines():
                    try:
                        ev = json.loads(ln)
                    except Exception:
                        continue
                    item = ev.get("item")
                    if ev.get("type") == "item.completed" and isinstance(item, dict) and item.get("type") == "agent_message":
                        if item.get("text"):
                            last_text = str(item["text"])
            dec = parse_json_obj(last_text)
        elif IS_CLAUDE:
            cenv = dict(os.environ)
            cenv.pop("CLAUDE_CODE_USE_BEDROCK", None)
            cenv["SELF_RECALL_SKIP"] = "1"
            r = subprocess.run(
                [
                    "claude", "-p",
                    "--model", MODEL,
                    "--output-format", "json",
                    "--dangerously-skip-permissions",
                    "--tools", "Read",
                ],
                input=prompt,
                env=cenv,
                capture_output=True, text=True, timeout=60,
            )
            outer = json.loads(r.stdout) if r.returncode == 0 and r.stdout.strip() else {}
            dec = parse_json_obj(str(outer.get("result", "")))
        else:
            r = subprocess.run(
                [
                    "agy", "--model", MODEL,
                    "--output-format", "json",
                    "--disable-slash-commands",
                    "--dangerously-skip-permissions",
                    "-p", prompt,
                ],
                capture_output=True, text=True, timeout=45,
            )
            outer = json.loads(r.stdout) if r.returncode == 0 and r.stdout.strip() else {}
            dec = parse_json_obj(str(outer.get("response", "")))
    except Exception:
        dec = None

    if not dec:
        emit_proposal(last_frame or {"intent": "cog/fallback"}, default_wake_bet(valid_keys))
        return 0

    base = mem.get("base") or {"claimed": False, "landmark": "", "notes": ""}
    if isinstance(dec.get("base"), dict):
        base = {
            "claimed": bool(dec["base"].get("claimed", False)),
            "landmark": str(dec["base"].get("landmark", ""))[:120],
            "notes": str(dec["base"].get("notes", ""))[:240],
        }
    jline = str(dec.get("journal") or dec.get("scene") or "").strip()[:180]
    stamp = datetime.now().strftime("%H:%M:%S")
    frame = sanitize_frame(dec.get("frame"), last_frame, jline, bool(base.get("claimed")))
    wake_bet = sanitize_wake_bet(dec.get("wake_bet"), valid_keys)

    now = time.time()
    wake_cooldown = float(os.environ.get("EMBODY_WAKE_COOLDOWN_S", "1800"))
    wake_req = str(dec.get("wake_engineer") or "").strip()[:480]
    send_wake = bool(wake_req) and (now - float(mem.get("last_wake_ts", 0.0))) >= wake_cooldown

    events = []
    for item in (dec.get("declare_intents") or [])[:3]:
        if isinstance(item, dict):
            name = str(item.get("name", "")).strip()
            summary = str(item.get("summary", "")).strip()
            desc = str(item.get("description", "")).strip()
            if name.startswith("cog/") and len(name) >= 6 and summary:
                events.append(json.dumps({
                    "name": "intent.declared",
                    "payload": {"name": name, "summary": summary[:120], "description": desc[:500]},
                }))
    for item in (dec.get("close_intents") or [])[:3]:
        if isinstance(item, dict):
            name = str(item.get("name", "")).strip()
            if name.startswith("cog/"):
                events.append(json.dumps({
                    "name": "intent.closed",
                    "payload": {
                        "name": name,
                        "outcome": "completed",
                        "reason": (str(item.get("reason", "")).strip() or "completed")[:200],
                    },
                }))
    thought = {
        "scene": str(dec.get("scene", ""))[:160],
        "journal": f"{stamp} | {jline}" if jline else "",
        "base": base,
        "frame": frame,
        "wake_bet": wake_bet or {},
        "woke": now if send_wake else 0.0,
        "wake_req": wake_req if send_wake else "",
    }
    events.append(json.dumps({"name": "cognition.thought", "payload": thought}))
    run_self("hear", stdin_text="\n".join(events) + "\n")

    emit_proposal(frame, wake_bet, f"COGNITION REQUEST: {wake_req}" if send_wake else "")
    return 0


if __name__ == "__main__":
    sys.exit(main())
