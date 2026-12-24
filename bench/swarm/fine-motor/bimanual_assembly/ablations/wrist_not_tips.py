"""body.py with one thing taken out."""
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
import body  # noqa: E402
body.TIPS = 0.
Body = body.Body
