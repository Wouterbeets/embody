from tune import *
go([('base','pair_self',{},{'PROBE':p}) for p in (.005,.01,.015,.02,.025)],'probe')
