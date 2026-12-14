# Franka Kitchen (`FrankaKitchen-v1`) Live Embodied Benchmark

Standard Gymnasium-Robotics 9-DOF Franka Emika Panda kitchen benchmark (all **7 chained tasks**: `microwave`, `kettle`, `bottom burner`, `top burner`, `light switch`, `slide cabinet`, `hinge cabinet`) wired into `embody` with:

- Real MuJoCo `FrankaKitchen-v1` physics (`12.5 Hz`, `dt = 0.08 s`)
- Tear-free `480x360` RGB24 SHM retina (`/run/robot/retina.bin`, RETA v1 + bit-63 busy bit) compatible with `lessons/vision/embody_vision.h` and `./work/snap.py`
- Realistic per-motor hardware noise across all 9 actuators (`--motor-noise`: factory gain spread `0.82..1.18`, deadband `0.015..0.035`, colored OU noise, zero-torque bias)
- Pre-loaded `self` lessons (`--lessons`: `dual-stack-evo-slot.json` + `visual-cortex-primitives.json`) via real `self learn -`

## Quick Start (Local Qwen4-35B via OpenCode)
```sh
python3 bench/franka_kitchen/run_live.py \
  --harness opencode \
  --model polystrata/qwen4-35b-a3b-abliterated \
  --llamacpp-url http://127.0.0.1:8080/v1 \
  --duration-min 120 --lessons --motor-noise
python3 bench/franka_kitchen/status.py
```
