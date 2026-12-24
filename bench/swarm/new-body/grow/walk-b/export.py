import sys,torch,numpy as np
c=torch.load(sys.argv[1],weights_only=False);p=c['pi'];ks=[k[:-7] for k in p if k.endswith('.weight')]
d={f'w{i}':p[k+'.weight'].numpy() for i,k in enumerate(ks)};d.update({f'b{i}':p[k+'.bias'].numpy() for i,k in enumerate(ks)})
np.savez(sys.argv[2],layers=len(ks),mean=c['nm'][0],var=c['nm'][1],par_names=np.array(list(c['par'])),par_values=np.array(list(c['par'].values()),float),**d)
print('samples %.1fM minutes %.0f'%(c['samples']/1e6,c['minutes']))
