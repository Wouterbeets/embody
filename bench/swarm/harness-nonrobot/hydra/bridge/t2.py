from tune import *
J=[]
for ref,rt in (('grid',{'N':13,'SLOPE':0}),('grid',{'N':13,'SLOPE':.2}),('gridnear',{'N':17,'SLOPE':.5}),('family',{})):
    J+=[('recency',ref,{'KEEP':k},rt) for k in (0.,.3,.6,.85)]
    J+=[('ledger',ref,{},rt)]
go(J,'variants1')
