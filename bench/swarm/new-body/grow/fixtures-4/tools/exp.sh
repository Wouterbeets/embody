#!/bin/bash
# exp.sh TASK LAYOUTS...   freeze kitchens, two at once
T=$1; shift; printf "%s\n" "$@" | MUJOCO_GL=egl SPEC=/root/w/snap/spec.json xargs -P 2 -I{} /home/user/sim/venv/bin/python /root/w/fx/export_scene.py /root/w/snap $T {} 2>&1 | grep -E "ok|FAILED|Error"
