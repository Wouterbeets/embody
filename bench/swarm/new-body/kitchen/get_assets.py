"""Parallel, resumable download of the RoboCasa asset packs the kitchens use. Usage: get_assets.py ROBOCASA_REPO"""
import json, subprocess, sys, zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
A = Path(sys.argv[1]) / "robocasa/models/assets"
L = json.loads((A / "box_links/box_links_assets.json").read_text())
PACKS = {"textures": "textures", "fixtures_lightwheel": "fixtures", "objaverse": "objects/objaverse",
         "objects_lightwheel": "objects/lightwheel",
         "generative_textures": "generative_textures"}   # styles above 12 use generative textures; aigen_objs is not needed
def one(kv):
    key, folder = kv
    done = A / f".done-{key}"
    if done.exists(): return f"{key}: present"
    base, sid = L[key].split("/s/")
    dst = (A / folder).parent; dst.mkdir(parents=True, exist_ok=True)
    z = dst / f"{key}.zip"
    subprocess.run(["curl", "-fsSL", "--retry", "5", "-C", "-", "-o", str(z), f"{base}/shared/static/{sid}.zip"], check=True)
    mb = z.stat().st_size >> 20
    with zipfile.ZipFile(z) as f: f.extractall(dst)
    z.unlink(); done.touch()
    return f"{key}: {mb} MB"
with ThreadPoolExecutor(4) as ex:
    for r in ex.map(one, PACKS.items()): print(r, flush=True)
