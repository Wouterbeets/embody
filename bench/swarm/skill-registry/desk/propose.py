"""The body's reflexes at the desk: do what the mind decided for this request. No decision yet means no bet, and that wakes the mind."""
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
SENSES = {"up": bool, "goal": bool, "line": bool, "ball_moved": float, "moved": float}


def fits(x, v):
    return v.get("min", x) <= x <= v.get("max", x) if isinstance(v, dict) else x == v


def bet(a, state):
    """The mind's answer as a bet of the harness. Raises, and so fails the gate, when the answer can't be used."""
    if a.get("do") in ("ask", "decline"):
        if not str(a.get("say", "")).strip():
            raise ValueError("`say` is missing")
        return {"act": a, "expect": {"answered" if a["do"] == "ask" else "told": True}}
    if a.get("do") != "fetch":
        raise ValueError("`do` must be fetch, ask or decline")
    card = json.loads((HERE / "cards.json").read_text()).get(a.get("skill"))
    if not card:
        raise ValueError(f"no skill named {a.get('skill')!r}")
    if not card["usable"]:
        raise ValueError(f"this body can't use {a['skill']}: {card['why_not']}")
    c = a.get("check")
    if not isinstance(c, dict) or not c or set(c) - set(SENSES):
        raise ValueError(f"`check` must name one or more of {sorted(SENSES)}")
    for k, v in c.items():
        number = lambda x: type(x) in (int, float)
        ok = type(v) is bool if SENSES[k] is bool else number(v) or isinstance(v, dict) and v and set(v) <= {"min", "max"} and all(map(number, v.values()))
        if not ok:
            raise ValueError(f"`check`: {k} can't be {v!r}")
    if all(fits(state["senses"][k], v) for k, v in c.items()):
        raise ValueError("`check` is already true before the skill has run")
    return {"act": a, "expect": c}


def propose(state):
    a = json.loads((HERE / "answers.json").read_text()).get(f"{state['subject']}/{state['turn']}")
    return {f"{state['subject']}/{state['turn']}": bet(a, state)} if a else {}
