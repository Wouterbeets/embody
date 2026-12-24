import sys,torch,train as T
torch.set_num_threads(4)
d=torch.load(sys.argv[1]); m=T.Net(); m.load_state_dict(d['net']); T.settle(m,T.some(T.Data('/root/w/data'),50)); d['net']=m.state_dict(); torch.save(d,sys.argv[2]); print(d['step'],d['images'])
