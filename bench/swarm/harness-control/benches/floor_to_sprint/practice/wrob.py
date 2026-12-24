import wopt,json,sys
p=json.load(open(sys.argv[1]))["p"]
r=[wopt.ep(p,T=20,delay=5+13*i) for i in range(int(sys.argv[2]))]
print("reached",sum(x[2]>=2 for x in r),"/",len(r),[(round(x[1],2),x[3]) for x in r])
