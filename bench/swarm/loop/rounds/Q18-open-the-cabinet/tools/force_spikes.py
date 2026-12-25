import tarfile,sys,glob
# first tick with a contact force no arm can make: the simulator blew up
for f in sorted(glob.glob('w9/*.tgz')+glob.glob('b5/*.tgz')+glob.glob('cb/*.tgz')+glob.glob('x?/*.tgz')):
    t=tarfile.open(f); n=next(m for m in t.getnames() if m.endswith('contacts.tsv')); prev=[]; last=-9999
    for l in t.extractfile(n).read().decode().splitlines():
        p=l.split('\t')
        try: k=int(p[0]); F=float(p[5])
        except Exception: continue
        if F>8000 and k>3300 and k-last>1000: print(f,k,F,'after',[q for q in prev[-8:]][::2]); last=k
        prev.append(p[5]+' '+p[6][:50])
        if len(prev)>8: prev.pop(0)
