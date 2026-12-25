"""Trains the eye on the pictures render.py makes; new kitchens are picked up while it runs.
  python train.py --data DIR --out NAME --minutes 60 [--init NAME.pt]
Loss: penalty-reduced focal loss on the class maps; Laplace likelihood for the place in the picture and for depth relative to what was measured nearby;
smooth L1 for normal, long axis and half height. Lidar is simulated here from the picture's own depth: Poisson hits at the Mid-360's density, its range noise,
1 to 15 frames gathered, and none at all in a quarter of the pictures.
"""
import argparse
import json
import math
import queue
import threading
import time
from pathlib import Path

import numpy as np
import torch
import torch.nn.functional as F

from net import CLASSES, FOCAL, K, Net, extras, settle

DEV = {9}                                                              # layouts and styles kept for choosing between nets
WEIGHT = torch.tensor([1, 1, 0.7, 1.5, 2, 1.5, 2, 2, 1.2, 1, 0.7, 1.2, 0.5])
SIZE = {"head": (240, 320), "wrist": (128, 224)}


def lidar_rate():
    """Expected Mid-360 hits per frame (4000 rays) in each 2x2-pixel square of the head picture."""
    def rpy(r, p, y):
        cr, sr, cp, sp, cy, sy = math.cos(r), math.sin(r), math.cos(p), math.sin(p), math.cos(y), math.sin(y)
        return np.array([[cy * cp, cy * sp * sr - sy * cr, cy * sp * cr + sy * sr], [sy * cp, sy * sp * sr + cy * cr, sy * sp * cr - cy * sr], [-sp, cp * sr, cp * cr]])
    w, x, y, z = 0.65925249, 0.25570717, -0.25570717, -0.65925249
    C = np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - w * z), 2 * (x * z + w * y)], [2 * (x * y + w * z), 1 - 2 * (x * x + z * z), 2 * (y * z - w * x)],
                  [2 * (x * z - w * y), 2 * (y * z + w * x), 1 - 2 * (x * x + y * y)]])
    f = FOCAL["head"] / 2
    u, v = np.meshgrid((np.arange(160) + 0.5 - 80) / f, -(np.arange(120) + 0.5 - 60) / f)
    d = np.stack([u, v, -np.ones_like(u)], -1)
    cos = 1 / np.linalg.norm(d, axis=-1)
    q = (d * cos[..., None]) @ C.T @ rpy(math.pi, 0.05112069379091391, 0.0)
    el = np.arcsin(q[..., 2])
    ok = (el > math.radians(-7)) & (el < math.radians(52))
    return torch.tensor(np.where(ok, 4000 / (2 * math.pi * math.radians(59) * np.cos(el)) * cos ** 3 / f ** 2, 0), dtype=torch.float32), torch.tensor(cos, dtype=torch.float32)


