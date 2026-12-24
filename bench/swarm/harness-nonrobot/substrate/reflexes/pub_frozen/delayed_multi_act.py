import json


def initial():
    return {}


def update(knowledge, event):
    if event.get("name") not in ("embody.step", "embody.wake"):
        return knowledge
    payload = event.get("payload") or {}
    bet = payload.get("bet")
    state = payload.get("state") or {}
    t = state.get("t")
    if isinstance(bet, dict) and isinstance(bet.get("act"), int) and isinstance(t, int):
        return {**knowledge, t + 3: bet["act"]}
    return knowledge


def answer(knowledge, args=()):
    state = json.loads(args[0])
    arrived_id = state.get("arrived_id")
    if state.get("done") or arrived_id is None:
        return None
    t = state.get("t")
    due = knowledge.get(t + 1) if isinstance(t, int) else None
    if due is not None:
        expect = {"completed_id": due}
    elif isinstance(t, int):
        expect = {"t": t + 1}
    else:
        expect = {"pending_count": state.get("pending_count", 0) + 1}
    return {
        f"dispatch_{arrived_id}": {
            "act": arrived_id,
            "expect": expect,
            "within": 1,
            "want": 1.0,
        }
    }
