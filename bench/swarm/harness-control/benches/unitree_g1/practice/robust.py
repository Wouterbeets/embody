import opt,json,sys
p=json.load(open(sys.argv[1]))['p']; n=int(sys.argv[2])
r=[opt.ep(p,T=9,delay=3+11*i) for i in range(n)]
print("stood",sum(x[2]>0 for x in r),"/",n,[round(x[1],1) for x in r])
