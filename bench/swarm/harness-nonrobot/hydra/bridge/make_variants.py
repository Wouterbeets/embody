import subprocess,sys
from pathlib import Path
R='/home/user/lab/hydra/hh-mod'; g=lambda *a: subprocess.run(['git',*a],cwd=R,check=True,capture_output=True,text=True).stdout
P=Path(R)/'hh/embody.py'
def variant(name,base,msg,subs):
    g('checkout','-q','-B',name,base); s=P.read_text()
    for a,b in subs:
        assert s.count(a)==1,(name,a,s.count(a)); s=s.replace(a,b)
    P.write_text(s)
    g('commit','-qam',msg+'')
SC="        self.score[bet['id']][0 if kept else 1] += 1\n"
CLASS="\n\nclass Loop:\n"
# 1. recency: own evidence fades at each settlement of the same id
variant('recency','base','recency: a settled bet discounts the older evidence of its own id',[
 (CLASS,"\n\nKEEP = .6  # share of an id's old evidence that survives each new settlement\n"+CLASS),
 (SC,"        score = self.score[bet['id']]\n        score[:] = [1 + KEEP * (n - 1) for n in score]\n        score[0 if kept else 1] += 1\n")])
# 2. forget: evidence fades toward the prior with the subject's own clock, so shelved ids get retried
CH="            kept, missed = self.score[key]\n"
variant('forget','base','forget: evidence halves every HALF observations of its subject',[
 (CLASS,"\n\nHALF = 32  # observations of a subject after which its ids' evidence counts half\n"+CLASS),
 ("        self.score = defaultdict(lambda: [1, 1])  # kept, missed\n","        self.score = defaultdict(lambda: [1, 1])  # kept, missed\n        self.clock = defaultdict(int)  # observations per subject\n        self.stamp = {}  # id -> clock when its score was last written\n\n    def evidence(self, key, subject):\n        fade = .5 ** ((self.clock[subject] - self.stamp.get(key, 0)) / HALF)\n        return [1 + fade * (n - 1) for n in self.score[key]]\n"),
 ("        bet = self.pending.get(subject)\n","        self.clock[subject] += 1\n        bet = self.pending.get(subject)\n"),
 (SC,"        self.score[bet['id']] = self.evidence(bet['id'], subject)\n        self.stamp[bet['id']] = self.clock[subject]\n"+SC),
 (CH,"            kept, missed = self.evidence(key, state.get('subject', ''))\n")])
# 3. ledger: the cut arm's book (9/10 prior, surprise bits, withdrawal, rearm, probation, strikes)
variant('ledger','base','ledger: surprise withdrawal, rearm, probation and strikes from the old kernel',[
 ("import json\nimport os\n","import json\nimport math\nimport os\n"),
 (CLASS,"""

class Book:
    \"\"\"The older kernel's ledger for one id: 9/10 prior, 10-bit withdrawal, exponential rearm, five strikes.\"\"\"
    kept = missed = strikes = until = 0
    bits, probing = 0., False

    def precision(self):
        return (self.kept + 9) / (self.kept + self.missed + 10)

    def value(self, now):
        return 0 if self.strikes >= 5 or now < self.until else self.precision() * 2 ** (-self.bits / 10)

    def settle(self, now, kept):
        if kept:
            self.kept, self.bits, self.strikes, self.probing = self.kept + 1, 0., max(0, self.strikes - 1), False
            return
        self.bits -= math.log2(1 - self.precision())
        self.missed += 1
        if self.bits >= 10 or self.probing:
            self.until, self.bits, self.probing = now + (10 << self.strikes), 0., True
            self.strikes += 1
"""+CLASS),
 ("        self.score = defaultdict(lambda: [1, 1])  # kept, missed\n","        self.score = defaultdict(lambda: [1, 1])  # kept, missed\n        self.book = defaultdict(Book)\n        self.clock = defaultdict(int)  # observations per subject\n"),
 ("        bet = self.pending.get(subject)\n","        self.clock[subject] += 1\n        bet = self.pending.get(subject)\n"),
 (SC,SC+"        self.book[bet['id']].settle(self.clock[subject], kept)\n"),
 (CH+"            value = want * kept / (kept + missed)\n","            value = want * self.book[key].value(self.clock[state.get('subject', '')])\n")])
# 4. recency + forget
rec=[(CLASS,"\n\nKEEP = .6  # share of an id's old evidence that survives each new settlement\n"+CLASS),
 (SC,"        score = self.score[bet['id']]\n        score[:] = [1 + KEEP * (n - 1) for n in score]\n        score[0 if kept else 1] += 1\n")]
variant('recency-forget','forget','recency-forget: both discounts',[
 ("HALF = 32  #","KEEP = .4  # share of an id's old evidence that survives each new settlement\nHALF = 128  #"),rec[1]])
# 5. quiet wake: independent of choice
variant('surprise-wake','base','surprise-wake: optionally wake on accumulated surprise instead of on every miss',[
 ("import json\nimport os\n","import json\nimport math\nimport os\n"),
 (CLASS,"\n\nBITS = 0  # surprise since an id last kept that is worth a wake; 0 = wake on every miss\n"+CLASS),
 ("        self.score = defaultdict(lambda: [1, 1])  # kept, missed\n","        self.score = defaultdict(lambda: [1, 1])  # kept, missed\n        self.bits = defaultdict(float)\n        self.alarm = False\n"),
 (SC,"        k, m = self.score[bet['id']]\n        bits = 0. if kept else self.bits[bet['id']] + math.log2((k + m) / m)\n        self.alarm = not kept and bits >= BITS\n        self.bits[bet['id']] = 0. if self.alarm else bits\n"+SC),
 ("        wake = 'miss' if result and not result['kept'] else None\n","        wake = 'miss' if result and not result['kept'] and self.alarm else None\n")])
for b in ['recency','forget','ledger','recency-forget','surprise-wake']:
    d=g('diff','base',b); Path(f'/home/user/lab/hydra/out/diffs/{b}.diff').write_text(d)
    wt=f'/home/user/lab/hydra/wt/{b}'
    subprocess.run(['git','worktree','remove','--force',wt],cwd=R,capture_output=True)
    g('checkout','-q','base-ref'); g('worktree','add','-q',wt,b)
    t=subprocess.run([sys.executable,'-m','unittest','discover','-s','tests'],cwd=wt,capture_output=True,text=True)
    print(b,g('diff','--shortstat','base',b).strip(),'|',t.stderr.strip().splitlines()[-1], [l for l in t.stderr.splitlines() if l.startswith(('FAIL:','ERROR:'))])
