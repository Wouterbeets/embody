#!/bin/sh
# search.sh OUT SECONDS SIGMA DELAYS [START]
exec nice -n5 /home/user/venv/bin/python -c "
import sys; __file__='opt.py'
s=open('opt.py').read().replace('DL=[0,7,23]\n    out','DL=[$4]\n    out')
sys.argv=['opt_g1','$1','$2','$3']+('$5'.split())
exec(compile(s,'opt.py','exec'))"
