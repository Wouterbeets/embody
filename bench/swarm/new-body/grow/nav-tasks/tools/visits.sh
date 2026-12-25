# visits.sh JOBFILE LOG: lines "LAYOUT TASKS CAP NAME", two at a time
cd /root/w; [ -n "$3" ] && tail --pid=$3 -f /dev/null; xargs -P ${N:-2} -L 1 bash visit.sh < $1 > $2 2>&1
