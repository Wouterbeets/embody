#!/bin/sh
# One machine, CPU only: python 3.11 venv in ~/hb and the pinned official HumanoidBench checkout in ~/humanoid-bench.
set -eu
HB=${HB_VENV:-$HOME/hb} SRC=${HB_SRC:-$HOME/humanoid-bench}
PIN=cb1189039151c8aadaaa987b442da54383c87fab
if ! ldconfig -p | grep -q libOSMesa; then
  apt-get install -y -q libosmesa6 ffmpeg >/dev/null 2>&1 || { apt-get update -q >/dev/null; apt-get install -y -q libosmesa6 ffmpeg >/dev/null; }
fi
[ -d "$SRC/.git" ] || git clone -q https://github.com/carlosferrazza/humanoid-bench "$SRC"
git -C "$SRC" checkout -q $PIN
command -v uv >/dev/null || pip install -q uv
[ -x "$HB/bin/python" ] || uv venv -q -p 3.11 "$HB"
uv pip install -q -p "$HB/bin/python" gymnasium==0.29.1 mujoco==3.1.6 dm_control==1.0.20 torch==2.3.1 \
  "jax[cpu]==0.4.28" flax==0.8.5 "scipy<1.13" "numpy<2" opencv-python-headless imageio imageio-ffmpeg natsort pillow
# Training only: a newer MuJoCo steps the 4 ms practice physics about twice as fast. Scores come from the venv above.
HBT=${HBT_VENV:-$HOME/hbt}
[ -x "$HBT/bin/python" ] || uv venv -q -p 3.11 "$HBT"
uv pip install -q -p "$HBT/bin/python" mujoco==4.2.0 torch==2.3.1 "numpy<2"
echo "train with: $HBT/bin/python kit/ppo.py ..."
echo "ready: HB_SRC=$SRC $HB/bin/python"
