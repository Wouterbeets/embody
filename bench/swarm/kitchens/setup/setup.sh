#!/usr/bin/env bash
# RoboCasa G1 kitchen on a fresh CPU-only cloud container. Usage: bash setup.sh   (idempotent; root)
# Needs wouterbeets/embody `science` checked out at $EMBODY, and utexas.box.com, utexas.app.box.com and public.boxcloud.com allowed in the network settings.
set -euo pipefail
HERE=$(dirname "$(readlink -f "$0")")   # before any cd: $0 may be relative
EMBODY=${EMBODY:-/home/user/embody}; SIM=${SIM:-/home/user/sim}
ROBOSUITE=96da5da64584e7ad7ddc10eee4219c18e4f98e62   # branch robosuite-sonic: the only place SonicG1 exists (not in master or PyPI)
ROBOCASA=c95a22ca0fe7e1ff2dadd40111dd7e1360e2eb8b    # branch codex/robocasa-sonic-vla-streaming: main cannot place SonicG1 in a kitchen
mkdir -p "$SIM/repos" "$SIM/dl"; cd "$SIM"
if ! ldconfig -p | grep -q libEGL_mesa || ! command -v bwrap >/dev/null; then
  apt-get update -qq || true; apt-get install -y -qq libegl1 libegl-mesa0 libosmesa6 libgl1 bubblewrap ffmpeg
fi
get() {  # unpacks over an older checkout when the pinned commit changes, which keeps the downloaded assets
  [ "$(cat "repos/$2/.commit" 2>/dev/null)" = "$3" ] && return
  curl -fsSL --retry 3 -o "dl/$2.tgz" "https://codeload.github.com/$1/tar.gz/$3"; mkdir -p "repos/$2"
  tar xzf "dl/$2.tgz" -C "repos/$2" --strip-components=1; rm "dl/$2.tgz"; echo "$3" > "repos/$2/.commit"
}
get ARISE-Initiative/robosuite robosuite $ROBOSUITE & get robocasa/robocasa robocasa $ROBOCASA & wait %1; wait %2
[ -x venv/bin/python ] || uv venv -q --python 3.11 venv
uv pip install -q --python venv/bin/python numpy==2.2.5 numba==0.61.2 scipy==1.15.3 mujoco==3.3.1 Pillow opencv-python-headless pyyaml tqdm termcolor imageio h5py lxml gymnasium "qpsolvers[quadprog]>=4.3.1" easydict requests
uv pip install -q --python venv/bin/python --no-deps -e repos/robosuite -e repos/robocasa
[ "${SKIP_ASSETS:-0}" = 1 ] || venv/bin/python "$HERE/get_assets.py" "$SIM/repos/robocasa"
echo "setup OK"
