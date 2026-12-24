import os,sys; os.environ["OMP_NUM_THREADS"]="1"
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__))+"/../body/s2_getup")
import ctl
# the map found by the stage-1 pulses on seed 1 (not the truth table); wrist pitch/yaw unresolved: wa/wb arbitrary
ctl.L.update(hr=28,hp=5,kn=1,hy=11,ap=21,ar=14,sr=0,sp=25,sy=17,el=26,wr=16,wa=10,wb=20)
ctl.R.update(hr=23,hp=12,kn=2,hy=6,ap=15,ar=9,sr=27,sp=8,sy=22,el=13,wr=4,wa=24,wb=18)
ctl.C.update(ty=19,tr=7,tp=3); ctl.B.update(Lfoot=0,Rfoot=13)
