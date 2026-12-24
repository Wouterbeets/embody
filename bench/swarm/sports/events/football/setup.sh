#!/bin/sh
# CPU only: a python 3.11 venv in ~/fb and the G1 of the pinned MuJoCo Menagerie in ~/mujoco_menagerie (or $MENAGERIE).
set -eu
FB=${FB_VENV:-$HOME/fb} MEN=${MENAGERIE:-$HOME/mujoco_menagerie}
PIN=0b8773ab17a2472e819ac366cd9f73d4df352435
if ! ldconfig -p | grep -q libOSMesa; then apt-get update -q >/dev/null; apt-get install -y -q libosmesa6 ffmpeg >/dev/null; fi
if [ ! -d "$MEN/.git" ]; then
  git clone -q --filter=blob:none --no-checkout https://github.com/google-deepmind/mujoco_menagerie "$MEN"
  git -C "$MEN" sparse-checkout set unitree_g1
fi
git -C "$MEN" checkout -q $PIN
command -v uv >/dev/null || pip install -q uv
[ -x "$FB/bin/python" ] || uv venv -q -p 3.11 "$FB"
uv pip install -q -p "$FB/bin/python" mujoco==3.3.7 torch==2.3.1 "numpy<2" imageio imageio-ffmpeg pillow
echo "ready: $FB/bin/python"
