# Same start, same trials, same number of samples: only the senses differ
C="--init runs/v6.pt --assist 0 --starts starts5.npz --len 4 --mix .08,.22,.17,.25,.16,.12 --iters 220"
python train.py --out runs/sense $C --sense 1 --w '{"push": 60}' > runs_sense.log 2>&1
python train.py --out runs/blind2 $C --sense 0 --w '{"push": 60}' > runs_blind2.log 2>&1
