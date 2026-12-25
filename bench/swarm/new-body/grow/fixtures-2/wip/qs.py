"""qs.py QUEUE_LOG: one line per judged visit"""
import sys,json
for l in open(sys.argv[1]):
    k,_,j=l.partition(" ")
    try: r=json.load(open(f"/tmp/v/{k}/receipt.json"))
    except OSError: print(l[:80].strip()); continue
    E=[json.loads(x) for x in open(f"/tmp/v/{k}/state/events.jsonl")]
    m=[x["payload"] for x in E if x["name"]=="work.miss"]; f=[x["payload"] for x in E if x["name"]=="work.stance"]
    print(k,"HELD %.1f"%r["holds"]["OpenCabinet"]["took_s"] if r["held"] else "missed %.0f"%r["sim_s"],"falls",r["falls"],[(x["side"],x["why"],x.get("drag")) for x in m],"stances",[(x["side"],x["spot"]) for x in f][:3])
