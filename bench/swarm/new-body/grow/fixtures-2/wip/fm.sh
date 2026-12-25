# fm.sh "KEY=V .." "floor args" K...   four at a time
. ./env.sh; export FKEY="$1"; A="$2"; shift 2
printf '%s\n' "$@" | xargs -P4 -I{} sh -c "$PY floor.py OpenCabinet {} $A -v > /tmp/f_{}.txt 2>&1"
for k in "$@"; do grep -v "    (" /tmp/f_$k.txt | cut -c1-140; done
