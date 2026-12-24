"""What the pen reflex sees and how it answers. Shared by train.py (many hands at once) and body.py (one)."""
import numpy as np

BEAT = 2                  # ticks per decision
SMOOTH = .35              # how far one decision may pull the motor command towards what the network asks


def features(q, pen, last, goal, age):
    """What the network sees. q and pen: newest, two and four decisions ago."""
    now = pen[0][:, 3:]
    return np.concatenate([q[0], (q[0] - q[1]) * 5, (q[0] - q[2]) * 3, (pen[0][:, :3] - [0, -.2, .25]) * 20, now,
                           (pen[0] - pen[1]) * [50, 50, 50, 5, 5, 5], (pen[0] - pen[2]) * [30, 30, 30, 3, 3, 3], last, goal,
                           np.cross(now, goal), (now * goal).sum(1, keepdims=True), age[:, None] / 10], 1).astype(np.float32)


def forward(net, x, xp=np):
    for i in range(0, len(net), 2):
        x = x @ net[i] + net[i + 1]
        if i < len(net) - 2:
            x = xp.tanh(x)
    return x
