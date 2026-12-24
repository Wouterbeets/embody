from tune import *
J=[]
for ref,rt in (('grid',{'N':13,'SLOPE':0}),('gridnear',{'N':17,'SLOPE':.5}),('family',{})):
    J+=[('forget',ref,{'HALF':h},rt) for h in (8,32,128,512)]
    J+=[('recency-forget',ref,{'HALF':h,'KEEP':k},rt) for h in (32,128) for k in (0.,.4)]
go(J,'variants2')
