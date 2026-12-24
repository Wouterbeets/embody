"""The bet of this body: after a change in its telemetry it walks as well as without one. The walker is in walker/."""


def propose(state):
    if state["ok"]:
        return None
    return {"reads_the_new_senses": {"act": "walk", "expect": {"ok": True}}}
