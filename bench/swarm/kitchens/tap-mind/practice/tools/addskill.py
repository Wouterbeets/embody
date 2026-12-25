"""addskill.py SKILLS.json TASK < list of skills: replace by id or insert at the front"""
import sys,json
p,task=sys.argv[1:3]; d=json.load(open(p)); new=json.load(sys.stdin)
for s in reversed(new):
    ids=[o["id"] for o in d[task]]
    if s["id"] in ids: d[task][ids.index(s["id"])]=s
    else: d[task].insert(0,s)
open(p,"w").write(json.dumps(d,indent=1)+("\n" if open(p).read().endswith("\n") else ""))
