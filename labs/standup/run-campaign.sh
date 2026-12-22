#!/usr/bin/env bash
set -euo pipefail
if (( $# < 3 )); then
  echo 'usage: run-campaign.sh ROOT SIM_PYTHON FIT_PYTHON [campaign options]' >&2
  exit 2
fi
root=$(realpath "$1")
sim=$2 fit=$3
shift 3
[[ $sim = /* && $fit = /* && -x $sim && -x $fit && -f $root/traps.json && -f $root/kernel/embody.py && -f $root/kernel/self.py && -f $root/kernel/local.py ]] || {
  echo 'Need absolute interpreters, reconstructed traps and frozen kernel files' >&2
  exit 2
}
if [[ ! -d $root/src ]]; then
  mkdir "$root/src"
  cp "$(dirname "$0")"/*.py "$root/src/"
fi
exec systemd-run --user --collect --unit="$(basename "$root")" --working-directory="$root" \
  -p Nice=15 -p MemoryMax=5G -p CPUQuota=600% -p RuntimeMaxSec=4h -p TasksMax=48 \
  -p PrivateNetwork=yes -p PrivateTmp=yes -p NoNewPrivileges=yes -p ProtectSystem=strict \
  -p "ReadWritePaths=$root" -p "StandardOutput=append:$root/run.log" -p StandardError=inherit \
  -E PYTHONDONTWRITEBYTECODE=1 -E CUDA_VISIBLE_DEVICES= -E OMP_NUM_THREADS=1 -E OPENBLAS_NUM_THREADS=1 \
  -E MKL_NUM_THREADS=1 -E "HOME=$root" -E "SELF_HOME=$root/home" -E "PYTHONPATH=$root/kernel" \
  "$sim" -B "$root/src/campaign.py" "$root" --fit "$fit" "$@"
