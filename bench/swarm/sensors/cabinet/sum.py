import json,glob,sys
for g in sys.argv[1:]:
  for f in sorted(glob.glob(f'out/{g}.json')):
    j=json.load(open(f))
    if 'error' in j: print(f,j['error'][-300:]); continue
    print(j['id'],'HELD' if j['held'] else '','peak',j['peak'],'end',j['end'],'took',j['took'],'falls',j['falls'],[[x if not isinstance(x,list) else x for x in e['payload']['log'][:3]] for e in j['events'] if e.get('name')=='task.miss'])
