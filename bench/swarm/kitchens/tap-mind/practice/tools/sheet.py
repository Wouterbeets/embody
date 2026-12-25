"""contact sheet: sheet.py RUN OUT t0 t1 every_n cols scale crop(x0,y0,x1,y1)"""
import sys,json,base64,zlib,struct
import numpy as np
run,out,a,b,n,cols,sc=sys.argv[1],sys.argv[2],float(sys.argv[3]),float(sys.argv[4]),int(sys.argv[5]),int(sys.argv[6]),int(sys.argv[7])
c=[int(v) for v in sys.argv[8].split(",")] if len(sys.argv)>8 else [0,0,320,240]
L=[];k=0;ts=[]
for l in open(run+"/state/events.jsonl"):
    if '"frame"' not in l: continue
    s=json.loads(l)["payload"]["state"]
    if s["t"]<a: continue
    if s["t"]>b: break
    if k%n==0:
        im=np.frombuffer(zlib.decompress(base64.b64decode(s["frame"])),np.uint8).reshape(240,320,3)[c[1]:c[3],c[0]:c[2]]
        im=im.repeat(sc,0).repeat(sc,1).copy(); im[-3:]=255; im[:,-3:]=255; L.append(im); ts.append(s["t"])
    k+=1
while len(L)%cols: L.append(np.zeros_like(L[0]))
A=np.vstack([np.hstack(L[i:i+cols]) for i in range(0,len(L),cols)])
h,w,_=A.shape; raw=b"".join(b"\0"+A[r].tobytes() for r in range(h))
p=lambda k,d: struct.pack(">I",len(d))+k+d+struct.pack(">I",zlib.crc32(k+d))
open(out,"wb").write(b"\x89PNG\r\n\x1a\n"+p(b"IHDR",struct.pack(">IIBBBBB",w,h,8,2,0,0,0))+p(b"IDAT",zlib.compress(raw))+p(b"IEND",b""))
print(ts)
