#!/bin/sh
# CPU only. The football venv (~/fb) and G1 model, the sentence encoder, the published skills at their pinned commit, bubblewrap.
set -eu
cd "$(dirname "$0")"
command -v bwrap >/dev/null || apt-get install -y -q bubblewrap >/dev/null
[ -d ../../../../hypothesis-harness ] || git clone -q https://github.com/wouterbeets/hypothesis-harness ../../../../hypothesis-harness
python3 -c "import pin; print(pin.PIN)"
sh "$(python3 -c 'import pin; print(pin.SPORTS)')/events/football/setup.sh"
uv pip install -q -p "$HOME/fb/bin/python" onnxruntime "tokenizers==0.20.3"
if [ ! -f "$HOME/minilm/x/onnx/model.onnx" ]; then
  mkdir -p "$HOME/minilm/x"
  curl -sSf https://chroma-onnx-models.s3.amazonaws.com/all-MiniLM-L6-v2/onnx.tar.gz | tar xz -C "$HOME/minilm/x"
fi
"$HOME/fb/bin/python" -c "import lean, pitch; pitch._library()"        # compile the servo once, outside the jail
echo ready
