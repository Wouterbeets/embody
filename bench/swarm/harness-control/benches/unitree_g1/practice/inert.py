import json,numpy as np
M=json.load(open('/tmp/g1map.json'))["map"]
S=[json.loads(l)["payload"]["state"] for l in open('/tmp/hhruns/unitree_g1_s1_sysid_hypothesis-harness_s1/state/events.jsonl') if '"embody.' in l[:100] and '"subject":"spine"' in l]
dq=np.array([s["motors"]["dq"] for s in S]); u=np.array([s["motors"]["u"] for s in S]); mt=np.array(S[0]["motors"]["max_tau"])
for j in range(29):
    on=np.where(abs(u[:,j])>.1)[0]
    if len(on)<5: continue
    a=on[0]; k=np.arange(a-1,a+6); acc=np.polyfit(k*.002,dq[k,j],1)[0]; tau=(u[a:a+6,j]*mt[j]).mean()
    print(j,M.get(str(j)),"tau %.1f acc %.0f I_eff %.4f"%(tau,acc,tau/acc), "kd limit(.5*I/.008) %.2f"%(.5*tau/acc/.008))
