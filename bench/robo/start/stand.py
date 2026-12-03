#!/usr/bin/env python3
import json
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from stand_core import torques

p = subprocess.Popen(["./robot_stream"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, bufsize=0)
for line in p.stdout:
    s = json.loads(line)
    p.stdin.write((json.dumps({"u": torques(s)}) + "\n").encode())
