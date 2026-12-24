import sys, json, subprocess, importlib.util, pathlib
O=pathlib.Path('/home/user/lab/substrate/out'); B=O/'bench'
s=importlib.util.spec_from_file_location('tasks',B/'tasks.py'); T=importlib.util.module_from_spec(s); s.loader.exec_module(T)
d=json.load(open('/home/user/sci/bench/self_modifying_substrate/runs/helium-bench/results.json'))
def patch(src,diff):
    if not diff.strip(): return src
    p=pathlib.Path('/tmp/subst_patch.py'); p.write_text(src)
    subprocess.run(['patch','-s','-F0',str(p)],input=diff,text=True,check=True); return p.read_text()
def diffbytes(a,b):
    import difflib
    return sum(len(l[1:].encode()) for l in difflib.unified_diff(a.splitlines(True),b.splitlines(True)) if (l[0]=='+' and l[:3]!='+++') or (l[0]=='-' and l[:3]!='---'))
for t,spec in T.TASK_SPECS.items():
    p=O/'reflexes/baseline'/f'{t}.py'; p.parent.mkdir(exist_ok=True); p.write_text(spec['starter_propose'])
for r in d['results']:
    arm='pub_'+r['arm'].lower(); t=r['task']
    src=T.TASK_SPECS[t]['starter_propose']; new=patch(src,r['diffs']['propose.py'])
    assert diffbytes(src,new)==r['bytes_changed']['propose.py'],(t,arm)
    p=O/'reflexes'/arm/f'{t}.py'; p.parent.mkdir(exist_ok=True); p.write_text(new)
    if r['arm']=='MUTABLE':
        k=O/'pub_kernels'/t/'hh'; k.mkdir(parents=True,exist_ok=True)
        for f in('self.py','embody.py'):
            a=(B/f).read_text(); n=patch(a,r['diffs'][f]); assert diffbytes(a,n)==r['bytes_changed'][f]; (k/f).write_text(n)
    print(t,arm,'ok, byte counts match')
