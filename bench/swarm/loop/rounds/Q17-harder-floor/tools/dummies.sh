#!/bin/sh
# Build the two bodies that must not score: dummies.sh DIR makes DIR/limp (no torque) and DIR/statue (gets up like the first champion, never walks).
set -e
champion=$(cd "$(dirname "$0")/../../../kit/g1floor/champion" && pwd)
mkdir -p "$1/limp" "$1/statue"
printf 'class Controller:\n    note = None\n\n    def __init__(self, spec):\n        pass\n\n    def act(self, state):\n        return {"kp": [0.] * 43, "kd": [0.] * 43, "tau": [0.] * 43}\n' > "$1/limp/controller.py"
cp "$champion"/*.py "$champion"/*.c "$champion"/*.bin "$champion"/*.json "$1/statue"
sed -i 's/run.step(s, s\["goal"\])/run.step(s, (0., 0., 0.))/' "$1/statue/controller.py"
grep -q '(0., 0., 0.)' "$1/statue/controller.py"
