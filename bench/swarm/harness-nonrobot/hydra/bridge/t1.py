from tune import *
J=[('base','bank',{},{}),('base','spsa',{},{}),('base','family',{},{})]
J+=[('base','grid',{},{'N':n,'SLOPE':s}) for n in (9,13,17) for s in (0,.2,.6)]
J+=[('base','gridnear',{},{'N':n,'SLOPE':s}) for n in (13,17,33) for s in (.5,1.)]
J+=[('base',r,{},{'PROBE':p}) for r in ('pair','pair_prior','pair_self') for p in (.02,.03,.04,.06)]
J+=[('base','pair_prior',{},{'SHARP':s}) for s in (.3,3)]
go(J,'base')
