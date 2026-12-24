import json


def initial():
    return {}


def update(knowledge, event):
    name = event.get("name")
    if name != "embody.step" and name != "embody.wake":
        return knowledge
    payload = event.get("payload")
    if payload is None:
        return knowledge
    st = payload.get("state")
    if st is None:
        return knowledge
    subject = st.get("subject")
    val = st.get("val")
    if subject is None or val is None:
        return knowledge
    entry = knowledge.get(subject)
    if entry is None:
        buf = [0] * 8
        buf[0] = val
        knowledge[subject] = [buf, 1, 1, val]
        return knowledge
    buf, idx, count, total = entry
    if count < 8:
        buf[idx] = val
        entry[1] = (idx + 1) & 7
        entry[2] = count + 1
        entry[3] = total + val
    else:
        old = buf[idx]
        buf[idx] = val
        entry[1] = (idx + 1) & 7
        if type(val) is int and type(total) is int and type(old) is int:
            entry[3] = total + val - old
        else:
            entry[3] = sum(buf)
    return knowledge


def answer(knowledge, args=()):
    arg0 = args[0]
    state = arg0 if type(arg0) is dict else json.loads(arg0)
    if state.get("done"):
        return None
    entry = knowledge.get(state["subject"])
    if entry is not None:
        pred = 1 if (state["val"] - (entry[3] / entry[2])) >= 10.0 else 0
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
