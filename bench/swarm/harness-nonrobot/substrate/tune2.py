exec(open('tune_bandit.py').read())
for hh in('../../base','../variants/decay'): print(hh,'phase',ev(hh,'phase'))
a=[ev(x,'pub_mutable') for x in('../../base','../variants/decay','pub_kernels/regime_bandit')]; print('pub_mutable reflex on base/decay/pub kernel',a)
print('smart on decay',ev('../variants/decay','smart'))
# stationary cost of forgetting: 4 arms with close win rates, 1000 pulls, 200 runs
import random
def stat(hh,d,ps):
    spec=importlib.util.spec_from_file_location('e',f'{hh}/hh/embody.py'); m=importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    if d is not None: m.DECAY=d
    tot=0
    for s in range(200):
        r=random.Random(s); L=m.Loop(); p=ps[:]; r.shuffle(p); w=0; n=0
        for t in range(1000):
            b=L.tick({'t':t,'n':n},lambda st:{str(a):{'act':a,'expect':{'n':st['n']+1}} for a in range(4)})['bet']
            hit=r.random()<p[b['act']]; n+=hit; w+=hit
        tot+=w/1000
    return round(tot/200,4)
for ps in([.95,.8,.7,.6],[.7,.6,.5,.4],[.95,.05,.05,.05]):
    print('stationary',ps,'lifetime',stat('../../base',None,ps),*[(d,stat('../variants/decay',d,ps)) for d in(.95,.8,.3)])
for h in(.005,.01,.02,.03,.05,.1): print('base smart hazard',h,ev('../../base','smart',h))
for d in(.95,.9,.8,.7,.6,.5,.4,.3,.2,0.): print('decay',d,'baseline',ev('../variants/decay','baseline',None,d),'clean',ev('../variants/decay','clean',None,d))
