"""The motions: paths built from what the body believes, with named numbers that a search or a sentence can set. cm, degrees, seconds.

    pull          standing                         -> rack out, hand off it, hand at the chest
    take_<kind>   hand at the chest, empty         -> standing, the thing in the hand
    put_<kind>    standing, the thing in the hand  -> the thing at its place on the counter, hand at the chest
"""
import math

import body
from load import BOWL_H, CUP_H, PLATE_T

GRIP = dict(thumb=80, tip=130, finger=-40, bend=-10, hang=0, turn=0)
HAND = {
    "pull": dict(past=3, down=2.7, pitch=51, roll=70, pull=22, knee=48, t_down=2.5, t_pull=1.5),
    "take_plate": dict(depth=6, side=0, pitch=62, roll=0, lean=0, up=10, back=10, knee=35, t_squeeze=.6, t_up=1.3, t_rise=2.2, **GRIP),
    "take_bowl": dict(depth=4, side=0, pitch=62, roll=0, lean=20, up=10, back=10, knee=35, t_squeeze=.6, t_up=1.3, t_rise=2.2, **GRIP),
    "take_cup": dict(depth=2, ahead=0, side=1.5, pitch=65, roll=0, lean=0, up=12, back=12, knee=35, t_squeeze=.6, t_up=1.3, t_rise=2.2, thumb=50, tip=80, finger=-60, bend=-30, hold=45),
    "put_plate": dict(reach=0, aside=-4, roll=-90, height=2, pitch=0, t_over=1.6, t_lower=1., t_wait=.2, back=6, knee=20),
    "put_bowl": dict(reach=0, aside=-4, roll=-90, height=2, pitch=0, t_over=1.6, t_lower=1., t_wait=.2, back=6, knee=20),
    "put_cup": dict(reach=5, aside=2, roll=0, lean=45, height=.5, pitch=-15, t_over=1.6, t_lower=1., t_wait=.2, back=0, knee=20),
}
PLACE = {0: (.76, .47), 1: (.76, .19), 2: (.65, .03)}                 # outer thing, inner plate, cup
CARRY, HOME = (.45, .22, 1.02), (.44, .24, .97)


def hand(kind, p):
    """The hand's open and shut shapes for a thing."""
    return body.OPEN_ROUND if kind == "cup" else body.OPEN_THIN, (0, p["thumb"], p["tip"], p["finger"], p["bend"], p["finger"], p["bend"])


def pull(p, s):
    x, y, z = s["bar"][0] + p["past"] / 100, .05, s["bar"][2] - p["down"] / 100
    end, a = x - p["pull"] / 100, (p["pitch"], p["roll"], 0)
    return [(.7 * p["t_down"], x, y, z + .12, *a, 0), (.3 * p["t_down"], x, y, z, *a, 0), (.4, x, y, z, *a, 1), (p["t_pull"], end, y, z, *a, 1), (.3, end, y, z, *a, 0),
            (.6, end, y, z + .16, *a, 0), (1.4, *HOME, -10, 0, 0, 0)]


def take(t, p, at, s):
    """`t` says kind, size and side; `at` is where its middle is believed to be."""
    y, half = (1, -1)[s["side"]] * at[1] + p["side"] / 100, CUP_H / 2 if t["kind"] == "cup" else t["r"]
    x, z, a = at[0] + p.get("ahead", 0) / 100, at[2] + half - p["depth"] / 100, (p["pitch"], p["roll"], p["lean"])
    up, held = z + p["up"] / 100, (p["pitch"], 0, p["hold"]) if t["kind"] == "cup" else (p["hang"], p["turn"], 0)
    return [(1.4, .33, y, .78, 40, p["roll"], 0, 0), (1., x, y, at[2] + half + .10, *a, 0), (.9, x, y, z, *a, 0), (p["t_squeeze"], x, y, z, *a, 1),
            (p["t_up"], x, y, up, *a, 1), (.8, x - p["back"] / 100, y, up + .02, *a, 1), (p["t_rise"], *CARRY, *held, 1), (.4, *CARRY, *held, 1)]


def put(t, p, taken, place, s):
    """`taken` holds the numbers it was taken with; `place` is where its middle should go."""
    top, flat = s["counter"][2], t["kind"] != "cup"
    a = (p["pitch"] if flat else p["pitch"] + taken["pitch"], p["roll"], 0 if flat else p["lean"])          # a glass is let go as upright as it was taken; a plate lies in the open hand
    x, y, z = place[0] + p["reach"] / 100, place[1] + p["aside"] / 100, top + p["height"] / 100
    if flat:                                                        # its middle lies beyond the pinch, down in the rack, turned by the grip's pitch
        x -= (t["r"] - taken["depth"] / 100) * math.sin(math.radians(taken["pitch"]))
        z += PLATE_T if t["kind"] == "plate" else BOWL_H
    else:
        z += CUP_H - taken["depth"] / 100
    clear, out = .075, x - p["back"] / 100
    return [(1.2, CARRY[0] + .03, CARRY[1], 1.07, max(5, taken["hang"]) if flat else a[0], p["roll"], a[2], 1), (p["t_over"], x, y, z + clear, *a, 1), (p["t_lower"], x, y, z, *a, 1),
            (.05 + p["t_wait"], x, y, z, *a, 1), (.5, x, y, z, *a, 0), (1., out, y, z + (0 if flat else .13), *a, 0), (1.4, *HOME, -10, 0, 0, 0), (.6, *HOME, -10, 0, 0, 0)]

#          name        low  high unit
SHARED = [("side", -4, 3, 1), ("pitch", 25, 88, 8), ("roll", -50, 50, 10), ("lean", -40, 50, 8), ("up", 4, 20, 3), ("back", 0, 20, 3), ("knee", 5, 80, 8),
          ("t_squeeze", .3, 1.4, .15), ("t_up", .7, 2.5, .25), ("t_rise", 1.4, 3.5, .3), ("thumb", 20, 140, 12), ("tip", 40, 190, 15), ("finger", -95, 0, 10), ("bend", -95, 30, 10)]
PUTS = [("reach", -6, 10, 1.2), ("aside", -8, 8, 1.2), ("height", -2, 6, .7), ("pitch", -20, 30, 5), ("t_over", 1., 2.8, .2), ("t_lower", .5, 2., .2), ("t_wait", 0, 1., .15), ("back", 0, 14, 2), ("knee", 0, 60, 8)]
KNOBS = {"take_plate": [("depth", 3, 9, 1), ("hang", 0, 80, 10), ("turn", -100, 100, 15)] + SHARED, "take_bowl": [("depth", 2, 7, 1)] + SHARED, "take_cup": [("depth", 1, 8, .7), ("ahead", -3, 3, .7), ("hold", -20, 80, 10)] + [k if k[0] != "pitch" else ("pitch", 30, 90, 6) for k in SHARED],
         "put_plate": [("roll", -120, 120, 12)] + PUTS, "put_bowl": [("roll", -120, 120, 12)] + PUTS,
         "put_cup": [("roll", -60, 60, 10), ("lean", -20, 80, 10)] + [k if k[0] != "pitch" else ("pitch", -40, 20, 5) for k in PUTS]}
KNOBS.update({f"move_{k}": KNOBS[f"take_{k}"] + [(f"put_{n}", *r) for n, *r in KNOBS[f"put_{k}"]] for k in ("plate", "bowl", "cup")})
HAND.update({f"move_{k}": {**HAND[f"take_{k}"], **{f"put_{n}": v for n, v in HAND[f"put_{k}"].items()}} for k in ("plate", "bowl", "cup")})
