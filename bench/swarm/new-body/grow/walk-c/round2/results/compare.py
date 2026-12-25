import json, os
from math import comb
os.chdir(os.path.dirname(os.path.abspath(__file__)))
L=lambda f:{(t['kind'],t['i']):t['ok'] for t in json.load(open(f))['trials'] if t['kind'] not in('push','walk')}
R={b:{**L(f'F_shove_{b}.json'),**L(f'F_arms_{b}.json')} for b in('v1','v2','a')}
for k in('shove_stand','shove_walk','arm_stand','arm_walk','arm_track'):
    K=[x for x in R['v2'] if x[0]==k]
    for o in('v1','a'):
        w=sum(R['v2'][x] and not R[o][x] for x in K); l=sum(R[o][x] and not R['v2'][x] for x in K); n=w+l
        print(k,{b:sum(R[b][x] for x in K) for b in R},'v2 vs',o,w,l,'p',round(min(1,2*sum(comb(n,j) for j in range(min(w,l)+1))/2**n),4))
