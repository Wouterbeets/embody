import shutil
B='/home/user/q18/bodies/'
def var(n,ki,ff,src='v1',**kv):
    shutil.rmtree(B+n,ignore_errors=True); shutil.copytree(B+src,B+n); p=B+n+'/manip.py'; s=open(p).read()
    a='KP_ARM, KD_ARM, KP_WAIST, KD_WAIST = 5.0, 2.2, 5.0, 2.0'; assert a in s
    d=dict(ka=5.0,da=2.2,kw=5.0,dw=2.0); d.update(kv); s=s.replace(a,f"KP_ARM, KD_ARM, KP_WAIST, KD_WAIST = {d['ka']}, {d['da']}, {d['kw']}, {d['dw']}")
    s=s.replace("KI, INT_MAX, ARM_SLEW, FF_WAIST = 0.5,",f"KI, INT_MAX, ARM_SLEW, FF_WAIST = {ki},")
    if ff:
        s=s.replace('''        ref = self.frozen or self.q_ref
''','''        ref = self.frozen or self.q_ref
        for j in (*WAIST, *ARM['l'], *ARM['r']):         # damp what differs from the wanted motion, not the motion itself
            v = clamp((ref[j] - self.q_was[j]) / DT, -2.5, 2.5) if self.q_was else 0.0
            self.v_ref[j] += 0.15 * (v - self.v_ref[j])
        self.q_was = list(ref)
''',1)
        s=s.replace("self.FF_WAIST * t\n","self.FF_WAIST * t\n            tau[j] += kd[j] * self.v_ref[j]\n",1)
        s=s.replace("self.kd0[j] * self.KD_ARM * k ** 0.5, t\n","self.kd0[j] * self.KD_ARM * k ** 0.5, t\n                tau[j] += kd[j] * self.v_ref[j]\n",1)
        s=s.replace("        self.i, self.k, self.t = -1, 0, 0.0\n","        self.i, self.k, self.t = -1, 0, 0.0\n        self.q_was, self.v_ref = None, [0.0] * len(self.q_ref)      # last command, and how fast it moves\n",1)
        assert s.count('v_ref[j]')==4 and 'self.q_was, self.v_ref = None' in s
    open(p,'w').write(s)
