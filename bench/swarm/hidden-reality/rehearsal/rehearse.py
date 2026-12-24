import sys; sys.path.insert(0,str(__import__('pathlib').Path(__file__).resolve().parents[1]))
from sim import *; import reality,train,beliefs,learn,calibrate
pool=Pool(); k=int(sys.argv[1]); x0=np.load(sys.argv[2]); N=48
w=reality.world('dev',k); ts=[make_trial(f'x{s}') for s in range(N)]
ev=lambda x: train.score(pool,[x],[w]*N,ts)[0].mean(0).round(3)
print(k,reality.draw('dev',k)['quirks'],'dr',ev(x0),flush=True)
R=reality.Reality('dev',k,30)
o,d=learn.calibrated(pool,R,x0,k,say=lambda s:print(s,flush=True)); R.close()
truth=reality.draw('dev',k); t=np.r_[truth['strength'][:12],min(truth['strength'][12:]),truth['delay'],truth['payload'],truth['payload']*truth['pay_x'],truth['payload']*truth['pay_y'],truth['grip'],truth['stick'],truth['damping']]
for q in d: print(q['tries'],'err',((np.array([v[0] for v in q['belief'].values()])-t)/beliefs.SD).round(1),'mismatch',round(q['mismatch'],2))
for n,x in o.items(): print(k,'cal',n,ev(x),flush=True)
np.save(f'/tmp/cal_{k}.npy',np.array([o[n] for n in o]))
