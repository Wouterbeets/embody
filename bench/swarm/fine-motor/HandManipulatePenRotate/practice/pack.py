"""Turn a practice bank into the body's skills.npz:  python pack.py BANK.pkl"""
import pickle
import sys
from pathlib import Path

import numpy as np

bank = [x for x in pickle.load(open(sys.argv[1], 'rb')) if x[2] < 10]
np.savez_compressed(Path(__file__).parents[1] / 'skills.npz', keys=np.array([x[0].reshape(6, 20) for x in bank], 'f4'),
                    end=np.array([x[1] for x in bank], 'f4'), spread=np.array([x[2] for x in bank], 'f4'))
print(len(bank), 'moves')
