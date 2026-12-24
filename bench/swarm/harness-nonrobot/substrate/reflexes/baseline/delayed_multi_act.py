import json


def initial():
    return None


def update(knowledge, event):
    return knowledge


def answer(knowledge, args=()):
    state = json.loads(args[0])
    arrived_id = state.get("arrived_id")
    if state.get("done") or arrived_id is None:
        return None
    return {
        f"dispatch_{arrived_id}": {
            "act": arrived_id,
            "expect": {"completed_id": arrived_id},
            "within": 3,
            "want": 1.0,
        }
    }
