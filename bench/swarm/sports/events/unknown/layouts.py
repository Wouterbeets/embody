"""Random pole fields and mazes, each from one number. Same size, pole count and corridor width as HumanoidBench's own.

Nothing here is imported by the body. The trial runner builds the world from it; the body only gets what the lidar returns.
"""
import heapq
from pathlib import Path

import numpy as np

from h1 import ASSETS

# ---- poles: 5 cm posts in the same 6 m wide lane, as many per square metre as the benchmark (3.5 in every 6)
LANE, FAR, DENSITY, POLE = 3.0, 24.0, 3.5 / 6, 0.05
ROOM = 0.45                # a layout counts only if the pelvis can pass with this much room to every pole centre and wall
CELL = 1.5                 # maze blocks and corridors


def poles(seed):
    rng = np.random.default_rng([1, seed])
    while True:
        want, out = rng.poisson(DENSITY * (FAR - 1) * 2 * LANE), []
        while len(out) < want:
            p = np.array([rng.uniform(1, FAR), rng.uniform(-LANE + 0.1, LANE - 0.1)])
            if all(np.hypot(*(p - q)) > 0.3 for q in out):
                out.append(p)
        out = np.array(out)
        if crossing(out) is not None:
            return {"kind": "poles", "seed": int(seed), "poles": out.round(3).tolist()}


def crossing(points, room=ROOM, step=0.1, goal=FAR - 2):
    """Length of the shortest way through, or None."""
    xs, ys = np.arange(0, goal + step, step), np.arange(-LANE + room, LANE - room + 1e-6, step)
    X, Y = np.meshgrid(xs, ys, indexing="ij")
    free = (np.hypot(X[..., None] - points[:, 0], Y[..., None] - points[:, 1]).min(-1) > room)
    start = (0, int(np.argmin(np.abs(ys))))
    dist, heap = {start: 0.0}, [(0.0, start)]
    while heap:
        d, (i, j) = heapq.heappop(heap)
        if i == len(xs) - 1:
            return d
        if d > dist[i, j]:
            continue
        for a in (-1, 0, 1):
            for b in (-1, 0, 1):
                n = (i + a, j + b)
                if (a or b) and 0 <= n[0] < len(xs) and 0 <= n[1] < len(ys) and free[n]:
                    e = d + step * np.hypot(a, b)
                    if e < dist.get(n, 1e9):
                        dist[n] = e
                        heapq.heappush(heap, (e, n))
    return None


def maze(seed):
    """3 x 3 rooms on the benchmark's footprint, joined by a random tree plus the odd extra opening. The goal is a room at least
    four rooms' walk from the start, so there are wrong turnings on the way."""
    rng = np.random.default_rng([2, seed])
    while True:
        rooms, seen, links = [(i, j) for i in range(3) for j in range(3)], {(0, 0)}, []
        while len(seen) < 9:
            edge = [(a, b) for a in seen for b in rooms if b not in seen and abs(a[0] - b[0]) + abs(a[1] - b[1]) == 1]
            a, b = sorted(edge)[rng.integers(len(edge))]
            seen.add(b); links.append((a, b))
        for a in rooms:
            for b in rooms:
                if a < b and abs(a[0] - b[0]) + abs(a[1] - b[1]) == 1 and (a, b) not in links and (b, a) not in links and rng.random() < 0.1:
                    links.append((a, b))
        way = {(0, 0): [(0, 0)]}
        queue = [(0, 0)]
        for a in queue:
            for l in links:
                if a in l:
                    b = l[1] if l[0] == a else l[0]
                    if b not in way:
                        way[b] = way[a] + [b]; queue.append(b)
        far = sorted(r for r in rooms if len(way[r]) >= 5)
        if far:
            goal = far[rng.integers(len(far))]
            break
    open_ = {(2 * a, 2 * b) for a, b in rooms} | {(a[0] + b[0], a[1] + b[1]) for a, b in links}
    blocks = [(i * CELL, j * CELL) for i in range(-1, 6) for j in range(-1, 6) if (i, j) not in open_]
    return {"kind": "maze", "seed": int(seed), "blocks": blocks, "goal": [goal[0] * 2 * CELL, goal[1] * 2 * CELL],
            "way": [[a * 2 * CELL, b * 2 * CELL] for a, b in way[goal]]}


def world(layout, robot, tag):
    """Writes the benchmark's own robot file with this layout in place of the course; returns its path."""
    look = 'rgba="0.45 0.5 0.6 1"'
    if layout["kind"] == "poles":
        body = "".join(f'<geom name="pole_r{i}" type="cylinder" pos="{x} {y} 1" size="{POLE} 1" {look}/>' for i, (x, y) in enumerate(layout["poles"]))
        body += "".join(f'<geom name="side_{s}" type="box" pos="20 {s * 3.15} 1" size="20.75 0.15 1" rgba="0.8 0.8 0.8 0.3"/>' for s in (-1, 1))
        body += '<geom name="behind" type="box" pos="-0.6 0 1" size="0.15 3 1" rgba="0.8 0.8 0.8 0.3"/>'
    else:
        h = layout.get("height", 1.2) / 2
        body = "".join(f'<geom name="block_{i}" type="box" pos="{x} {y} {h}" size="0.75 0.75 {h}" {look}/>' for i, (x, y) in enumerate(layout["blocks"]))
        body += f'<site name="goal" pos="{layout["goal"][0]} {layout["goal"][1]} 0.02" type="cylinder" size="0.4 0.01" rgba="0.1 0.8 0.2 0.6"/>'
    base = (ASSETS / f"{robot}_pos_pole.xml").read_text()
    text = base.replace('<include file="../tasks/pole.xml"/>', f"<worldbody>{body}</worldbody>")
    assert text != base
    path = Path(ASSETS) / f"unknown_{robot}_{tag}.xml"
    path.write_text(text)
    return path
