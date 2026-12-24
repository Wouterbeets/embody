#!/bin/bash
# go.sh TAG BUILD "KITCHENS" "a b c" [secs]: rebuild i6, queue variants, wait, print
cd /home/user/q18
python3 -c "
from var import var
var('i6',1.5,1,da=5.,dw=6.)" && python3 $2 i6 || exit 1
rm -f out/$1?-*; n=0
for c in $4; do for k in $3; do python3 job.py $1$c i6 $k one_$c ${5:-24}; n=$((n+1)); done; done
for i in $(seq ${W:-13}); do [ $(ls out/$1?-*.json 2>/dev/null | wc -l) = $n ] && break; sleep 8; done; python3 sum.py "$1?-*"
