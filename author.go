package main

import (
	"encoding/json"
	"errors"
	"flag"
	"fmt"
	"io"
	"os"
	"path/filepath"
	"regexp"
	"slices"
	"strings"

	"github.com/wouterbeets/embody/resident"
)

const authorHelp = `Multi-step JSONL skills: embody scaffold demo --skills [--dir DIR|--output DIR] (see embody help skills)

Offline C reflex authoring:
  embody scaffold balance --in roll,rate --out torque
  # Edit balance.c. Inputs and outputs follow the listed order.
  embody smoke balance.c --state '{"roll":0.1,"rate":0.2}'
  embody pack balance balance.c --when status=ok --want 0.8 --output balance.sh

Scaffold creates <name>.c without overwriting files. The starter emits zeros
for complete inputs and want=0 for missing or non-finite inputs.
Smoke compiles and executes trusted source once over SHM in a temporary
directory. It prints the proposal before guards, arbitration or world I/O.
Pack and smoke supply "embody_resident.h" unless a local copy exists.
`

var fieldName = regexp.MustCompile(`^[a-zA-Z0-9_][a-zA-Z0-9_.-]*$`)

func fieldList(raw string) ([]string, error) {
	fields := strings.Split(raw, ",")
	seen := map[string]bool{}
	for i, k := range fields {
		k = strings.TrimSpace(k)
		if !fieldName.MatchString(k) || seen[k] {
			return nil, fmt.Errorf("invalid or duplicate field %q", k)
		}
		seen[k] = true
		fields[i] = k
	}
	return fields, nil
}

func scaffold(args []string) error {
	if len(args) == 1 && args[0] == "--help" {
		fmt.Print(authorHelp)
		return nil
	}
	if len(args) == 0 || !fieldName.MatchString(args[0]) {
		return errors.New("usage: embody scaffold <name> --in roll,rate --out torque")
	}
	fs := flag.NewFlagSet("scaffold", flag.ContinueOnError)
	fs.SetOutput(io.Discard)
	skills := fs.Bool("skills", false, "")
	dir := fs.String("dir", "", "")
	fs.StringVar(dir, "output", "", "")
	inputs := fs.String("in", "", "")
	outputs := fs.String("out", "", "")
	if err := fs.Parse(args[1:]); err != nil {
		return err
	}
	if *skills && fs.NArg() == 0 && *inputs == "" && *outputs == "" {
		return scaffoldSkills(args[0], *dir)
	}
	if *skills || *dir != "" || fs.NArg() != 0 || *inputs == "" || *outputs == "" {
		return errors.New("usage: embody scaffold <name> --in roll,rate --out torque")
	}
	in, err := fieldList(*inputs)
	if err != nil {
		return fmt.Errorf("--in: %w", err)
	}
	out, err := fieldList(*outputs)
	if err != nil {
		return fmt.Errorf("--out: %w", err)
	}
	// Leave want unset on valid frames so the configured header still applies.
	want := slices.Index(out, "want")
	names := out
	if want < 0 {
		want = len(out)
		names = append(out, "want")
	}
	if err := resident.ValidateSHMFields(in, names); err != nil {
		return err
	}
	var src strings.Builder
	fmt.Fprintf(&src, `#define EMBODY_NO_MAIN
#include "embody_resident.h"

static const char *const inputs[] = {"%s"};
static const char *const outputs[] = {"%s"};

static void step(const double *in, double *out) {
    for (size_t i = 0; i < EMBODY_COUNT(inputs); ++i)
        if (!isfinite(in[i])) {
            out[%d] = 0.0; // want: abstain
            return;
        }

    // TODO: replace the example outputs with your reflex.
`, strings.Join(in, `", "`), strings.Join(names, `", "`), want)
	for i, k := range out {
		fmt.Fprintf(&src, "    out[%d] = 0.0; // %s\n", i, k)
	}
	src.WriteString("}\n\nEMBODY_MAIN(inputs, outputs, step)\n")
	path := args[0] + ".c"
	if err := writeNewFile(path, src.String(), 0644); err != nil {
		return err
	}
	fmt.Printf("Created %s. Edit step(), then run embody smoke %s --state '<JSON object>'\n", path, path)
	return nil
}

func smoke(args []string) error {
	if len(args) == 1 && args[0] == "--help" {
		fmt.Print(authorHelp)
		return nil
	}
	if len(args) != 3 || args[1] != "--state" {
		return errors.New("usage: embody smoke <main.c> --state '<JSON object>'")
	}
	line := []byte(args[2])
	var state map[string]any
	if err := json.Unmarshal(line, &state); err != nil || state == nil {
		return errors.New("--state must be a JSON object")
	}
	files, err := resident.Gather(args[0])
	if err != nil {
		return err
	}
	script, err := resident.SourceScript("smoke", files, resident.DefaultBuild(args[0]))
	if err != nil {
		return err
	}
	dir, err := os.MkdirTemp("", "embody-smoke-")
	if err != nil {
		return err
	}
	defer os.RemoveAll(dir)
	path := filepath.Join(dir, "smoke")
	if err := os.WriteFile(path, []byte(script), 0755); err != nil {
		return err
	}
	pool := resident.NewPool(dir, []string{"SELF_HOME=" + dir})
	defer pool.Close()
	r, _, err := pool.Act("smoke", resident.Target{Path: path, Protocol: resident.SHM}, state, line)
	if err != nil {
		return err
	}
	if r.Acts == nil {
		r.Acts = []json.RawMessage{}
	}
	proposal := map[string]any{"acts": r.Acts}
	if r.HasWant {
		proposal["want"] = r.Want
	}
	if r.Predict != nil {
		proposal["predict"] = map[string]any{"expect": r.Predict.Expect, "tol": r.Predict.Tol, "horizon": r.Predict.Horizon}
	}
	return json.NewEncoder(os.Stdout).Encode(proposal)
}

func writeNewFile(path, content string, mode os.FileMode) error {
	f, err := os.OpenFile(path, os.O_CREATE|os.O_EXCL|os.O_WRONLY, mode)
	if err != nil {
		return err
	}
	_, err = f.WriteString(content)
	if err = errors.Join(err, f.Close()); err != nil {
		os.Remove(path)
	}
	return err
}
