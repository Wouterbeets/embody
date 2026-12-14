package main

import (
	_ "embed"
	"fmt"
	"strings"
)

//go:embed PROTOCOL.md
var protocolDoc string

const probeHelp = `  embody probe --act '<json>' [--for N|2s] [--until '<guards>']
                                    live acts and state diff; default 1 tick, at most 5000 ticks or 10s, whichever comes first`

const cliHelp = `embody — run, inspect, verify, and evolve an embodied self agent

Operator commands:
  embody run <dir> [--bet-policy=enforce|observe-only] [--cut-field]
  embody mind <dir> [why…]          nudge a running loop, or wake mind once
  embody revert <dir> <name>        reinstall previous script of a command

Mind / live-session commands (use EMBODY_SOCK / EMBODY_DIR):
  embody status [--json]            live loop status: slots, reflexes, strikes, limits, protected
  embody state [--schema|--diff|--raw]  sensed state, ownership, deltas, or one raw world JSON line
  embody skills [--reflex X] [--json]   per-skill outcomes by revision
  embody experiment REFLEX --for STEPS [--attempts N] [--skill LABEL]
                                    sleep until N new attempts settle or the step budget ends
  embody bets [--reflex X] [--json] open bets, deadlines, field deltas, and ALREADY_HELD warnings
  embody trace [--last N] [--reflex X] [--json]  recent ticks from the in-memory flight recorder
  embody diff                       show uncommitted edits in body/ and staged try/ events
  embody check                      dry-run validate, compile, and gate body/ + try/ (non-destructive)
  embody replay [--last N|--at wake|--file PATH] [--reflex X] [--json]
                                    counterfactual eval of staged changes against recorded/wake states
` + probeHelp + `
  embody apply                      validate, gate, and hot-swap body/ + try/ live (keeps body/ on refusal)
  embody reset                      discard edits in body/ and try/, resetting both to live home/
  embody sleep [note…]              consolidate playground/ and end this wake
  embody sleep --for STEPS [--until '<guards>' | --reflex NAME [--attempts N] [--skill LABEL]]
                                    wake on world steps, condition or interruption; for log events see help sleep

Authoring utilities:
  embody scaffold <name> --skills [--dir DIR|--output DIR]  write to body/commands/ if available, else here
  embody scaffold <name> --in roll,rate --out torque     create <name>.c (SHM)
  embody smoke <main.c> --state '{"roll":1,"rate":0}'   compile and run one offline SHM step
  embody pack <name> <main.c> [--output PATH] …  print script or create a new executable
  embody unpack <name> [dest-dir]   extract a packed command back into editable source files
  embody header                     print embody_resident.h (supports top-include via EMBODY_NO_MAIN + EMBODY_MAIN)
  embody help [topic]               protocol reference: cli, workspace, headers, proposals, loop, slots, bets, skills, probe, sleep, limits, shm, protocol
`

var helpSections = map[string]string{
	"skills":     "## Named attempts and skills",
	"experiment": "## Named attempts and skills",
	"sleep":      "## Named attempts and skills",
	"headers":    "## Reflex headers",
	"proposals":  "## Proposals and expectations",
	"loop":       "## Loop mechanics",
	"slots":      "## Slots",
	"bets":       "### Bets, precision, withdrawal, and escalation",
	"decide":     "## `decide`",
	"warm":       "## Warm minds, gates, and `playground/`",
	"limits":     "## `limits.json`",
	"subjects":   "## Multi-subject worlds (`worlds/subjects`)",
	"events":     "## Recorded events and views",
}

const workspaceHelp = `## Editable workspace (body/)

When woken, embody checks out home/ into $EMBODY_BODY (agent/body/):
  commands/<name>          regular script (edit directly with standard file tools)
  commands/<name>/         unpacked C/C++ command (source files + HEADERS)
  views/<name>             pure self view (graph and ledger are system-owned)

Protected commands (limits.json "protected") are checked out read-only (0444).

Workflow:
  1. Inspect live loop:   embody status | embody state --schema | embody bets | embody trace
  2. Edit files directly in $EMBODY_BODY (or create new files/dirs under commands/ or views/)
  3. Dry-run & test:      embody diff && embody check && embody replay --at wake
  4. Probe safely:        embody probe --act '{"a":"step"}' --for 5
  5. Deploy live:         embody apply  (refusals never wipe your files in body/)
  6. Sleep when ready:    embody sleep "<note>"

For C/C++ commands in commands/<name>/:
  Put headers in HEADERS (# when:, # owns:, # fallback:, # resident:, # main:, # build:).
  embody check/replay/apply auto-packs and compiles the directory.
  With embody_resident.h, you can either put #include "embody_resident.h" at the bottom,
  or put #define EMBODY_NO_MAIN + #include "embody_resident.h" at the top and end with
  EMBODY_MAIN(in_names, out_names, step_fn).
`

func helpCmd(args []string) error {
	if len(args) == 0 || args[0] == "cli" {
		fmt.Print(cliHelp)
		return nil
	}
	topic := strings.ToLower(strings.TrimPrefix(args[0], "--"))
	switch topic {
	case "probe":
		fmt.Println(probeHelp)
		return nil
	case "protocol", "all":
		fmt.Print(protocolDoc)
		return nil
	case "workspace", "body":
		fmt.Print(workspaceHelp)
		return nil
	case "pack":
		fmt.Println(packUsage)
		return nil
	case "smoke", "scaffold":
		fmt.Print(authorHelp)
		return nil
	case "shm", "c":
		fmt.Print(authorHelp)
		fmt.Println("C/SHM resident reflexes: include embody_resident.h (bundled automatically).")
		fmt.Println("Top-include style: #define EMBODY_NO_MAIN, #include \"embody_resident.h\", define arrays + step fn, end with EMBODY_MAIN(in, out, step).")
		fmt.Println("Legacy bottom-include style: define static const char *const embody_in[], embody_out[], static void embody_step(const double*, double*), then #include \"embody_resident.h\".")
		fmt.Println("Outputs: want, act fields, predict.expect.<f>, predict.tol.<f>, predict.horizon. Inputs include embody.mine, embody.step, embody.signal, embody.fallback.<slot>.")
		return nil
	}
	heading, ok := helpSections[topic]
	if !ok {
		return fmt.Errorf("unknown help topic %q; try: cli, workspace, headers, proposals, loop, slots, bets, skills, probe, sleep, decide, warm, limits, shm, protocol", topic)
	}
	fmt.Print(extractMarkdownSection(protocolDoc, heading))
	return nil
}

func extractMarkdownSection(doc, heading string) string {
	idx := strings.Index(doc, heading)
	if idx < 0 {
		return doc
	}
	rest := doc[idx:]
	level := strings.Count(strings.Fields(heading)[0], "#")
	lines := strings.Split(rest, "\n")
	end := len(lines)
	for i := 1; i < len(lines); i++ {
		l := lines[i]
		if !strings.HasPrefix(l, "#") {
			continue
		}
		n := len(l) - len(strings.TrimLeft(l, "#"))
		if n > 0 && n <= level && len(l) > n && l[n] == ' ' {
			end = i
			break
		}
	}
	return strings.TrimRight(strings.Join(lines[:end], "\n"), "\n") + "\n"
}
