package main

import (
	"fmt"
	"os"
	"path/filepath"
	"strings"
)

// These are ordinary editable JSONL residents; no SDK, extra interpreter or
// alternative composition language. The planner can later drive an SHM motor.
const planTemplate = `#!/usr/bin/env python3
# resident: jsonl
# owns: PLAN_goal
# when: x>=0
# fallback: PLAN_rest.py
import json, sys

# Toy world: x advances by the requested dx. Replace these goals and motor.
# Each phase returns a frame for the motor and an observable test of success.
def advance(s):
    return {"dx": 1}, {"guards": "x>@0+2", "within": 8}

def settle(s):
    return {"dx": 0}, {"hold": "x>=3", "for": 3}

phases = [advance, settle]
phase = serial = 0
for line in sys.stdin:
    s = json.loads(line)
    last = s.get("embody", {}).get("last_bet", {})
    if last.get("id") == str(serial):
        phase = (phase + 1) % len(phases) if last["kept"] else 0
        serial += 1
    skill = phases[phase]
    goal, bet = skill(s)
    # Repeating an ID is safe even when competing: only the first win stakes it.
    bet.update(id=str(serial), skill=skill.__name__)
    print(json.dumps({"acts": [goal], "expect": bet}), flush=True)
`

const motorTemplate = `#!/usr/bin/env python3
# resident: jsonl
# after: PLAN_goal
# when: x>=0 PLAN_goal
import json, sys
for line in sys.stdin:
    s = json.loads(line)
    dx = s["PLAN_goal"]["dx"]
    # Fast local bet, separate from the planner's multi-tick outcome.
    print(json.dumps({"acts": [{"dx": dx}], "expect": {"near": {"x": s["x"] + dx}, "tol": 0.01}}), flush=True)
`

const restTemplate = `#!/usr/bin/env python3
# resident: jsonl
# owns: PLAN_goal
# when: never
import sys
for line in sys.stdin:
    print('{"acts":[{"dx":0}]}', flush=True)
`

func skillsDir() string {
	if body := os.Getenv("EMBODY_BODY"); body != "" {
		return filepath.Join(body, "commands")
	}
	if info, err := os.Stat("body/commands"); err == nil && info.IsDir() {
		return "body/commands"
	}
	return "."
}

func scaffoldSkills(name, dir string) error {
	if !validLabel(name) || strings.ContainsAny(name, ".:-") || name == "world" {
		return fmt.Errorf("skill scaffold name must be a simple identifier")
	}
	if dir == "" {
		dir = skillsDir()
	}
	if err := os.MkdirAll(dir, 0755); err != nil {
		return err
	}
	var made []string
	for _, file := range []struct{ suffix, source string }{{"_plan.py", planTemplate}, {"_motor.py", motorTemplate}, {"_rest.py", restTemplate}} {
		path := filepath.Join(dir, name+file.suffix)
		if err := writeNewFile(path, strings.ReplaceAll(file.source, "PLAN", name), 0o755); err != nil {
			for _, created := range made {
				_ = os.Remove(created)
			}
			return fmt.Errorf("create %s: %w", path, err)
		}
		made = append(made, path)
	}
	fmt.Printf("Created %s. Adapt x/dx to your world. Inspect: embody skills --reflex %s_plan.py\n", strings.Join(made, ", "), name)
	return nil
}
