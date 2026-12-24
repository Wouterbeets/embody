#!/bin/bash
# Lays out what the run scripts expect. Run from the repository root, on a machine where /home/user is writable.
#   /home/user/embody              this repository
#   /home/user/swarm/benches       the adapters in this folder
#   /home/user/hypothesis-harness  the unmodified harness (33fc508)
#   /home/user/swarm/versions/     pick (d84542a), control (d84542a plus patches/ 0001 to 0004) and main (73aac72)
#   /home/user/venv                Python with the simulators
set -e
R=$PWD; H=$R/bench/swarm/harness-control; HH=https://github.com/wouterbeets/hypothesis-harness
mkdir -p /home/user/swarm/versions
[ -e /home/user/embody ] || ln -s "$R" /home/user/embody
ln -sfn "$H/benches" /home/user/swarm/benches; ln -sfn "$H/tools" /home/user/swarm/tools
[ -d /home/user/hypothesis-harness ] || git clone -q $HH /home/user/hypothesis-harness
git -C /home/user/hypothesis-harness checkout -q 33fc508
for v in pick control main; do
  [ -d /home/user/swarm/versions/$v ] && continue
  git clone -q $HH /home/user/swarm/versions/$v; git -C /home/user/swarm/versions/$v checkout -q $([ $v = main ] && echo 73aac72 || echo d84542a)
done
git -C /home/user/swarm/versions/control -c user.name=x -c user.email=x@example.com am -q "$H"/patches/000[1-4]*.patch
[ -d /home/user/venv ] || { python3 -m venv /home/user/venv; /home/user/venv/bin/pip install -q mujoco numpy scipy gymnasium-robotics; }
gcc -O3 -march=x86-64-v2 -shared -fPIC -o "$H/benches/pendulum/body/ctl.so" "$H/benches/pendulum/body_src/ctl.c" -lm
echo "ready. The G1 benches also need their own fetch script, see bench/unitree_g1/README.md"
