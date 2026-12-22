#!/usr/bin/env bash
# Linux user service. The offline run has no network, GPU or live install channel.
set -euo pipefail
if [[ $# -lt 3 ]]; then
  echo "usage: $0 ROOT SIM_PYTHON FIT_PYTHON [league options]" >&2
  exit 2
fi
root=$(realpath "$1")
sim=$2 fit=$3
shift 3
[[ $sim = /* && $fit = /* && -x $sim && -x $fit && -f $root/rig/kitchen.mjb && -f $root/teacher/rung_roll_supine.py && -f $root/jepa.json ]] || {
  echo 'Need absolute interpreter paths, offline kitchen, teacher with roll rung, and previous jepa.json' >&2
  exit 2
}
if [[ ! -d $root/src ]]; then
  mkdir "$root/src"
  cp "$(dirname "$0")"/*.py "$root/src/"
fi
exec systemd-run --user --collect --unit="$(basename "$root")" --working-directory="$root" \
  -p Nice=15 -p MemoryMax=5G -p CPUQuota=600% -p RuntimeMaxSec=80min -p TasksMax=48 \
  -p PrivateNetwork=yes -p PrivateTmp=yes -p NoNewPrivileges=yes -p ProtectSystem=strict \
  -p "ReadWritePaths=$root" -p "StandardOutput=append:$root/run.log" -p StandardError=inherit \
  -E PYTHONDONTWRITEBYTECODE=1 -E CUDA_VISIBLE_DEVICES= -E OMP_NUM_THREADS=1 -E OPENBLAS_NUM_THREADS=1 \
  -E MKL_NUM_THREADS=1 -E "HOME=$root" "$sim" -B "$root/src/league.py" "$root" --fit "$fit" "$@"
