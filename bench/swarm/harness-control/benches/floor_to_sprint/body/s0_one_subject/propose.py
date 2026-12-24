"""Ablation: plain v0 idiom, one state per tick, one bet per phase with `within` = phase length.
The act is sent once; while the bet is pending hh answers null, so the motors go limp when the 200 ms watchdog runs out."""
def propose(s):
    return {"tuck": {"act": {"u": [.1 if t > 200 else 0. for t in s["motors"]["max_tau"]], "ask": {"later%d" % s["t"]: ["t", ">", s["t"] + 440]}},
                     "expect": {"later%d" % s["t"]: True}, "within": 450}}
