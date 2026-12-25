"""join.py OURS CABINET CHAMPION OUT: three-way merge with the known clashes resolved; anything new stops it."""
import re,sys,subprocess,shutil,json
from pathlib import Path
ours,cab,C,out=map(Path,sys.argv[1:5])
shutil.rmtree(out,ignore_errors=True);shutil.copytree(ours,out)
for f in('tasks.py','manip.py'):
    subprocess.run(['git','merge-file','-L','ours','-L','champ','-L','cabinet',str(out/f),str(C/f),str(cab/f)])
    s=(out/f).read_text();n=0
    def fix(m):
        global n
        a,b=m.group(1),m.group(2)
        if a.lstrip().startswith('"stiff"'):
            keys=lambda t:re.findall(r'"(\w+)"',t.split('VERBS')[0])
            k=keys(b)+[x for x in keys(a) if x not in keys(b)]
            return '        '+', '.join(f'"{x}"' for x in k)+'}\nVERBS'+b.split('VERBS')[1]
        if 'Shared keys:' in a:
            extra="then (the task's `then` hook decides which steps follow this one), "
            hook=[l for l in a.splitlines(True) if l.startswith('    then = None')]
            assert hook and extra in a
            return b.replace('Shared keys: ','Shared keys: '+extra,1)+hook[0]
        if 'self.think.refused' in a and '_partner' in b or 'def _button' in a and 'def _partner' in b: return a+b
        raise SystemExit(f'NEW CLASH in {f}:\n{a[:1500]}\n=====\n{b[:1500]}')
    s=re.sub(r'<<<<<<< ours\n(.*?)=======\n(.*?)>>>>>>> cabinet\n',fix,s,flags=re.S)
    (out/f).write_text(s)
m=json.loads((out/'skills.json').read_text());c=json.loads((C/'skills.json').read_text());w=json.loads((cab/'skills.json').read_text())
for k in w:
    if w[k]!=c.get(k):
        assert m[k]==c.get(k),k
        m[k]=w[k];print('skills from cabinet:',k)
(out/'skills.json').write_text(json.dumps(m,indent=1)+'\n')
changed=[p.name for p in cab.iterdir() if p.suffix in('.py','.json','.bin') and p.read_bytes()!=(C/p.name).read_bytes()]
print('cabinet files changed',changed)
