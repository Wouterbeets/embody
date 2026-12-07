#!/usr/bin/env bash
set -euo pipefail

# Pause the Unitree G1 sim tree (0% CPU) and stop llama-server to free 100% of the RTX 4090 VRAM.
# Pass --stop to terminate the G1 run cleanly instead of pausing it.

MODE="${1:-pause}"

if [ "$MODE" = "--stop" ]; then
    echo "[1/2] Stopping Unitree G1 run cleanly..."
    pkill -TERM -f "bench/unitree_g1/run_live.py" 2>/dev/null || true
    pkill -TERM -f "bench/unitree_g1/world.py" 2>/dev/null || true
else
    echo "[1/2] Freezing (SIGSTOP) Unitree G1 sim & agent processes..."
    for pid in $(pgrep -f "bench/unitree_g1/run_live.py" 2>/dev/null || true); do
        pgid=$(ps -o pgid= -p "$pid" 2>/dev/null | tr -d ' ')
        [ -n "$pgid" ] && kill -STOP "-${pgid}" 2>/dev/null || true
    done
    pkill -STOP -f "bench/unitree_g1/world.py" 2>/dev/null || true
    pkill -STOP -f "g1-480m-fresh-tree-qwen4-maxctx" 2>/dev/null || true
fi

echo "[2/2] Stopping llama-server on 8091 to free RTX 4090 VRAM..."
systemctl --user stop qwen-home.service 2>/dev/null || true
pkill -TERM -f "llama-server.*8091" 2>/dev/null || true
sleep 2

echo "GPU status:"
nvidia-smi --query-gpu=memory.used,memory.total,utilization.gpu --format=csv
echo ""
if [ "$MODE" != "--stop" ]; then
    echo "Paused! Resume anytime with: bash /home/wouter/embody/bench/unitree_g1/resume_qwen_sim.sh"
fi
