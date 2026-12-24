"""Runs the kitchen champion one tick at a time: act(state) -> motor command. The body lives in ./champion with its own kernel,
so a harness version with a different embody.py does not change how the champion settles its own bets."""
import base64, json, os, struct, sys, zlib
from pathlib import Path

TMP = Path("/tmp/champion")
RETINA, SPEC = TMP / "retina.bin", TMP / "spec.json"
HDR, BUSY = "<IIQIIIIQ24s", 1 << 63
body = eye_file = said = None


def see(state):
    """hh's reflex jail shares no file with the world, so the image comes in the state and is put where eye_net.c looks for it."""
    rgb, seq = zlib.decompress(base64.b64decode(state.pop("frame"))), state["retina"]["seq"]
    head = lambda s: struct.pack(HDR, 0x41544552, 1, s, 320, 240, 3, 0, state["tick"] * 2, b"\0" * 24)
    eye_file.seek(0); eye_file.write(head(seq | BUSY) + rgb); eye_file.flush()
    eye_file.seek(0); eye_file.write(head(seq)); eye_file.flush()


def start(state):
    global body, eye_file
    TMP.mkdir(parents=True, exist_ok=True)
    # only the world's first line carries the spec; a body swapped in later reads the copy beside it
    SPEC.write_text(json.dumps(state["spec"]) if "spec" in state else Path(__file__).with_name("spec.json").read_text())
    eye_file = RETINA.open("wb+")
    eye_file.write(b"\0" * (64 + 320 * 240 * 3)); eye_file.flush()
    os.environ["RETINA_PATH"] = str(RETINA)
    for name in ("embody", "self"):           # the harness may have loaded its own
        sys.modules.pop(name, None)
    sys.path.insert(0, str(Path(__file__).resolve().parent / "champion"))
    import robot_core
    robot_core.SPEC_PATHS = (str(SPEC),)
    from motor import Body
    body = Body()


def act(state):
    if body is None:
        start(state)
    if "frame" in state:
        see(state)
    body.observe(state)
    step = body.loop.tick(state, body.propose)
    body.after_step(step)
    return dict((step.get("bet") or {}).get("act") or {}, **note(step))


def note(step):
    """What the body is trying and how its own bets ended, for the harness's log. The world ignores the key."""
    global said
    bet, ended = step.get("bet") or {}, [{k: r[k] for k in ("id", "kept", "failed")} for r in step.get("result") or []]
    if bet.get("id") == said and not ended:
        return {}
    said = bet.get("id")
    return {"note": {"bet": said, "expect": bet.get("expect"), "within": bet.get("within"), "ended": ended}}
