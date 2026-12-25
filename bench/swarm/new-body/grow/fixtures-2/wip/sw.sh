# sw.sh LAYOUT TMAX "opts" ... : runs in parallel, prints the key lines
. ./env.sh; L=$1; T=$2; shift 2; i=0
for a in "$@"; do ($PY dbg4.py $L $T $a > /tmp/sw_$i.txt 2>&1)& i=$((i+1)); [ $((i%4)) = 0 ] && wait; done; wait; i=0
for a in "$@"; do echo "== $a"; grep -v "^   (" /tmp/sw_$i.txt | grep -A3 -E "hooked|wide|Error|slipped" | cut -c1-${W:-140}; grep "'open" /tmp/sw_$i.txt; i=$((i+1)); done
