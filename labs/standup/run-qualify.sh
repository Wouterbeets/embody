#!/usr/bin/env bash
# Run the CPU referee separately from the GPU proposer. No live world access.
set -euo pipefail
if (( $# < 2 )); then
  echo 'usage: run-qualify.sh ROOT CPU_PYTHON [qualify options]' >&2
  exit 2
fi
root=$(realpath "$1")
sim=$2
shift 2
[[ $sim = /* && -x $sim && -f $root/rolls.json && -f $root/traps.json && -f $root/kernel/embody.py ]] || exit 2
if [[ ! -d $root/src ]]; then
  mkdir "$root/src"
  cp "$(dirname "$0")"/*.py "$root/src/"
fi
exec systemd-run --user --collect --unit="$(basename "$root")" --working-directory="$root" \
  -p Nice=15 -p MemoryMax=4G -p CPUQuota=500% -p RuntimeMaxSec=2h -p TasksMax=48 \
  -p PrivateNetwork=yes -p PrivateTmp=yes -p NoNewPrivileges=yes -p ProtectSystem=strict \
  -p "ReadWritePaths=$root" -p "StandardOutput=append:$root/referee.log" -p StandardError=inherit \
  -E PYTHONDONTWRITEBYTECODE=1 -E CUDA_VISIBLE_DEVICES= -E OMP_NUM_THREADS=1 -E OPENBLAS_NUM_THREADS=1 \
  -E "HOME=$root" -E "SELF_HOME=$root/home" -E "PYTHONPATH=$root/kernel" \
  "$sim" -uB "$root/src/qualify.py" "$root" "$@"