class Data:
    def __init__(self, root, dev=False):
        self.mirror, self.mixed = False, {"head": [], "wrist": []}         # mixed: pictures of kitchens in mixed styles
        self.root, self.dev, self.sets, self.seen = Path(root), dev, {"head": [], "wrist": []}, set()
        self.scan()

    def scan(self):
        for d in sorted(self.root.iterdir()):
            if d.name.startswith(".") or d.name in self.seen or not (d / "labels.npz").exists():
                continue
            self.seen.add(d.name)
            l, s, _ = map(int, d.name.split("_"))
            if ({l, s} & DEV != set()) != self.dev:
                continue
            L = np.load(d / "labels.npz")
            for k in self.sets:
                first = len(self.sets[k])
                im = np.load(d / f"{k}.npy", mmap_mode="r")
                lab = L[k].reshape(-1, 14) if L[k].size else np.zeros((0, 14), np.float32)
                cut = np.searchsorted(lab[:, 0], np.arange(len(im) + 1))
                z = np.load(d / f"{k}z.npy", mmap_mode="r")
                self.sets[k] += [(im, z, i, lab[cut[i]:cut[i + 1], 1:], L[k + "_pose"][i]) for i in range(len(im))]
                if int(d.name.split("_")[2]) >= 3000:
                    self.mixed[k] += range(first, len(self.sets[k]))
        return {k: len(v) for k, v in self.sets.items()}

    def batch(self, kind, idx):
        H, W = SIZE[kind]
        rgb, z = np.full((len(idx), H, W, 3), 127, np.uint8), np.full((len(idx), H // 2, W // 2), 45000, np.uint16)
        lab, up, high = [], np.zeros((len(idx), 3), np.float32), np.zeros(len(idx), np.float32)
        for j, i in enumerate(idx):
            im, zz, n, l, pose = self.sets[kind][i]
            a = im[n]
            py, px = (H - a.shape[0]) // 2, (W - a.shape[1]) // 2
            rgb[j, py:py + a.shape[0], px:px + a.shape[1]] = a
            z[j, py // 2:py // 2 + a.shape[0] // 2, px // 2:px // 2 + a.shape[1] // 2] = zz[n]
            l = l.copy()
            l[:, 1] += px
            l[:, 2] += py
            side = 1.0
            if self.mirror and np.random.random() < 0.4:                   # a mirrored kitchen
                rgb[j], z[j], side = rgb[j, :, ::-1].copy(), z[j, :, ::-1].copy(), -1.0
                l[:, 1] = W - l[:, 1]
                l[:, [4, 7]] *= -1
            lab.append(np.concatenate([np.full((len(l), 1), j, np.float32), l], 1))
            up[j], high[j] = pose[6:9] * [side, 1, 1], pose[11]                           # third row of the camera's axes: the world's up seen by the camera
        return kind, torch.from_numpy(rgb), torch.from_numpy(z.astype(np.float32) / 5000), torch.from_numpy(np.concatenate(lab)), torch.from_numpy(up), torch.from_numpy(high)


RATE, COS = lidar_rate()


def measure(kind, z, frames, g=None):
    """What the depth sensors would say: -> sums of inverse depth and counts per 4x4-pixel cell. frames (B): lidar frames gathered; 0 is sensor off."""
    if kind == "head":
        n = torch.poisson(RATE * frames.view(-1, 1, 1), generator=g)
        r = z / COS
        s = 0.03 - 0.01 * ((r - 0.2) / 9.8).clamp(0, 1)
        zz = (r + torch.randn(z.shape, generator=g) * s / n.clamp(min=1).sqrt()) * COS
        n = n * (r > 0.1)
    else:
        zz = z + torch.randn(z.shape, generator=g) * (0.0005 + 0.02 * z * z)
        jump = F.max_pool2d(z[:, None], 3, 1, 1)[:, 0] + F.max_pool2d(-z[:, None], 3, 1, 1)[:, 0]
        n = ((z > 0.07) & (z < 1.0) & (jump < 0.02 + 0.1 * z) & (frames.view(-1, 1, 1) > 0)).float()
    pool = lambda x: F.avg_pool2d(x[:, None], 2) * 4
    return pool(n / zz.clamp(min=0.03)), pool(n)


NOISE = torch.randn(4_000_000)


def colours(rgb, train):
    """0..255 to the network's range; in training with gamma, gain, tint, offset, faded colours and grain, all by table for speed."""
    if not train:
        return (rgb.permute(0, 3, 1, 2).float() / 255 - 0.45) / 0.27
    B, H, W, _ = rgb.shape
    r = lambda lo, hi, c=1: torch.empty(B, 1, c).uniform_(lo, hi)
    x = torch.linspace(0, 1, 256).view(1, 256, 1)
    x = x ** r(0.75, 1.3) * r(0.7, 1.3) * r(0.88, 1.12, 3) + r(-0.06, 0.06)
    x = (x.clamp(0, 1) - 0.45) / 0.27                                      # (B, 256, 3)
    at = rgb.int() + (torch.arange(B).view(-1, 1, 1, 1) * 3 + torch.arange(3)).int() * 256
    y = x.transpose(1, 2).reshape(-1)[at.view(-1)].view(B, H, W, 3)
    keep = torch.empty(B, 1, 1, 1).uniform_(0.5, 1.3)
    y = torch.lerp(y.mean(3, keepdim=True), y, keep)
    k = int(torch.randint(0, 100_000, (1,)))
    g = NOISE[k:k + H * W * 3].view(1, H, W, 3)                            # one sheet of grain per batch, stronger in some pictures than others
    return (y + g * torch.empty(B, 1, 1, 1).uniform_(0, 0.11)).permute(0, 3, 1, 2)


def targets(lab, B, h, w):
    """Class maps, ignore mask, and for every cell the nearest part whose values it should learn."""
    heat, skip = torch.zeros(B, K, h, w), torch.zeros(B, K, h, w, dtype=torch.bool)
    b, c = lab[:, 0].long(), lab[:, 1].long()
    u, v = lab[:, 2] / 4 - 0.5, lab[:, 3] / 4 - 0.5                        # in cells, centre of cell 0 at 0
    iu, iv = u.round().long().clamp(0, w - 1), v.round().long().clamp(0, h - 1)
    near = (lab[:, 4] < 3.0) & ~((lab[:, 4] > 2.2) & ((c >= 4) & (c <= 8)))   # small parts beyond this are neither asked for nor punished
    seen = (lab[:, 12] > 0) & near
    best, own = torch.full((B * h * w,), 9.0), torch.full((B * h * w,), -1, dtype=torch.long)
    for dy in range(-2, 3):
        for dx in range(-2, 3):
            x, y = iu + dx, iv + dy
            ok = (x >= 0) & (x < w) & (y >= 0) & (y < h)
            d2 = (x - u) ** 2 + (y - v) ** 2
            val = torch.exp(-d2 / (2 * 0.8 ** 2))
            if dx == 0 and dy == 0:
                val = torch.ones_like(val)
            s = ok & seen
            heat.view(-1).scatter_reduce_(0, ((b * K + c) * h + y)[s] * w + x[s], val[s], "amax")
            s2 = ok & ~seen
            skip[b[s2], c[s2], y[s2], x[s2]] = True
            if abs(dx) <= 1 and abs(dy) <= 1:
                k = torch.where(s)[0]
                k = k[torch.argsort(d2[k], descending=True)]               # the nearest is written last
                cell = (b[k] * h + y[k]) * w + x[k]
                better = d2[k] < best[cell]
                own[cell[better]], best[cell[better]] = k[better], d2[k][better]
    # several parts may claim one cell: keep the nearest for certain
    return heat, skip, own.view(B, h, w)


def loss_of(heat, reg, ref, lab):
    B, _, h, w = heat.shape
    t, skip, own = targets(lab, B, h, w)
    p = torch.sigmoid(heat).clamp(1e-5, 1 - 1e-5)
    W = WEIGHT.view(1, K, 1, 1)
    pos = t == 1
    lh = torch.where(pos, -W * (1 - p) ** 2 * p.log(), -(1 - t) ** 4 * p ** 2 * (1 - p).log() * ~(skip & ~pos))
    lh = lh.sum() / pos.sum().clamp(min=1)
    b, y, x = torch.where(own >= 0)
    L = lab[own[b, y, x]]
    r = reg[b, :, y, x]
    wt = WEIGHT[L[:, 1].long()]
    wt = wt / wt.sum()
    du, dv = L[:, 2] / 4 - 0.5 - x, L[:, 3] / 4 - 0.5 - y
    sx = r[:, 2].clamp(-5, 2)
    lx = (((r[:, 0] - du).abs() + (r[:, 1] - dv).abs()) * torch.exp(-sx) + 2 * sx)
    dz = torch.log(1 / L[:, 4]) - ref[b, 0, y, x].log()
    sz = r[:, 4].clamp(-6, 1)
    lz = (r[:, 3] - dz).abs() * torch.exp(-sz) + sz
    ln = F.smooth_l1_loss(r[:, 5:8], L[:, 5:8], reduction="none", beta=0.1).sum(1)
    long = L[:, 8:11]
    long = long * torch.where(long[:, :1] + long[:, 1:2] < 0, -1.0, 1.0)
    turned = (long[:, 0] + long[:, 1]).abs() > 0.3 * long.norm(dim=1)      # near the sign's edge there is no right answer
    la = F.smooth_l1_loss(r[:, 8:11], long * 5, reduction="none", beta=0.05).sum(1) * turned + F.smooth_l1_loss(r[:, 11], L[:, 11] * 5, reduction="none", beta=0.05)
    parts = torch.stack([lh, (wt * lx).sum(), (wt * lz).sum(), (wt * ln).sum(), (wt * la).sum()])
    return parts.sum(), parts.detach()


def decode(heat, reg, ref, kind, thr=0.25):
    """-> rows (image, class, score, u, v, depth, spread px, spread log depth, normal, long axis, half)"""
    p = torch.sigmoid(heat)
    peak = (F.max_pool2d(p, 3, 1, 1) == p) & (p > thr)
    b, c, y, x = torch.where(peak)
    r = reg[b, :, y, x]
    z = 1 / (ref[b, 0, y, x] * torch.exp(r[:, 3].clamp(-2, 2)))
    return torch.stack([b.float(), c.float(), p[b, c, y, x], (x + 0.5 + r[:, 0]) * 4, (y + 0.5 + r[:, 1]) * 4, z, torch.exp(r[:, 2]) * 4, torch.exp(r[:, 4]), *r[:, 5:12].T], 1)


@torch.no_grad()
def check(net, data, n=320, frames=10, kinds=("head", "wrist")):
    """Recall at the working threshold, errors sideways and along the ray, and false finds per picture, by class."""
    net.eval()
    out = {}
    for kind in kinds:
        g = torch.Generator().manual_seed(0)
        idx = np.random.default_rng(0).permutation(len(data.sets[kind]))[:n]
        hit, side, deep, bad, tot = [[] for _ in range(K)], [[] for _ in range(K)], [[] for _ in range(K)], np.zeros(K), 0
        for k in range(0, len(idx), 32):
            kd, rgb, z, lab, up, high = data.batch(kind, idx[k:k + 32])
            sw, m = measure(kind, z, torch.full((len(z),), float(frames)), g)
            ex, ref = extras(sw, m, up, high, kind)
            with torch.autocast("cpu", torch.bfloat16):
                h, r = net(colours(rgb, False), ex, kind)
            D = decode(h.float(), r.float(), ref, kind)
            tot += len(z)
            for j in range(len(z)):
                d, l = D[D[:, 0] == j], lab[lab[:, 0] == j]
                for c in range(K):
                    dc, lc = d[d[:, 1] == c], l[l[:, 1] == c]
                    used = torch.zeros(len(dc), dtype=torch.bool)
                    for q in lc:
                        lim = 1.6 if kind == "head" else 0.6
                        e = ((dc[:, 3] - q[2]) ** 2 + (dc[:, 4] - q[3]) ** 2).sqrt() if len(dc) else torch.zeros(0)
                        near = e < 8
                        used |= near
                        if q[12] > 0 and q[4] < lim:
                            ok = bool(near.any())
                            hit[c].append(ok)
                            if ok:
                                i = int(e.argmin())
                                side[c].append(float(e[i] * q[4] / FOCAL[kind]))
                                deep[c].append(float(dc[i, 5] - q[4]))
                    bad[c] += int((~used).sum())
        out[kind] = {CLASSES[c]: dict(n=len(hit[c]), found=round(float(np.mean(hit[c])), 3), side_mm=round(1000 * float(np.median(side[c])), 1) if side[c] else None,
                     deep_mm=round(1000 * float(np.median(np.abs(deep[c]))), 1) if deep[c] else None, bias_mm=round(1000 * float(np.median(deep[c])), 1) if deep[c] else None,
                     false=round(bad[c] / tot, 3)) for c in range(K) if hit[c]}
    net.train()
    return out


def brief(res):
    """One line per kind: class, share found, sideways and depth error (median, mm), false finds per picture."""
    return "\n".join(f"  {k}: " + "  ".join(f"{c} {v['found']:.2f}/{v['side_mm']}/{v['deep_mm']}/{v['false']}" for c, v in r.items()) for k, r in res.items())


def feed(data, bs, q, stop, seed, heads=0.8):
    r = np.random.default_rng(seed)
    while not stop.is_set():
        kind = "head" if r.random() < heads else "wrist"
        pick = r.integers(len(data.sets[kind]), size=bs if kind == "head" else bs + bs // 2)
        new = np.array(data.mixed[kind])
        if len(new) > 2000:                                                # half of what is learnt from comes from mixed styles
            pick = np.where(r.random(len(pick)) < 0.5, r.choice(new, len(pick)), pick)
        q.put(data.batch(kind, pick))


def some(data, n, seed=5):
    """Training pictures as the network meets them, for settling its statistics."""
    r = np.random.default_rng(seed)
    for i in range(n):
        kind = ("head", "wrist")[i % 2]
        _, rgb, z, _, up, high = data.batch(kind, r.integers(len(data.sets[kind]), size=32))
        f = torch.randint(1, 16, (len(z),)).float() * (torch.rand(len(z)) > 0.2)
        yield kind, colours(rgb, True), extras(*measure(kind, z, f), up, high, kind)[0]


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="/root/w/data")
    ap.add_argument("--out", default="eye")
    ap.add_argument("--init")
    ap.add_argument("--minutes", type=float, default=60)
    ap.add_argument("--bs", type=int, default=24)
    ap.add_argument("--lr", type=float, default=2e-3)
    ap.add_argument("--threads", type=int, default=4)
    ap.add_argument("--look", type=float, default=15, help="minutes between taking in new kitchens and checking")
    ap.add_argument("--heads", type=float, default=0.8, help="share of head pictures; 0 grows the wrists' own weights, see export.py")
    a = ap.parse_args()
    torch.set_num_threads(a.threads)
    torch.manual_seed(int(time.time()))
    net = Net().to(memory_format=torch.channels_last)
    if a.init:
        net.load_state_dict(torch.load(a.init)["net"])
    ema = {k: v.clone() for k, v in net.state_dict().items()}
    print("weights", sum(p.numel() for p in net.parameters()), flush=True)
    train, dev = Data(a.data), Data(a.data, dev=True)
    train.mirror = True
    print("train", {k: len(v) for k, v in train.sets.items()}, "dev", {k: len(v) for k, v in dev.sets.items()}, flush=True)
    opt = torch.optim.AdamW(net.parameters(), lr=a.lr, weight_decay=0.02)
    q, stop = queue.Queue(8), threading.Event()
    for s in range(2):
        threading.Thread(target=feed, args=(train, a.bs, q, stop, int(time.time()) + s, a.heads), daemon=True).start()
    t0 = last = saved = time.time()
    step, run, images = 0, torch.zeros(5), 0
    while (now := time.time()) - t0 < a.minutes * 60:
        f = (now - t0) / (a.minutes * 60)
        for gr in opt.param_groups:
            gr["lr"] = a.lr * min(1, (step + 1) / 200) * (0.02 + 0.98 * 0.5 * (1 + math.cos(math.pi * f)))
        kind, rgb, z, lab, up, high = q.get()
        B = len(z)
        frames = torch.randint(1, 16, (B,)).float() * (torch.rand(B) > (0.25 if kind == "head" else 0.12))
        sw, n = measure(kind, z, frames)
        up = F.normalize(up + 0.006 * torch.randn_like(up), dim=1)
        ex, ref = extras(sw, n, up, high + 0.01 * torch.randn(B), kind)
        with torch.autocast("cpu", torch.bfloat16):
            h, r = net(colours(rgb, True).contiguous(memory_format=torch.channels_last), ex.contiguous(memory_format=torch.channels_last), kind)
        loss, parts = loss_of(h.float(), r.float(), ref, lab)
        opt.zero_grad()
        loss.backward()
        torch.nn.utils.clip_grad_norm_(net.parameters(), 5.0)
        opt.step()
        step, images, run = step + 1, images + B, run + parts
        with torch.no_grad():
            k = min(0.998, step / (step + 20))
            for n_, v in net.state_dict().items():
                ema[n_].mul_(k).add_(v, alpha=1 - k) if v.dtype.is_floating_point else ema[n_].copy_(v)
        if step % 50 == 0:
            print(time.strftime("%H:%M:%S"), step, images, f"{images / (time.time() - t0):.0f}/s", (run / 50).numpy().round(3), flush=True)
            run.zero_()
        if time.time() - saved > 300:
            torch.save(dict(net=ema, step=step, images=images, minutes=(time.time() - t0) / 60), a.out + ".pt")
            saved = time.time()
        if time.time() - last > a.look * 60:
            print("data", train.scan(), dev.scan(), flush=True)
            m = Net()
            m.load_state_dict(ema)
            settle(m, some(train, 16))
            print(brief(check(m, dev, 160)), flush=True)
            last = time.time()
    stop.set()
    m = Net()
    m.load_state_dict(ema)
    settle(m, some(train, 100))
    torch.save(dict(net=m.state_dict(), step=step, images=images, minutes=(time.time() - t0) / 60, args=vars(a)), a.out + ".pt")
    dev.scan()
    for fr in (10, 0):
        res = check(m, dev, 480, fr)
        print("lidar frames", fr, "\n" + brief(res), flush=True)
        Path(f"{a.out}.dev{fr}.json").write_text(json.dumps(res, indent=1))
