"""zoom.py RUN BODY OUT X Y Z half scale t1 t2 ... : crop around a world point, using the body's camera model"""
import sys,json,base64,zlib,struct,os
import numpy as np
run,body,out=sys.argv[1:4]; P=[float(v) for v in sys.argv[4:7]]; H=int(sys.argv[7]); sc=int(sys.argv[8]); T=[float(v) for v in sys.argv[9:]]
sys.path.insert(0,body+"/champion"); import robot_core; robot_core.SPEC_PATHS=(body+"/spec.json",)
try: robot_core.RobotModel()
except Exception as e: print(e)
from vision import Camera; from robot_core import Kin
L=[];used=set()
for l in open(run+"/state/events.jsonl"):
    if '"frame"' not in l: continue
    s=json.loads(l)["payload"]["state"]
    hit=[t for t in T if t<=s["t"]<t+.1 and t not in used]
    if not hit: continue
    used.add(hit[0]); b=s["body"]
    c=Camera(Kin(s["motors"]["q"],b["pelvis_quat"],b["pelvis_pos"])).project(P)
    im=np.frombuffer(zlib.decompress(base64.b64decode(s["frame"])),np.uint8).reshape(240,320,3)
    im=np.pad(im,((100,100),(100,100),(0,0)))
    if c is None: print(s["t"],"behind"); u=v=0
    else: u,v=[int(round(max(-50,min(m,q)))) for q,m in ((c[0],370),(c[1],290))]
    print(s["t"],c and [round(x,1) for x in c],"cam",[round(x,2) for x in Camera(Kin(s["motors"]["q"],b["pelvis_quat"],b["pelvis_pos"])).C])
    k=im[100+v-H:100+v+H,100+u-H:100+u+H].repeat(sc,0).repeat(sc,1).copy(); k[-3:]=255;k[:,-3:]=255
    m=H*sc; k[m-1:m+1,m-8:m-3]=(255,0,0); k[m-1:m+1,m+3:m+8]=(255,0,0); L.append(k)
cols=min(5,len(L))
while len(L)%cols: L.append(np.zeros_like(L[0]))
A=np.vstack([np.hstack(L[i:i+cols]) for i in range(0,len(L),cols)]); h,w,_=A.shape
raw=b"".join(b"\0"+A[r].tobytes() for r in range(h)); p=lambda k,d: struct.pack(">I",len(d))+k+d+struct.pack(">I",zlib.crc32(k+d))
open(out,"wb").write(b"\x89PNG\r\n\x1a\n"+p(b"IHDR",struct.pack(">IIBBBBB",w,h,8,2,0,0,0))+p(b"IDAT",zlib.compress(raw))+p(b"IEND",b""))
