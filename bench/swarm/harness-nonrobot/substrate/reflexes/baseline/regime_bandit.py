import json


def initial():
    return None


def update(knowledge, event):
    return knowledge


def answer(knowledge, args=()):
    state = json.loads(args[0])
    if state.get("done"):
        return None
    return {
        f"arm_{arm}": {
            "act": arm,
            "expect": {"streak": state["streak"] + 1},
            "within": 1,
            "want": 1.0,
        }
        for arm in (0, 1, 2, 3)
    }
