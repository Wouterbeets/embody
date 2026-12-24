#!/bin/sh
# Builds everything into $1 (default ~/fm). About two minutes. CPU only, no accounts, no human demonstrations.
set -e
FM=${1:-$HOME/fm}; mkdir -p "$FM/src"; cd "$FM"
apt-get install -y -q libegl1 libosmesa6 libgl1-mesa-dri >/dev/null 2>&1 || { apt-get update -q >/dev/null 2>&1 && apt-get install -y -q libegl1 libosmesa6 libgl1-mesa-dri >/dev/null 2>&1; } || echo 'no GL: scoring works, clips will not'
[ -d v312 ] || uv venv -q -p 3.12 v312
. v312/bin/activate
uv pip install -q 'mujoco==3.4.0' 'numpy>=2,<2.3' scipy jax optax gymnasium==1.4.0 gymnasium-robotics==1.4.3 imageio imageio-ffmpeg \
  dm-robotics-transformations==0.10.0 mujoco-menagerie dm-env dm-tree labmaze lxml pyopengl glfw protobuf pyparsing requests setuptools
uv pip install -q --no-deps dm-control==1.0.36
get() { [ -d "src/$2" ] || { git init -q "src/$2"; git -C "src/$2" fetch -q --depth 1 "https://github.com/$1" "$3"; git -C "src/$2" checkout -q FETCH_HEAD; }; }
get brave-eai/dexjoco dexjoco 64cfa412579f8df27b1a854cd54721b02660f2f0
get huggingface/gym-aloha gym-aloha 6203fac50be47065056b69094e44308972202258
echo "ready: . $FM/v312/bin/activate"
