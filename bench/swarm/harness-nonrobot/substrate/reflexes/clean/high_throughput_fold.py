"""Own reflex: exact detector kept as a pure fold of the log, written for speed (ring buffer + running sum)."""
import json


def initial():
    return {}


def update(k, event):
    name = event["name"]
    if name == "embody.step" or name == "embody.wake":
        st = event["payload"]["state"]
        rec, val = k.get(st["subject"]), st["val"]
        if rec is None:
            k[st["subject"]] = [[val], val]
        else:
            buf = rec[0]
            buf.append(val)
            rec[1] += val
            if len(buf) > 8:
                rec[1] -= buf.pop(0)
    return k


def answer(k, args=()):
    st = json.loads(args[0])
    if st["done"]:
        return None
    rec = k.get(st["subject"])
    act = 1 if rec and st["val"] - rec[1] / len(rec[0]) >= 10.0 else 0
    return {"classify": {"act": act, "expect": {"t": st["t"] + 4}}}
