# many.sh TMAX "opts" L:leaf ... ; one line each
. ./env.sh; T=$1; O=$2; shift 2
printf '%s\n' "$@" | xargs -P 4 -I{} sh -c 'L=${1%:*}; case $1 in *:*) K=${1#*:};; *) K=-1;; esac; '$PY' dbg4.py $L '$T' ONLY=$K '"$O"' > /tmp/m_$1.txt 2>&1' _ {}
for a in "$@"; do echo "$a $(grep -v '^   \|goal' /tmp/m_$a.txt | grep 'open' | cut -c1-150) | $(grep -oE '^[0-9]+ [lr] (front|went under|grip|behind|wide|missed).*' /tmp/m_$a.txt | sed -E "s/^[0-9]+ //; s/[{}'a-z_:]+ (peak rad)/ /; s/peak rad//" | cut -c1-70 | tr '\n' ';')"; done
