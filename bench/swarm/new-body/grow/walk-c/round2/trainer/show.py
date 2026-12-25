import json,sys
rs=[json.loads(l) for l in open(sys.argv[1]+'/log.jsonl')]; rs=[r for r in rs if 'min' in r]; k=int(sys.argv[2])
for r in rs[-1:0:-k][::-1][-12:]: print(' '.join(f"{a}={r[a]:.2f}" for a in('min','samples_M','q','ent','vel','turn','swing','feet','pose','ev','ew','falls_per_min','level','rate_raw','fall_own','fall_walk','still','bias','bias_w')), f"al={r['alpha']:.4f}")
