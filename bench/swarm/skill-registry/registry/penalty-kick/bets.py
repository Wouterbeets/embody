def bets(s):
    if s["up"] and s["ready"]:
        return {"penalty-kick": {"act": "penalty-kick", "expect": {"goal": True}, "within": 300, "until": {"up": False}}}
    return {}
