"""Layer 0 500 Hz Cortex Edge Detector: haptic contact + spatial-ring corners + guarded retina."""
import json
import math
import os
from pathlib import Path

from prim_spec import DT, clamp

_RCOS = tuple(math.cos(i * math.pi * 0.25) for i in range(8))
_RSIN = tuple(math.sin(i * math.pi * 0.25) for i in range(8))
_RETINA = "/live/retina/retina.bin"
_RETINA_FALLBACK = "/live/retina.bin"
_CALIB = Path(os.environ.get("SELF_HOME", "/state")) / "cortex_edges.json"


class CortexEdgePrim:
    """~3.5 us/tick 500 Hz haptic + spatial-ring edge detector for owns=('cortex',)."""

    def __init__(self):
        self.p_lh = self.p_rh = None
        self.p_vl = self.p_vr = self.p_fn = 0.0
        self.edge_cnt = 0
        self.last_pos = None
        self.has_retina = os.path.exists(_RETINA) or os.path.exists(_RETINA_FALLBACK)
        self.calib = self._load_calib()

    def _load_calib(self):
        try:
            if _CALIB.exists():
                return json.loads(_CALIB.read_text(encoding="utf-8"))
        except Exception:
            pass
        return {}

    def update(self, state, d, q_cmd):
        b, q = state["body"], state["motors"]["q"]
        lh, rh = b["l_hand"], b["r_hand"]
        sfn = float(b["foot_fn"][0]) + float(b["foot_fn"][1])

        # 1. Haptic / contact edge: arm joint stall + hand arrest + foot load impulse
        sl = max(abs(q_cmd[j] - q[j]) for j in range(15, 22))
        sr = max(abs(q_cmd[j] - q[j]) for j in range(22, 29))
        if self.p_lh is not None:
            vl = math.sqrt((lh[0] - self.p_lh[0]) ** 2 + (lh[1] - self.p_lh[1]) ** 2 + (lh[2] - self.p_lh[2]) ** 2) / DT
            vr = math.sqrt((rh[0] - self.p_rh[0]) ** 2 + (rh[1] - self.p_rh[1]) ** 2 + (rh[2] - self.p_rh[2]) ** 2) / DT
        else:
            vl = vr = 0.0
        dvl, dvr, dfn = vl - self.p_vl, vr - self.p_vr, abs(sfn - self.p_fn)
        self.p_lh, self.p_rh = (lh[0], lh[1], lh[2]), (rh[0], rh[1], rh[2])
        self.p_vl, self.p_vr, self.p_fn = vl, vr, sfn

        el = (sl > 0.16 and vl < 0.10) or (sl > 0.10 and dvl < -0.55)
        er = (sr > 0.16 and vr < 0.10) or (sr > 0.10 and dvr < -0.55)
        if el or er:
            self.edge_cnt += 1
            hp = lh if el else rh
            self.last_pos = [round(hp[0], 3), round(hp[1], 3), round(hp[2], 3)]

        # 2. Spatial-ring discontinuity edge detector
        cl = (state.get("spatial") or {}).get("clearance_8")
        mj = af = al = 0.0
        if cl and len(cl) == 8:
            for i in range(8):
                ci = float(cl[i])
                jp = abs(float(cl[(i + 1) & 7]) - ci)
                if jp > mj:
                    mj = jp
                if ci < 0.34:
                    w = (0.34 - ci) * 0.075
                    af -= w * _RCOS[i]
                    al -= w * _RSIN[i]

        d["cortex_stall_l"], d["cortex_stall_r"] = round(sl, 3), round(sr, 3)
        d["cortex_edge_l"], d["cortex_edge_r"] = bool(el), bool(er)
        d["cortex_dfn"], d["cortex_edge_jump"] = round(dfn, 1), round(mj, 3)
        d["cortex_avoid_fwd"], d["cortex_avoid_lat"] = clamp(af, -0.012, 0.012), clamp(al, -0.012, 0.012)
        d["cortex_edge_cnt"] = self.edge_cnt
        d["cortex_ok"] = bool(state.get("valid", True) and (d["upright"] > 0.45 or d["z"] < 0.35))


def scan_retina_edges(path=_RETINA, panel=0, stride=4):
    """Guarded Sobel edge centroid on 960x240 RGB24 retina."""
    if not os.path.exists(path):
        if path == _RETINA and os.path.exists(_RETINA_FALLBACK):
            path = _RETINA_FALLBACK
        else:
            return None
    raw = Path(path).read_bytes()
    if len(raw) < 691200:
        return None
    x0, sx, sy, sw = panel * 320, 0.0, 0.0, 0.0
    for y in range(24, 216, stride):
        row = y * 2880
        for x in range(x0 + 16, x0 + 304, stride):
            i = row + x * 3
            g = abs(raw[i + 3] - raw[i - 3]) + abs(raw[i + 4] - raw[i - 2]) + abs(raw[i + 2880] - raw[i - 2880])
            if g > 75:
                sx += (x - x0) * g; sy += y * g; sw += g
    return {"cx": round(sx / sw, 1), "cy": round(sy / sw, 1), "strength": round(sw / 1e4, 2)} if sw > 0 else None
