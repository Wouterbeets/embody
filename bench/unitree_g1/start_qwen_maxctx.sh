#!/usr/bin/env bash
set -euo pipefail

# 1. Stop previous overnight Unitree G1 run cleanly
echo "[1/4] Stopping previous overnight G1 run..."
pkill -TERM -f "bench/unitree_g1/run_live.py" 2>/dev/null || true
pkill -TERM -f "bench/unitree_g1/world.py.*qwen4-overnight" 2>/dev/null || true
sleep 2

# 2. Pause qwen-home.service so the full 24 GB RTX 4090 is available
echo "[2/4] Pausing qwen-home.service to free VRAM..."
systemctl --user stop qwen-home.service 2>/dev/null || true
pkill -TERM -f "llama-server.*8091" 2>/dev/null || true
sleep 2
nvidia-smi --query-gpu=memory.used,memory.total --format=csv,noheader

# 3. Start Qwen4-35B-A3B with -np 1 + q4_0 KV cache at the largest context that fits in VRAM
echo "[3/4] Starting Qwen4-35B-A3B-UD-IQ4_XS max-context llama-server on 127.0.0.1:8091..."
LLAMA_OPT="${LLAMA_OPT:-$HOME/.local/opt/llama.cpp}"
MODEL="${QWEN_MODEL:-$HOME/models/Qwen4-35B-A3B-UD-IQ4_XS/Qwen4-35B-A3B-UD-IQ4_XS-00001-of-00002.gguf}"
LLAMA_LOG="/tmp/llama-qwen4-maxctx.log"

STARTED_CTX=0
for CTX in 262144 196608 163840 131072; do
    echo "  trying -np 1 -c ${CTX} -ctk q4_0 -ctv q4_0 ..."
    : > "$LLAMA_LOG"
    LD_LIBRARY_PATH="${LLAMA_OPT}/lib:${LD_LIBRARY_PATH:-}" setsid \
        "${LLAMA_OPT}/bin/llama-server" \
        -m "$MODEL" \
        -ngl 999 -fa on --jinja \
        -np 1 -c "$CTX" \
        -ctk q4_0 -ctv q4_0 \
        -ot per_layer_token_embd=CPU \
        --no-reasoning-preserve \
        --host 127.0.0.1 --port 8091 \
        --alias Qwen4-35B-A3B-UD-IQ4_XS \
        --no-webui </dev/null >"$LLAMA_LOG" 2>&1 &
    LPID=$!

    READY=0
    for _ in $(seq 1 60); do
        if ! kill -0 "$LPID" 2>/dev/null; then
            echo "  -c ${CTX} exited early (likely VRAM OOM); trying next size..."
            break
        fi
        if curl -sf http://127.0.0.1:8091/health | grep -q '"ok"'; then
            READY=1
            break
        fi
        sleep 1
    done

    if [ "$READY" -eq 1 ]; then
        STARTED_CTX=$CTX
        echo "  SUCCESS: llama-server (pid=$LPID) healthy at -c ${CTX}!"
        break
    fi
    kill -TERM "$LPID" 2>/dev/null || true
    sleep 2
done

if [ "$STARTED_CTX" -eq 0 ]; then
    echo "ERROR: could not start llama-server; see $LLAMA_LOG"
    exit 1
fi

curl -s http://127.0.0.1:8091/v1/models | python3 -c 'import json,sys; d=json.load(sys.stdin)["data"][0]; print("  /v1/models:", d["id"], "n_ctx =", d["meta"]["n_ctx"])'
nvidia-smi --query-gpu=memory.used,memory.total --format=csv,noheader

# 4. Launch Unitree G1 fresh-tree with 120m wakes and 8192 output reserve
echo "[4/4] Launching Unitree G1 fresh-tree (duration=480m, mind_timeout=120m, output_tokens=8192)..."
setsid env \
    G1_TAG="qwen4-maxctx-${STARTED_CTX}-120m" \
    G1_EMBODY_TREE_BIN="${G1_EMBODY_TREE_BIN:-$(cd "$(dirname "$0")/../.." && pwd)/embody}" \
    python3 "$(cd "$(dirname "$0")" && pwd)/run_live.py" \
        --arm fresh-tree \
        --harness opencode \
        --model llamacpp/Qwen4-35B-A3B-UD-IQ4_XS \
        --llamacpp-url http://127.0.0.1:8091/v1 \
        --seed 1 \
        --duration-min 480 \
        --mind-timeout-m 120 \
        --opencode-output-tokens 8192 \
        --wake-every-s 300 \
        --llm-budget-usd 0 \
    </dev/null >/tmp/g1-qwen-maxctx.log 2>&1 &
GPID=$!
sleep 3
echo "Launched G1 run pid=${GPID}; log: /tmp/g1-qwen-maxctx.log"
cat /tmp/g1-qwen-maxctx.log
echo ""
echo "Check progress anytime with: python3 bench/unitree_g1/status.py"
echo "To restore qwen-home later:  pkill -f 'llama-server.*8091' && systemctl --user start qwen-home.service"
