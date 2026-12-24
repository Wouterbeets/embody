def bets(s):
    if s["up"] and s["ready"]:
        return {"sprint": {"act": "sprint", "expect": {"line": True, "up": True}, "within": 450, "until": {"up": False}}}
    return {}
