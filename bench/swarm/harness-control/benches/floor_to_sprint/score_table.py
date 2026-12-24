import json,sys
A={"hr":"hip_roll","hp":"hip_pitch","kn":"knee","hy":"hip_yaw","sr":"shoulder_roll","sp":"shoulder_pitch","sy":"shoulder_yaw","el":"elbow","ap":"ankle_pitch","ar":"ankle_roll","sho_roll":"shoulder_roll","sho_pitch":"shoulder_pitch","sho_yaw":"shoulder_yaw","ank_pitch":"ankle_pitch","ank_roll":"ankle_roll","wri_roll":"wrist_roll"}
for f in sys.argv[1:]:
    for r in json.load(open(f)):
        b=r["bench"]; h=r["harness"]; m=r.get("recovered_map"); 
        print(f.split("/")[-1],"seed",r["seed"],{k:b[k] for k in("stages_done","max_stand_hold_s","uptime_pct","falls","recoveries","fresh_cmd_pct","watchdog_trips","best_sprint_s")},"steps",h["steps"],"kept",h["kept"],"missed",h["missed"],"wakes",h["wakes"],"wall",r["wall_s"],"MB",round(r["log_bytes"]/1e6),b["hh"], {k:b.get(k) for k in ("wear_pct",)})
        if m:
            T=b["ground_truth_map"]; tm=T.get("motor_id_to_name") or T; ok=0; bad=[]
            for j,v in m["motors"].items():
                role,side=v[0],v[1]; t=tm[int(j)]; n=A.get(role,role); tl=t.lower()
                side_ok=side=="C" or tl.startswith({"L":"left","R":"right"}[side]) or tl.startswith(side.lower()+"_") or tl.endswith("_"+side.lower())
                if side_ok and n in tl: ok+=1
                else: bad.append((j,v[:2],t))
            print("   map ok",ok,"/",len(m["motors"]),"not matched:",bad)
