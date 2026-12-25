#!/bin/bash
# practice.sh LEARNER "LAYOUT:STYLE:SEED ..." : one harness run per scene, one task (TASKS, default OpenDrawer), the body carried from scene to scene.
# A missed bet wakes the mind through mindbox.py; the world waits while it thinks. A scene ends when the task is held or after 600 simulated s.
A=$(dirname "$(readlink -f "$0")"); K=$(dirname "$A"); E=${EMBODY:-/home/user/embody}; S=${SIM:-/home/user/sim}; HH=${HH:-$S/hh-live}; L=$S/learn/$1
export PATH=$S/bin:$PATH; mkdir -p "$L"; n=$(ls -d "$L"/[0-9]* 2>/dev/null | wc -l)
if [ ! -d "$L/body" ]; then
  mkdir -p "$L/body"; cp -r "${START:-$E/bench/kitchen60/runs/2-unknown-k54/body}" "$L/body/champion"; cp "$K/hh-adapter/champion_shim.py" "$A/propose.py" "$A/spec.json" "$L/body/"
fi
for scene in $2; do
  IFS=: read -r lay sty seed <<< "$scene"; n=$((n + 1)); D=$L/$(printf %02d $n)-l$lay-s$sty-$seed; mkdir -p "$D"; cp -r "$L/body" "$D/body"; ln -sfn "$D" "$L/now"
  (cd "$HH" && ./bin/hh run "$K/hh-adapter/kitchen_world.py" --dir "$D" --json --timeout 7200 --reflex-timeout 30 --world-python $S/venv/bin/python \
    --world-ro $S:$S --world-overlay $S/repos:$S/repos --world-ro $E:$E --world-ro /root/.local/share/uv:/root/.local/share/uv \
    --world-env MUJOCO_GL=egl --world-env OMP_NUM_THREADS=1 --world-env NUMBA_CACHE_DIR=/tmp/nb --world-env KW_VISIT=$S/visit_frozen.py \
    --world-env KW_LAYOUT=$lay --world-env KW_STYLE=$sty --world-env KW_SEED=$seed --world-env KW_TASKS=${TASKS:-OpenDrawer} --world-env KW_CAP_S=${CAP:-600} \
    -- python3 "$E/bench/swarm/harness-control/tools/mindbox.py" serve) > "$D/run.log" 2>&1
  tail -n1 "$D/state/events.jsonl" | python3 -c "import json,sys;print(json.dumps(json.loads(sys.stdin.read())['payload']['state'].get('receipt')))" > "$D/receipt.json"
  rm -rf "$L/body"; cp -r "$D/body" "$L/body"; touch "$D/finished"
done
touch "$L/all_done"
