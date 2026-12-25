"""sv.py RUN A B [every] : what the body itself logged (act["sv"]) of its attempts, plus its bets. No replay needed. Columns: t skill step time meas want force pelvis margin yaw log"""
import sys,json,math
run,a,b=sys.argv[1],float(sys.argv[2]),float(sys.argv[3]); n=int(sys.argv[4]) if len(sys.argv)>4 else 2; k=0; fr=None
for l in open(run+"/state/events.jsonl"):
    p=json.loads(l)["payload"]
    if not isinstance(p,dict) or "state" not in p: continue
    s=p["state"]
    if s["t"]<a: continue
    if s["t"]>b: break
    if s["task"].get("success") and not k%50: print(s["t"],"SUCCESS held",s["held"])
    x=(p.get("bet") or {}).get("act") or p.get("steer") or {}
    if x.get("note"):
        for e in x["note"]["ended"]: print("%8.2f"%s["t"],"kept  " if e["kept"] else "MISSED",e["id"],"early" if e["failed"] else "")
        print("%8.2f"%s["t"],"tries",x["note"]["bet"])
    v=x.get("sv")
    if v:
        k+=1
        if v[7]!=fr: fr=v[7]; print("   frame",fr)
        if k%n==0: w,X,Y,Z=s["body"]["pelvis_quat"]; print("%7.2f %s s%d t%.2f m%s w%s F%s pel%s mg%.3f yaw%.2f pit%.2f %s"%(s["t"],v[0].replace("faucet_",""),v[1],v[2],v[3],v[4],v[5],v[6],v[8],math.atan2(2*(w*Z+X*Y),1-2*(Y*Y+Z*Z)),math.asin(2*(w*Y-Z*X)),v[9]))
