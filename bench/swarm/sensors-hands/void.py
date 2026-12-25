"""void.py OUT KITCHEN...   Which scenes of PREREG-FIRST.md start beside a hole? Writes OUT/k<kitchen>.json, {seed: sound}, up to three sound seeds a kitchen.

Prints counts only. Run with the simulator's Python; EMBODY names the repository."""
import json
import os
import subprocess
import sys
from pathlib import Path

tool = Path(os.environ.get("EMBODY", "/home/user/embody")) / "bench/swarm/loop/rounds/Q34-many-kitchens/tools/starts.py"
out = Path(sys.argv[1]); out.mkdir(parents=True, exist_ok=True)
for k in sys.argv[2:]:
    sound, seed = {}, 9101
    while sum(sound.values()) < 3 and seed < 9113:
        say = subprocess.run([sys.executable, str(tool), "--count", f"{seed},PickPlaceCounterToSink", k], capture_output=True, text=True).stdout.strip()
        assert say.startswith(("0 of 1 ", "1 of 1 ")), f"kitchen {k} scene {seed}: {say or 'no answer'}"
        sound[seed], seed = say.startswith("0"), seed + 1
    (out / f"k{k}.json").write_text(json.dumps(sound))
    print(f"kitchens checked {len(list(out.glob('k*.json')))}, void starts so far {sum(not v for f in out.glob('k*.json') for v in json.loads(f.read_text()).values())}", flush=True)
