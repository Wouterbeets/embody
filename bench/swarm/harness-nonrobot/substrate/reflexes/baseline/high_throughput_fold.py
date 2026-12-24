import json


def initial():
    return {}


def update(knowledge, event):
    if event.get("name") not in ("embody.step", "embody.wake"):
        return knowledge
    st = event.get("payload", {}).get("state", {})
    subject = st.get("subject")
    val = st.get("val")
    if subject is None or val is None:
        return knowledge
    buf = knowledge.get(subject)
    if buf is None:
        buf = []
        knowledge[subject] = buf
    buf.append(val)
    if len(buf) > 8:
        del buf[0]
    return knowledge


def answer(knowledge, args=()):
    state = json.loads(args[0])
    if state.get("done"):
        return None
    subject = state["subject"]
    val = state["val"]
    buf = knowledge.get(subject)
    if buf:
        pred = 1 if (val - (sum(buf) / len(buf))) >= 10.0 else 0
    else:
        pred = 0
    return {
        "classify": {
            "act": pred,
            "expect": {"t": state["t"] + 4},
            "within": 1,
            "want": 1.0,
        }
    }
