"""Write a walker's numbers with some of them changed: keep.py FROM.json TO.json NAME=VALUE,..."""
import json
import sys

import fast
from sweep import rows

p = rows(fast.load(sys.argv[1]), sys.argv[3:4])[0]
json.dump({"names": fast.NAMES, "p": p.tolist()}, open(sys.argv[2], "w"))
