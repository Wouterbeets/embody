"""body.py with one thing taken out."""
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
import body  # noqa: E402
body.PADS = False
Body = body.Body
