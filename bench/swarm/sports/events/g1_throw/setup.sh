#!/bin/sh
# One machine, CPU only: python venv in ~/tv and the pinned menagerie G1 in ~/men.
set -eu
PIN=0b8773ab17a2472e819ac366cd9f73d4df352435
if [ ! -d "$HOME/men/unitree_g1" ]; then
  git clone -q --filter=blob:none --sparse https://github.com/google-deepmind/mujoco_menagerie "$HOME/men"
  git -C "$HOME/men" sparse-checkout set unitree_g1
fi
git -C "$HOME/men" checkout -q $PIN
command -v uv >/dev/null || pip install -q uv
[ -x "$HOME/tv/bin/python" ] || uv venv -q -p 3.11 "$HOME/tv"
uv pip install -q -p "$HOME/tv/bin/python" mujoco==4.2.0 numpy scipy cma imageio imageio-ffmpeg pillow
ldconfig -p | grep -q libOSMesa || apt-get install -y -q libosmesa6 >/dev/null
echo "ready: $HOME/tv/bin/python"
