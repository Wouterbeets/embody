exec(open("dbg5.py").read().split("o=overhead.OpenLeaves.tick")[0])
z=[]
o=overhead.OpenLeaves.tick
def tick(self,st):
    r=o(self,st); a=self.a; z.append((a.meas.O[14][2],self.tip("l")[2],self.tip("r")[2],a.margin)); return r
overhead.OpenLeaves.tick=tick
bench.TMAX=a1
for v in sys.argv[4:]: setattr(bench if v[:3] in("OFF","ONL") else overhead.Steady if v.startswith("SHIFT") else overhead.OpenLeaves,v.split("=")[0],float(v.split("=")[1]))
run_cabinet(L,verbose=False)
z=np.array(z)
print(sys.argv[4:],[f"{k}:{np.ptp(z[k:k+200,1])*1000:.0f}/{np.ptp(z[k:k+200,2])*1000:.0f}mm" for k in range(1400,len(z)-199,200)], "margin",z[1400:,3].min().round(3))
