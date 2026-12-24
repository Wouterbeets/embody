import json


def initial():
    return None


def update(knowledge, event):
    return knowledge


def answer(knowledge, args=()):
    state = json.loads(args[0])
    if state.get("done"):
        return None
    angle = state["angle"]
    speed = state["speed"]
    return {
        "pd": {
            "act": -20.0 * angle - 6.0 * speed,
            "expect": {"up": True},
            "within": 1,
            "want": 1.0,
        }
    }
