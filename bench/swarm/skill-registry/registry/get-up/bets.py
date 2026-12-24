def bets(s):
    if not s["up"]:
        return {"get-up": {"act": "get-up", "expect": {"up": True, "calm": True}, "within": 750}}
    return {}
