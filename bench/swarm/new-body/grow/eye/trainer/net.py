"""The network and what it is fed. Training only; eye.py holds the same thing in numpy."""
import math

import torch
import torch.nn as nn
import torch.nn.functional as F

CLASSES = ("drawer_handle", "door_handle", "appliance_handle", "mw_handle", "mw_start", "mw_stop", "coffee_button",
           "lever", "spout", "sink", "sink_corner", "object", "door")
K = len(CLASSES)
OUT = 13                                       # shift 2, its spread, depth, its spread, normal 3, long half axis 3, half height, spare
EXTRA = 10
FOCAL = {"head": 120 / math.tan(math.radians(89.24112750655473) / 2), "wrist": 60 / math.tan(math.radians(58.0) / 2)}
PRIOR = {"head": 1 / 1.3, "wrist": 1 / 0.3}    # inverse depth assumed where nothing was measured


class Norm(nn.Module):
    """Batch norm with one scale and offset but separate statistics for head and wrist pictures: they look too different to share an average."""
    kind = "head"

    def __init__(s, c):
        super().__init__()
        s.weight, s.bias = nn.Parameter(torch.ones(c)), nn.Parameter(torch.zeros(c))
        s.head, s.wrist = nn.BatchNorm2d(c, affine=False), nn.BatchNorm2d(c, affine=False)

    def forward(s, x):
        b = getattr(s, Norm.kind)
        if s.training:
            b.num_batches_tracked += 1
        return F.batch_norm(x, b.running_mean, b.running_var, s.weight, s.bias, s.training, b.momentum, b.eps)


class CB(nn.Sequential):
    def __init__(s, a, b, k=3, stride=1, dil=1):
        super().__init__(nn.Conv2d(a, b, k, stride, (k - 1) // 2 * dil if k != 4 else 1, dil, bias=False), Norm(b))


class Block(nn.Module):
    def __init__(s, c, dil=1):
        super().__init__()
        s.a, s.b = CB(c, c // 2, 3, 1, dil), CB(c // 2, c, 1)

    def forward(s, x):
        return F.relu(x + s.b(F.relu(s.a(x))))


class Net(nn.Module):
    def __init__(s, c=48):
        super().__init__()
        s.s1, s.s2 = CB(3, 24, 4, 2), CB(24, c, 3, 2)
        s.ex = CB(EXTRA, c, 1)
        s.b4 = nn.Sequential(Block(c))
        s.d8 = CB(c, 2 * c, 3, 2)
        s.b8 = nn.Sequential(Block(2 * c), Block(2 * c))
        s.d16 = CB(2 * c, 4 * c, 3, 2)
        s.b16 = nn.Sequential(Block(4 * c), Block(4 * c, 2), Block(4 * c, 3), Block(4 * c))
        s.u8, s.l8, s.c8 = CB(4 * c, 2 * c, 1), CB(2 * c, 2 * c, 1), Block(2 * c)
        s.u4, s.l4, s.c4 = CB(2 * c, c, 1), CB(c, c, 1), nn.Sequential(Block(c), Block(c))
        s.h1, s.r1 = CB(c, 2 * c, 3), CB(c, 2 * c, 3)
        s.heat, s.reg = nn.Conv2d(2 * c, K, 1), nn.Conv2d(2 * c, OUT, 1)
        nn.init.constant_(s.heat.bias, -4.6)
        nn.init.normal_(s.reg.weight, 0, 0.01)
        nn.init.zeros_(s.reg.bias)

    def forward(s, rgb, ex, kind):
        Norm.kind = kind
        x = F.relu(s.s2(F.relu(s.s1(rgb))))
        x4 = s.b4(F.relu(x + s.ex(ex)))
        x8 = s.b8(F.relu(s.d8(x4)))
        x16 = s.b16(F.relu(s.d16(x8)))
        y = s.c8(F.relu(F.interpolate(s.u8(x16), scale_factor=2) + s.l8(x8)))
        y = s.c4(F.relu(F.interpolate(s.u4(y), scale_factor=2) + s.l4(x4)))
        return s.heat(F.relu(s.h1(y))), s.reg(F.relu(s.r1(y)))


def box(x, r):
    return F.avg_pool2d(x, 2 * r + 1, 1, r, count_include_pad=True) * (2 * r + 1) ** 2


def extras(sw, n, up, high, kind):
    """sw, n: (B,1,h,w) sum of inverse depth and number of depth points per 4x4 cell. up (B,3): the world's up in camera axes. high (B): camera height.
    -> what the network is told besides colour, and the inverse depth its own depth is relative to."""
    B, _, h, w = n.shape
    n1, n3 = box(n, 1), box(n, 4)
    w1, w3 = box(sw, 1) / n1.clamp(min=1e-6), box(sw, 4) / n3.clamp(min=1e-6)
    tot = n.sum((2, 3), keepdim=True)
    prior = torch.full_like(tot, PRIOR[kind])
    wg = torch.where(tot > 20, sw.sum((2, 3), keepdim=True) / tot.clamp(min=1e-6), prior)
    w3 = torch.where(n3 >= 3, w3, wg)
    ref = torch.where(n1 >= 4, w1, w3)
    w0 = torch.where(n > 0, sw / n.clamp(min=1e-6), ref)
    f = FOCAL[kind] / 4
    x = ((torch.arange(w) + 0.5 - w / 2) / f).view(1, 1, 1, w).expand(B, 1, h, w)
    y = (-(torch.arange(h) + 0.5 - h / 2) / f).view(1, 1, h, 1).expand(B, 1, h, w)
    rise = up[:, 0].view(B, 1, 1, 1) * x + up[:, 1].view(B, 1, 1, 1) * y - up[:, 2].view(B, 1, 1, 1)
    hc = high.view(B, 1, 1, 1).expand(B, 1, h, w)
    ex = torch.cat([ref.log(), torch.log1p(n1) / 3, (w0 / ref - 1).clamp(-1, 1) * 3, torch.log1p(n), (w3 / ref - 1).clamp(-1, 1) * 3,
                    rise, hc, x, y, torch.full_like(n, float(kind == "wrist"))], 1)
    return ex, ref


@torch.no_grad()
def settle(net, batches):
    """Statistics as the finished weights see them: plain averages over some training pictures. batches: (kind, rgb, extras)"""
    norms = [m for m in net.modules() if isinstance(m, nn.BatchNorm2d)]
    keep = [m.momentum for m in norms]
    net.train()
    count = {"head": 0, "wrist": 0}
    for kind, rgb, ex in batches:
        count[kind] += 1
        for m in norms:
            m.momentum = 1 / count[kind]
        with torch.autocast("cpu", torch.bfloat16):
            net(rgb, ex, kind)
    for m, k in zip(norms, keep):
        m.momentum = k
    net.eval()
