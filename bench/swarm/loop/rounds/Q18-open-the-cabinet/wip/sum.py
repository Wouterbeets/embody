import json,glob,sys
for g in sys.argv[1:]:
  for f in sorted(glob.glob(f'/home/user/q18/out/{g}.json')):
    j=json.load(open(f))
    if 'error' in j: print(f,j['error'][-300:]); continue
    print(j['id'],'held' if j['held'] else '','peak',j.get('peak'),'end',j.get('end'),'took',j.get('took'),'falls',j['falls'],[e['payload']['log'] for e in j['events'] if e.get('name')=='task.miss'])
