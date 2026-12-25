#!/bin/bash
# offs.sh K "OFF OFF.." K=V..: standing beside the stance, exact eye
K=$1; O=$2; shift 2; cd /root/w
for o in $O; do echo "off $o K$K: $(timeout 200 venv/bin/python fx/stand.py open_microwave $K --err=${E:--.002,-.002,-.01} --off=$o --cap ${C:-22} --v --set "$@" 2>&1 | grep -E "^\{|'stands'|'pinched'" | sed -E "s/.*held.: ([a-z]*).*.s.: ([0-9.]*), .falls.: ([0-9]).*peak.: ([0-9.]*).*tries.: ([0-9]).*/held \1 \2s falls \3 peak \4 tries \5/; s/, 'fl.*//" | tr '\n' ' ' | cut -c1-330)"; done
