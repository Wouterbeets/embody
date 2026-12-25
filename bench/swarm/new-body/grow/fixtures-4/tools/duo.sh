#!/bin/bash
# duo.sh TAG BODY CAP "TASK LAYOUT" ...: judged visits of the merged body, two at once
G=$1; B=$2; C=$3; shift 3; mkdir -p /root/w/rr/$G; cd /root/w/rr/$G; rm -rf body-used; cp -r $B body-used
printf "%s\n" "$@" | xargs -P 2 -L1 bash -c 'rm -rf $0-$1; timeout 1500 /root/w/fx/real.sh $0 $1 '$C' /root/w/rr/'$G'/$0-$1 /root/w/rr/'$G'/body-used > /dev/null 2>&1'
