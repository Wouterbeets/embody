import sys,json
for l in sys.stdin:
    if l[0]!='{': print(l.strip()[:300]); continue
    r=json.loads(l)
    if 'crash' in r: print(r['layout'],'CRASH',r['crash'][-700:]); continue
    print(r['layout'],r['lang'][:44],'|','HELD %s'%r['held_s'] if r['held'] else '-','up',r['first_up_s'],'falls',r['falls'],'inv',r['invalid'],'err',r['errors'],r['error'] or '','|',r['scene'],'end',r['end'],'ms',r['tick_ms_mean'],'load',r['load_s'],'wall',r['wall_s'])
    print('    ',[e for e in r['events'] if e[2]!='cancelled'][:10])
    if '-t' in sys.argv:
        for t in r['trace']: print('   ',*t)
