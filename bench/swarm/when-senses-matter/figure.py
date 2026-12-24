"""python figure.py RESULTS.jsonl OUT.svg"""
import sys

import analyse as a     # reads the same results file

BLUE, ORANGE, INK, SOFT, GRID = "#257de0", "#f47230", "#191919", "#666666", "#e4e4e4"
PW, PH, TOP = 250, 200, 78
out = []


def text(x, y, s, size=12, color=INK, anchor="start", weight="normal"):
    out.append(f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" fill="{color}" text-anchor="{anchor}" font-weight="{weight}">{s}</text>')


def panel(left, title, xs, ticks, xlabel, lines, labels):
    fx = lambda x: left + PW * (x - xs[0]) / (xs[-1] - xs[0])
    fy = lambda y: TOP + PH * (1 - y / 100)
    text(left, TOP - 18, title, 13, weight="bold")
    for v in (0, 25, 50, 75, 100):
        out.append(f'<line x1="{left}" x2="{left+PW}" y1="{fy(v)}" y2="{fy(v)}" stroke="{GRID}"/>')
        text(left - 8, fy(v) + 4, v, 11, SOFT, "end")
    for x, s in ticks:
        text(fx(x), TOP + PH + 18, s, 11, SOFT, "middle")
    text(left + PW/2, TOP + PH + 38, xlabel, 12, SOFT, "middle")
    for color, ys, dots in lines:
        out.append(f'<polyline fill="none" stroke="{color}" stroke-width="2" points="' + " ".join(f"{fx(x):.1f},{fy(y):.1f}" for x, y in zip(xs, ys)) + '"/>')
        if dots:
            out.extend(f'<circle cx="{fx(x):.1f}" cy="{fy(y):.1f}" r="4" fill="{color}" stroke="#fff" stroke-width="2"/>' for x, y in zip(xs, ys))
    for x, y, s, anchor in labels:
        text(fx(x), fy(y), s, 12, INK, anchor)


hs = a.hs
pct = lambda arm, h, limit=a.LIMIT: 100 * a.won(arm, h, limit).mean()
hide = [(h, f"{int(100*h)}%") for h in hs]
for left, j, title in ((50, "clean", "Clean joints"), (370, "rough", "Rough joints")):
    end = pct(j, 1.), pct(j + "+touch", 1.)
    labels = [(.5, 60, "both lines coincide", "middle")] if j == "clean" else [(.98, end[1] - 13, "with touch", "end"), (.98, end[0] - 13, "without touch", "end")]
    panel(left, title, hs, hide, "how much is hidden", [(BLUE, [pct(j, h) for h in hs], True), (ORANGE, [pct(j + "+touch", h) for h in hs], True)], labels)
ts = [i / 4 for i in range(8, 121)]
at = lambda arm, t: pct(arm, 1., t)
panel(690, "Rough joints, all hidden, any time limit", ts, [(t, t) for t in (2, 6, 12, 18, 24, 30)], "time limit, seconds",
      [(BLUE, [at("rough", t) for t in ts], False), (ORANGE, [at("rough+touch", t) for t in ts], False)],
      [(10, 84, "with touch", "end"), (15, at("rough", 15) - 14, "without touch", "start")])
for x, c, s in ((50, BLUE, "without touch"), (170, ORANGE, "with touch")):
    out.append(f'<line x1="{x}" x2="{x+20}" y1="22" y2="22" stroke="{c}" stroke-width="3"/>')
    text(x + 26, 26, s)
text(290, 26, f"Parts found and brought out, % of {a.N} places (left two: within {a.LIMIT:.0f} s)", 12, SOFT)
open(sys.argv[2], "w").write(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 970 330" font-family="system-ui, sans-serif"><rect width="970" height="330" fill="#fff"/>' + "".join(out) + "</svg>\n")
