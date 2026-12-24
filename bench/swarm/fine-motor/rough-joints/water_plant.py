"""The frozen water_plant body with one tolerance widened, for joints that read imperfectly.

It waits for the fingers to stop before lifting. "Stopped" meant no reading moved by more than 0.004 rad in 0.02 s, which readings that
wander by 0.01 rad never satisfy, so it never lifted at all, with or without touch. ROUGH is the wander in rad, set by run.py here.
"""
import os
from pathlib import Path

HOME = Path(__file__).resolve().parent.parent / 'water_plant'
text = (HOME / 'body.py').read_text()
assert text.count('moving < .004') == 1
exec(compile(text.replace('moving < .004', f"moving < .004 + 1.2 * {float(os.environ.get('ROUGH', 0))}"), str(HOME / 'body.py'), 'exec'))
