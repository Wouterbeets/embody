# queue.sh TAG CAP K...: two judged visits at a time; one that was killed (no receipt) runs once more
T=$1; C=$2; shift 2
printf "%s\n" "$@" | xargs -P 2 -I{} sh -c "bash /home/user/f2/visit.sh {} $C k{}$T >> /tmp/q$T.txt 2>&1; [ -e /tmp/v/k{}$T/receipt.json ] || bash /home/user/f2/visit.sh {} $C k{}$T >> /tmp/q$T.txt 2>&1"
