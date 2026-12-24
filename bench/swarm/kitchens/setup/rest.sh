#!/bin/bash
# rest.sh KITCHEN FIRST: the tasks from number FIRST (1-8) on, with the same scenes the full visit would have used
E=${EMBODY:-/home/user/embody}; B=$E/bench/kitchen60/runs/2-unknown-k54/body; T=(OpenDrawer CloseDrawer TurnOnSinkFaucet StartCoffeeMachine OpenMicrowave TurnOnMicrowave OpenCabinet PickPlaceCounterToSink)
i=$(($2-1)); t=$(IFS=,; echo "${T[*]:i}"); n=k$(printf %02d $1)-from$2; cd /home/user/runs
MUJOCO_GL=egl exec /home/user/sim/venv/bin/python $E/bench/swarm/kitchens/setup/visit.py --body $B --layout $1 --seed $((777+100*i)) --tasks $t --out /home/user/runs/$n > $n.log 2>&1
