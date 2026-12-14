package main

import (
	"bufio"
	"errors"
	"fmt"
	"io"
	"os"
	"strconv"
	"strings"
)

func statusVerb(args []string) error {
	req := ctlRequest{Op: opStatus}
	for _, a := range args {
		switch a {
		case "--json":
			req.JSON = true
		case "-h", "--help":
			return helpCmd([]string{"cli"})
		default:
			return fmt.Errorf("status: unexpected argument %q (flags: --json)", a)
		}
	}
	return ctlCall(req)
}

func stateVerb(args []string) error {
	req := ctlRequest{Op: opState}
	for i := 0; i < len(args); i++ {
		switch a := args[i]; a {
		case "--schema":
			req.Mode = "schema"
		case "--diff":
			req.Mode = "diff"
		case "--raw":
			req.Mode = "raw"
		case "--since":
			n, err := nextInt(args, &i, "--since")
			if err != nil {
				return err
			}
			req.Mode, req.Last = "diff", n
		case "-h", "--help":
			return helpCmd([]string{"cli"})
		default:
			return fmt.Errorf("state: unexpected argument %q (flags: --schema, --diff, --since N, --raw)", a)
		}
	}
	return ctlCall(req)
}

func betsVerb(args []string) error {
	req := ctlRequest{Op: opBets}
	for i := 0; i < len(args); i++ {
		switch a := args[i]; a {
		case "--json":
			req.JSON = true
		case "--reflex":
			v, err := nextVal(args, &i, "--reflex")
			if err != nil {
				return err
			}
			req.Reflex = v
		case "-h", "--help":
			return helpCmd([]string{"cli"})
		default:
			return fmt.Errorf("bets: unexpected argument %q (flags: --reflex NAME, --json)", a)
		}
	}
	return ctlCall(req)
}

func traceVerb(args []string) error {
	req := ctlRequest{Op: opTrace}
	for i := 0; i < len(args); i++ {
		switch a := args[i]; a {
		case "--json":
			req.JSON = true
		case "--last", "-n":
			n, err := nextInt(args, &i, a)
			if err != nil {
				return err
			}
			req.Last = n
		case "--reflex":
			v, err := nextVal(args, &i, "--reflex")
			if err != nil {
				return err
			}
			req.Reflex = v
		case "-h", "--help":
			return helpCmd([]string{"cli"})
		default:
			return fmt.Errorf("trace: unexpected argument %q (flags: --last N, --reflex NAME, --json)", a)
		}
	}
	return ctlCall(req)
}

func replayVerb(args []string) error {
	req := ctlRequest{Op: opReplay}
	for i := 0; i < len(args); i++ {
		if err := parseReplayArg(args, &i, &req); err != nil {
			if errors.Is(err, errShowHelp) {
				return helpCmd([]string{"cli"})
			}
			return err
		}
	}
	return ctlCall(req)
}

var errShowHelp = errors.New("show help")

func parseReplayArg(args []string, i *int, req *ctlRequest) error {
	a := args[*i]
	if a == "--json" {
		req.JSON = true
		return nil
	}
	if a == "-h" || a == "--help" {
		return errShowHelp
	}
	if a == "--last" || a == "-n" {
		n, err := nextInt(args, i, a)
		req.Last = n
		return err
	}
	v, err := nextVal(args, i, a)
	if err != nil {
		return err
	}
	return assignReplayVal(a, v, req)
}

func assignReplayVal(flag, val string, req *ctlRequest) error {
	switch flag {
	case "--at":
		req.At = val
	case "--reflex":
		req.Reflex = val
	case "--file", "-f":
		lines, err := readStateLines(val)
		if err != nil {
			return err
		}
		req.States = append(req.States, lines...)
	default:
		return fmt.Errorf("replay: unexpected argument %q (flags: --last N, --at wake, --file PATH, --reflex NAME, --json)", flag)
	}
	return nil
}

func probeVerb(args []string) error {
	req := ctlRequest{Op: opProbe}
	for i := 0; i < len(args); i++ {
		switch a := args[i]; a {
		case "--act":
			v, err := nextVal(args, &i, "--act")
			if err != nil {
				return err
			}
			req.Act = v
		case "--for":
			v, err := nextVal(args, &i, "--for")
			if err != nil {
				return err
			}
			s, ok := parseSpan(v)
			if !ok {
				return fmt.Errorf("probe: --for expects positive ticks or duration, got %q", v)
			}
			req.For, req.Duration = s.steps, s.dur
		case "--until":
			v, err := nextVal(args, &i, "--until")
			if err != nil {
				return err
			}
			req.Until = v
		case "-h", "--help":
			return helpCmd([]string{"probe"})
		default:
			if strings.HasPrefix(a, "{") || strings.HasPrefix(a, "[") {
				req.Act = a
				continue
			}
			return fmt.Errorf("probe: unexpected argument %q (flags: --act '<json>', --for N|2s, --until '<guards>')", a)
		}
	}
	return ctlCall(req)
}

func nextVal(args []string, i *int, flag string) (string, error) {
	if *i+1 >= len(args) {
		return "", fmt.Errorf("%s requires a value", flag)
	}
	*i++
	return args[*i], nil
}

func nextInt(args []string, i *int, flag string) (int, error) {
	v, err := nextVal(args, i, flag)
	if err != nil {
		return 0, err
	}
	n, err := strconv.Atoi(v)
	if err != nil || n <= 0 {
		return 0, fmt.Errorf("%s expects a positive integer, got %q", flag, v)
	}
	return n, nil
}

func readStateLines(path string) ([]string, error) {
	var r io.Reader
	if path == "-" {
		r = os.Stdin
	} else {
		f, err := os.Open(path)
		if err != nil {
			return nil, fmt.Errorf("open %s: %w", path, err)
		}
		defer f.Close()
		r = f
	}
	var lines []string
	sc := bufio.NewScanner(r)
	sc.Buffer(make([]byte, 1<<16), 1<<22)
	for sc.Scan() {
		if t := strings.TrimSpace(sc.Text()); t != "" {
			lines = append(lines, t)
		}
	}
	if err := sc.Err(); err != nil {
		return nil, fmt.Errorf("read %s: %w", path, err)
	}
	return lines, nil
}
