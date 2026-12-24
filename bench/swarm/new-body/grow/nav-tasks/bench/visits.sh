# visits.sh JOBFILE LOG: lines "LAYOUT TASKS CAP NAME", two at a time
cd /root/w; xargs -P 2 -L 1 bash visit.sh < $1 > $2 2>&1
