#!/usr/bin/env bash
set -euo pipefail

# Restart 262K-ctx Qwen4-35B-A3B llama-server on 8091 and unfreeze (SIGCONT) the paused G1 sim.

LLAMA_OPT="/home/wouter/.local/opt/llama.cpp"
MODEL="/home/wouter/models/Qwen4-35B-A3B-UD-IQ4_XS/Qwen4-35B-A3B-UD-IQ4_XS-00001-of-00002.gguf"
LLAMA_LOG="/tmp/llama-qwen4-maxctx.log"

echo "[1/2] Starting Qwen4-35B-A3B (262K ctx, -np 1, q4_0 KV) on 127.0.0.1:8091..."
if ! curl -sf http://127.0.0.1:8091/health | grep -q '"ok"'; then
    : > "$LLAMA_LOG"
    LD_LIBRARY_PATH="${LLAMA_OPT}/lib:${LD_LIBRARY_PATH:-}" setsid \
        "${LLAMA_OPT}/bin/llama-server" \
        -m "$MODEL" \
        -ngl 999 -fa on --jinja \
        -np 1 -c 262144 \
        -ctk q4_0 -ctv q4_0 \
        -ot per_layer_token_embd=CPU \
        --no-reasoning-preserve \
        --host 127.0.0.1 --port 8091 \
        --alias Qwen4-35B-A3B-UD-IQ4_XS \
        --no-webui </dev/null >"$LLAMA_LOG" 2>&1 &
    for _ in $(seq 1 60); do
        if curl -sf http://127.0.0.1:8091/health | grep -q '"ok"'; then
            break
        fi
        sleep 1
    done
fi

curl -s http://127.0.0.1:8091/v1/models | python3 -c 'import json,sys; d=json.load(sys.stdin)["data"][0]; print("  ready:", d["id"], "n_ctx =", d["meta"]["n_ctx"])'

echo "[2/2] Resuming (SIGCONT) Unitree G1 sim & agent..."
for pid in $(pgrep -f "bench/unitree_g1/run_live.py" 2>/dev/null || true); do
    pgid=$(ps -o pgid= -p "$pid" 2>/dev/null | tr -d ' ')
    [ -n "$pgid" ] && kill -CONT "-${pgid}" 2>/dev/null || true
done
pkill -CONT -f "bench/unitree_g1/world.py" 2>/dev/null || true
pkill -CONT -f "g1-480m-fresh-tree-qwen4-maxctx" 2>/dev/null || true

echo "Resumed! Check status: python3 /home/wouter/embody/bench/unitree_g1/status.py"
