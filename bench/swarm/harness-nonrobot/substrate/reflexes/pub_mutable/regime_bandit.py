import json

ARMS = (0, 1, 2, 3)
HAZARD = 0.005
SHIFT_STEPS = (60, 120)
P_HI = 0.95
P_LO = 0.05


def initial():
    return {
        "belief": [0.25, 0.25, 0.25, 0.25],
        "last_t": -1,
    }


def _bayes_step(knowledge, state):
    if not isinstance(state, dict) or state.get("subject") != "bandit":
        return knowledge
    t = state.get("t", -1)
    if t <= knowledge["last_t"]:
        return knowledge
    b = knowledge["belief"]
    last_arm = state.get("last_arm")
    if last_arm is not None and last_arm in ARMS:
        last_ok = bool(state.get("last_ok"))
        stay = 1.0 - HAZARD
        switch = HAZARD / 3.0
        pred = [stay * b[i] + switch * (1.0 - b[i]) for i in ARMS]
        like_hit = P_HI if last_ok else (1.0 - P_HI)
        like_miss = P_LO if last_ok else (1.0 - P_LO)
        post = [pred[i] * (like_hit if i == last_arm else like_miss) for i in ARMS]
        total = sum(post)
        b = [x / total for x in post] if total > 0.0 else [0.25, 0.25, 0.25, 0.25]
    if t in SHIFT_STEPS:
        b = [(1.0 - b[i]) / 3.0 for i in ARMS]
    return {"belief": b, "last_t": t}


def update(knowledge, event):
    if not isinstance(event, dict) or event.get("name") not in ("embody.step", "embody.wake"):
        return knowledge
    payload = event.get("payload")
    if not isinstance(payload, dict):
        return knowledge
    return _bayes_step(knowledge, payload.get("state"))


def answer(knowledge, args=()):
    state = json.loads(args[0])
    if state.get("done"):
        return None
    k = _bayes_step(knowledge, state)
    belief = k["belief"]
    best_arm = max(ARMS, key=lambda i: belief[i])
    return {
        f"arm_{best_arm}": {
            "act": best_arm,
            "expect": {"streak": state["streak"] + 1},
            "within": 1,
            "want": 1.0,
        }
    }
