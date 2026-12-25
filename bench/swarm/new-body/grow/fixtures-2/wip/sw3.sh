# sw3.sh "K..." "seeds" cap  "OPTS" ["OPTS" ...]: every kitchen x seed x option, four at a time, one table line per option
. ./env.sh; KS="$1"; SS="$2"; CAP="$3"; shift 3; rm -rf /tmp/sw; mkdir -p /tmp/sw; n=0; : > /tmp/sw/jobs
for o in "$@"; do n=$((n+1)); echo "$o" > /tmp/sw/$n.opt; for s in $SS; do for k in $KS; do echo "FKEY='$o' $PY floor.py OpenCabinet $k --seed $s --cap $CAP -v > /tmp/sw/$n.$k.$s.txt 2>&1" >> /tmp/sw/jobs; done; done; done
xargs -P${P:-4} -d '\n' -I{} sh -c "{}" < /tmp/sw/jobs
for i in $(seq $n); do echo "[$(cat /tmp/sw/$i.opt)] held $(cat /tmp/sw/$i.*.txt | grep -c 'held True') of $(ls /tmp/sw/$i.*.txt | wc -l) | $(cat /tmp/sw/$i.*.txt | grep -o "tipping\|'fell'\|'missed'\|slipped\|went under\|further off\|'behind'" | sort | uniq -c | tr '\n' ' ')"; for s in $SS; do echo "   s$s $(for k in $KS; do grep -h '^Open' /tmp/sw/$i.$k.$s.txt | sed -E 's/.*held (T|F)[a-z]* t ([0-9.]+).*open (\[[^]]*\]).*/\1 \2 \3/' | sed "s/^/K$k:/"; done | tr '\n' ' ')"; done; done
