package main

import (
	"bufio"
	"bytes"
	"cmp"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"errors"
	"fmt"
	"io/fs"
	"maps"
	"os"
	"path/filepath"
	"slices"
	"strings"

	"github.com/wouterbeets/embody/resident"
)

const (
	wsManifestFile = ".manifest.json"
	wsHeadersFile  = "HEADERS"
)

type wsEntry struct {
	Type      string   `json:"type"`
	Name      string   `json:"name"`
	Summary   string   `json:"summary,omitempty"`
	Resident  string   `json:"resident,omitempty"`
	Consumes  []string `json:"consumes,omitempty"`
	Brief     bool     `json:"brief,omitempty"`
	Packed    bool     `json:"packed,omitempty"`
	Protected bool     `json:"protected,omitempty"`
	Hash      string   `json:"hash"`
}

type wsManifest struct {
	Entries map[string]wsEntry `json:"entries"`
}

type capMeta struct {
	Type     string
	Name     string
	Summary  string
	Resident string
	Consumes []string
	Brief    bool
	Retired  bool
}

type wsChange struct {
	Kind      string `json:"kind"` // "added", "modified", "deleted"
	Type      string `json:"type"`
	Name      string `json:"name"`
	Packed    bool   `json:"packed,omitempty"`
	Protected bool   `json:"protected,omitempty"`
	Script    string `json:"-"`
	Resident  string `json:"-"`
	Summary   string `json:"-"`
	Consumes  []string `json:"-"`
	Brief     bool   `json:"-"`
	Hash      string `json:"-"`
}

// readCapMeta scans home/events.jsonl for the latest declaration metadata of every capability.
func readCapMeta(home string) map[string]*capMeta {
	out := map[string]*capMeta{}
	file, err := os.Open(filepath.Join(home, "events.jsonl"))
	if err != nil {
		return out
	}
	defer file.Close()
	sc := bufio.NewScanner(file)
	sc.Buffer(make([]byte, 1<<20), 1<<26)
	for sc.Scan() {
		applyCapMetaLine(sc.Bytes(), out)
	}
	return out
}

func applyCapMetaLine(line []byte, out map[string]*capMeta) {
	if !bytes.Contains(line, []byte(`.declared"`)) && !bytes.Contains(line, []byte(`capability.retired"`)) {
		return
	}
	var ev struct {
		Name    string `json:"name"`
		Payload struct {
			Type     string          `json:"type"`
			Name     string          `json:"name"`
			Summary  string          `json:"summary"`
			Resident string          `json:"resident"`
			Consumes json.RawMessage `json:"consumes"`
			Brief    json.RawMessage `json:"brief"`
		} `json:"payload"`
	}
	if json.Unmarshal(line, &ev) != nil || ev.Payload.Name == "" {
		return
	}
	switch ev.Name {
	case "command.declared":
		key := "command/" + ev.Payload.Name
		out[key] = &capMeta{Type: "command", Name: ev.Payload.Name, Summary: ev.Payload.Summary, Resident: ev.Payload.Resident}
	case "view.declared":
		key := "view/" + ev.Payload.Name
		out[key] = &capMeta{
			Type: "view", Name: ev.Payload.Name, Summary: ev.Payload.Summary,
			Consumes: parseConsumes(ev.Payload.Consumes), Brief: len(ev.Payload.Brief) > 0 && string(ev.Payload.Brief) != "null" && string(ev.Payload.Brief) != "false",
		}
	case "capability.retired":
		delete(out, ev.Payload.Type+"/"+ev.Payload.Name)
	}
}

func parseConsumes(raw json.RawMessage) []string {
	var list []string
	if json.Unmarshal(raw, &list) == nil {
		return list
	}
	var single string
	if json.Unmarshal(raw, &single) == nil && single != "" {
		return strings.Split(single, ",")
	}
	return nil
}

// syncWorkspace materializes home's commands and views into body/ as directly
// editable source files (unpacking packed C/C++ commands into directories).
func syncWorkspace(home, body string, protected []string) error {
	os.RemoveAll(body)
	for _, sub := range []string{"commands", "views"} {
		if err := os.MkdirAll(filepath.Join(body, sub), 0o755); err != nil {
			return fmt.Errorf("make workspace %s: %w", sub, err)
		}
	}
	meta := readCapMeta(home)
	m := wsManifest{Entries: map[string]wsEntry{}}
	if err := exportCommands(home, body, meta, protected, &m); err != nil {
		return err
	}
	if err := exportViews(home, body, meta, &m); err != nil {
		return err
	}
	raw, err := json.MarshalIndent(m, "", "  ")
	if err != nil {
		return fmt.Errorf("marshal workspace manifest: %w", err)
	}
	if err := os.WriteFile(filepath.Join(body, wsManifestFile), raw, 0o644); err != nil {
		return fmt.Errorf("write workspace manifest: %w", err)
	}
	return nil
}

func exportCommands(home, body string, meta map[string]*capMeta, protected []string, m *wsManifest) error {
	root := filepath.Join(home, "cap", "command")
	if !exists(root) {
		return nil
	}
	return filepath.WalkDir(root, func(p string, d fs.DirEntry, err error) error {
		if err != nil || d.IsDir() || d.Name() != "run" {
			return nil
		}
		rel, rerr := filepath.Rel(root, filepath.Dir(p))
		if rerr != nil {
			return nil
		}
		name := filepath.ToSlash(rel)
		raw, rerr := os.ReadFile(p)
		if rerr != nil {
			return fmt.Errorf("read command/%s: %w", name, rerr)
		}
		return exportOneCommand(body, name, string(raw), meta["command/"+name], slices.Contains(protected, name), m)
	})
}

func exportOneCommand(body, name, script string, cm *capMeta, prot bool, m *wsManifest) error {
	entry := wsEntry{Type: "command", Name: name, Protected: prot}
	if cm != nil {
		entry.Summary, entry.Resident = cm.Summary, cm.Resident
	}
	dst := filepath.Join(body, "commands", filepath.FromSlash(name))
	if resident.IsPacked(script) {
		packed, err := resident.Unpack(script)
		if err == nil {
			if err := writePackedDir(dst, packed, prot); err != nil {
				return fmt.Errorf("unpack command/%s: %w", name, err)
			}
			entry.Packed = true
			entry.Hash = hashDir(dst)
			m.Entries["command/"+name] = entry
			return nil
		}
	}
	if err := os.MkdirAll(filepath.Dir(dst), 0o755); err != nil {
		return fmt.Errorf("mkdir for command/%s: %w", name, err)
	}
	mode := os.FileMode(0o755)
	if prot {
		mode = 0o444
	}
	if err := os.WriteFile(dst, []byte(script), mode); err != nil {
		return fmt.Errorf("write command/%s: %w", name, err)
	}
	entry.Hash = hashBytes([]byte(script))
	m.Entries["command/"+name] = entry
	return nil
}

func writePackedDir(dst string, p *resident.Packed, prot bool) error {
	if err := os.MkdirAll(dst, 0o755); err != nil {
		return fmt.Errorf("mkdir %s: %w", dst, err)
	}
	mode := os.FileMode(0o644)
	if prot {
		mode = 0o444
	}
	for _, f := range p.Files {
		fp := filepath.Join(dst, filepath.FromSlash(f.Rel))
		if err := os.MkdirAll(filepath.Dir(fp), 0o755); err != nil {
			return fmt.Errorf("mkdir %s: %w", filepath.Dir(fp), err)
		}
		if err := os.WriteFile(fp, []byte(f.Text), mode); err != nil {
			return fmt.Errorf("write %s: %w", fp, err)
		}
	}
	var hdr strings.Builder
	for _, h := range p.Headers {
		hdr.WriteString(h + "\n")
	}
	if p.Main != "" {
		hdr.WriteString("# main: " + p.Main + "\n")
	}
	if p.Build != "" && p.Build != resident.DefaultBuild(p.Main) {
		hdr.WriteString("# build: " + p.Build + "\n")
	}
	if err := os.WriteFile(filepath.Join(dst, wsHeadersFile), []byte(hdr.String()), mode); err != nil {
		return fmt.Errorf("write %s: %w", wsHeadersFile, err)
	}
	return nil
}

func exportViews(home, body string, meta map[string]*capMeta, m *wsManifest) error {
	root := filepath.Join(home, "cap", "view")
	if !exists(root) {
		return nil
	}
	return filepath.WalkDir(root, func(p string, d fs.DirEntry, err error) error {
		if err != nil || d.IsDir() || d.Name() != "run" {
			return nil
		}
		rel, rerr := filepath.Rel(root, filepath.Dir(p))
		if rerr != nil {
			return nil
		}
		name := filepath.ToSlash(rel)
		if name == "graph" || name == "ledger" {
			return nil
		}
		raw, rerr := os.ReadFile(p)
		if rerr != nil {
			return fmt.Errorf("read view/%s: %w", name, rerr)
		}
		dst := filepath.Join(body, "views", filepath.FromSlash(name))
		if err := os.MkdirAll(filepath.Dir(dst), 0o755); err != nil {
			return fmt.Errorf("mkdir for view/%s: %w", name, err)
		}
		if err := os.WriteFile(dst, raw, 0o755); err != nil {
			return fmt.Errorf("write view/%s: %w", name, err)
		}
		entry := wsEntry{Type: "view", Name: name, Hash: hashBytes(raw)}
		if cm := meta["view/"+name]; cm != nil {
			entry.Summary, entry.Consumes, entry.Brief = cm.Summary, cm.Consumes, cm.Brief
		}
		m.Entries["view/"+name] = entry
		return nil
	})
}

func hashBytes(b []byte) string {
	sum := sha256.Sum256(b)
	return hex.EncodeToString(sum[:])
}

func hashDir(dir string) string {
	h := sha256.New()
	var paths []string
	_ = filepath.WalkDir(dir, func(p string, d fs.DirEntry, err error) error {
		if err != nil || d.IsDir() || strings.HasPrefix(d.Name(), ".") {
			return nil
		}
		if rel, rerr := filepath.Rel(dir, p); rerr == nil {
			paths = append(paths, filepath.ToSlash(rel))
		}
		return nil
	})
	slices.Sort(paths)
	for _, rel := range paths {
		b, _ := os.ReadFile(filepath.Join(dir, filepath.FromSlash(rel)))
		fmt.Fprintf(h, "%s\x00%d\x00", rel, len(b))
		_, _ = h.Write(b)
	}
	return hex.EncodeToString(h.Sum(nil))
}

func readManifest(body string) (*wsManifest, error) {
	raw, err := os.ReadFile(filepath.Join(body, wsManifestFile))
	if err != nil {
		return nil, fmt.Errorf("read workspace manifest: %w", err)
	}
	var m wsManifest
	if err := json.Unmarshal(raw, &m); err != nil {
		return nil, fmt.Errorf("parse workspace manifest: %w", err)
	}
	if m.Entries == nil {
		m.Entries = map[string]wsEntry{}
	}
	return &m, nil
}

// diffWorkspace compares body/ against its checkout manifest and returns added,
// modified, and deleted commands and views.
func diffWorkspace(body string) ([]wsChange, error) {
	if !exists(filepath.Join(body, wsManifestFile)) {
		return nil, nil
	}
	m, err := readManifest(body)
	if err != nil {
		return nil, err
	}
	found := map[string]bool{}
	var changes []wsChange
	cmdChanges, err := scanCommandsDir(body, m, found)
	if err != nil {
		return nil, err
	}
	changes = append(changes, cmdChanges...)
	viewChanges, err := scanViewsDir(body, m, found)
	if err != nil {
		return nil, err
	}
	changes = append(changes, viewChanges...)
	for _, key := range slices.Sorted(maps.Keys(m.Entries)) {
		if !found[key] {
			e := m.Entries[key]
			changes = append(changes, wsChange{Kind: "deleted", Type: e.Type, Name: e.Name, Packed: e.Packed, Protected: e.Protected})
		}
	}
	return changes, nil
}

func isPackedSourceDir(dir string) bool {
	if exists(filepath.Join(dir, wsHeadersFile)) {
		return true
	}
	entries, err := os.ReadDir(dir)
	if err != nil {
		return false
	}
	for _, e := range entries {
		if !e.IsDir() && resident.DefaultBuild(e.Name()) != "" {
			return true
		}
	}
	return false
}

func scanCommandsDir(body string, m *wsManifest, found map[string]bool) ([]wsChange, error) {
	root := filepath.Join(body, "commands")
	if !exists(root) {
		return nil, nil
	}
	var changes []wsChange
	err := filepath.WalkDir(root, func(p string, d fs.DirEntry, err error) error {
		if err != nil || p == root {
			return nil
		}
		if strings.HasPrefix(d.Name(), ".") || d.Name() == "__pycache__" || strings.HasSuffix(d.Name(), ".pyc") {
			if d.IsDir() {
				return filepath.SkipDir
			}
			return nil
		}
		return visitCommandEntry(root, p, d, m, found, &changes)
	})
	return changes, err
}

func visitCommandEntry(root, p string, d fs.DirEntry, m *wsManifest, found map[string]bool, changes *[]wsChange) error {
	rel, _ := filepath.Rel(root, p)
	name := filepath.ToSlash(rel)
	if d.IsDir() {
		if !isPackedSourceDir(p) {
			return nil
		}
		found["command/"+name] = true
		ch, ok, err := checkPackedCommand(name, p, m.Entries["command/"+name])
		if err != nil {
			return err
		}
		if ok {
			*changes = append(*changes, ch)
		}
		return filepath.SkipDir
	}
	found["command/"+name] = true
	ch, ok, err := checkFileCommand(name, p, m.Entries["command/"+name])
	if err != nil {
		return err
	}
	if ok {
		*changes = append(*changes, ch)
	}
	return nil
}

func checkPackedCommand(name, dir string, prev wsEntry) (wsChange, bool, error) {
	h := hashDir(dir)
	if prev.Name != "" && prev.Hash == h {
		return wsChange{}, false, nil
	}
	script, proto, err := packFromDir(name, dir)
	if err != nil {
		return wsChange{}, false, fmt.Errorf("pack command/%s: %w", name, err)
	}
	kind := "added"
	if prev.Name != "" {
		kind = "modified"
	}
	return wsChange{
		Kind: kind, Type: "command", Name: name, Packed: true, Protected: prev.Protected,
		Script: script, Resident: cmp.Or(proto, prev.Resident), Summary: cmp.Or(prev.Summary, name), Hash: h,
	}, true, nil
}

func checkFileCommand(name, path string, prev wsEntry) (wsChange, bool, error) {
	raw, err := os.ReadFile(path)
	if err != nil {
		return wsChange{}, false, fmt.Errorf("read command/%s: %w", name, err)
	}
	h := hashBytes(raw)
	if prev.Name != "" && prev.Hash == h {
		return wsChange{}, false, nil
	}
	script := string(raw)
	proto := headerResident(script)
	if proto == "" && prev.Name != "" {
		proto = prev.Resident
	}
	kind := "added"
	if prev.Name != "" {
		kind = "modified"
	}
	return wsChange{
		Kind: kind, Type: "command", Name: name, Protected: prev.Protected,
		Script: script, Resident: proto, Summary: cmp.Or(prev.Summary, name), Hash: h,
	}, true, nil
}

func scanViewsDir(body string, m *wsManifest, found map[string]bool) ([]wsChange, error) {
	root := filepath.Join(body, "views")
	if !exists(root) {
		return nil, nil
	}
	var changes []wsChange
	err := filepath.WalkDir(root, func(p string, d fs.DirEntry, err error) error {
		if err != nil || d.IsDir() || strings.HasPrefix(d.Name(), ".") {
			return nil
		}
		rel, _ := filepath.Rel(root, p)
		name := filepath.ToSlash(rel)
		found["view/"+name] = true
		raw, rerr := os.ReadFile(p)
		if rerr != nil {
			return fmt.Errorf("read view/%s: %w", name, rerr)
		}
		h := hashBytes(raw)
		prev := m.Entries["view/"+name]
		if prev.Name != "" && prev.Hash == h {
			return nil
		}
		kind := "added"
		if prev.Name != "" {
			kind = "modified"
		}
		changes = append(changes, wsChange{
			Kind: kind, Type: "view", Name: name, Script: string(raw),
			Summary: cmp.Or(prev.Summary, name), Consumes: prev.Consumes, Brief: prev.Brief, Hash: h,
		})
		return nil
	})
	return changes, err
}

func headerResident(script string) string {
	for _, l := range headerLines(script, 4000) {
		if rest, ok := strings.CutPrefix(l, "# resident: "); ok {
			return strings.TrimSpace(rest)
		}
	}
	return ""
}

func packFromDir(name, dir string) (string, string, error) {
	headers, mainFile, build, proto := parseHeadersFile(filepath.Join(dir, wsHeadersFile))
	if mainFile == "" {
		mainFile = findMainSource(dir)
	}
	if mainFile == "" {
		return "", "", errors.New("no C/C++ source file found (set '# main: <file>' in HEADERS)")
	}
	mainPath := filepath.Join(dir, filepath.FromSlash(mainFile))
	if build == "" {
		build = resident.DefaultBuild(mainPath)
	}
	files, err := gatherDirSources(dir, mainPath)
	if err != nil {
		return "", "", err
	}
	script, err := resident.SourceScript(name, files, build)
	if err != nil {
		return "", "", err
	}
	if proto == "" {
		proto = string(protocolOf(files))
	}
	hasRes := slices.ContainsFunc(headers, func(h string) bool { return strings.HasPrefix(h, "# resident: ") })
	if !hasRes {
		headers = append(headers, "# resident: "+proto)
	}
	first, rest, _ := strings.Cut(script, "\n")
	return first + "\n" + strings.Join(headers, "\n") + "\n" + rest, proto, nil
}

func parseHeadersFile(path string) ([]string, string, string, string) {
	raw, err := os.ReadFile(path)
	if err != nil {
		return nil, "", "", ""
	}
	var headers []string
	var mainFile, build, proto string
	for _, l := range strings.Split(string(raw), "\n") {
		l = strings.TrimSpace(l)
		if l == "" {
			continue
		}
		if rest, ok := strings.CutPrefix(l, "# main: "); ok {
			mainFile = strings.TrimSpace(rest)
			continue
		}
		if rest, ok := strings.CutPrefix(l, "# build: "); ok {
			build = strings.TrimSpace(rest)
			continue
		}
		if rest, ok := strings.CutPrefix(l, "# resident: "); ok {
			proto = strings.TrimSpace(rest)
		}
		headers = append(headers, l)
	}
	return headers, mainFile, build, proto
}

func findMainSource(dir string) string {
	entries, _ := os.ReadDir(dir)
	for _, e := range entries {
		if !e.IsDir() && (e.Name() == "main.c" || e.Name() == "main.cpp") {
			return e.Name()
		}
	}
	for _, e := range entries {
		if !e.IsDir() && resident.DefaultBuild(e.Name()) != "" {
			return e.Name()
		}
	}
	return ""
}

func gatherDirSources(dir, mainPath string) ([]resident.File, error) {
	var extra []string
	_ = filepath.WalkDir(dir, func(p string, d fs.DirEntry, err error) error {
		if err != nil || d.IsDir() || p == mainPath || d.Name() == wsHeadersFile || strings.HasPrefix(d.Name(), ".") {
			return nil
		}
		extra = append(extra, p)
		return nil
	})
	return resident.Gather(mainPath, extra...)
}

// stageWorkspace writes modified/added/deleted workspace entries into try so
// check, replay, and apply all see the exact edits made in body/.
func stageWorkspace(body, try string, staged map[string]string) error {
	changes, err := diffWorkspace(body)
	if err != nil {
		return err
	}
	for _, ch := range changes {
		key := ch.Type + "/" + ch.Name
		sig := ch.Kind + ":" + ch.Hash
		if staged != nil && staged[key] == sig {
			continue
		}
		if err := applyOneChange(try, ch); err != nil {
			return err
		}
		if staged != nil {
			staged[key] = sig
		}
	}
	return nil
}

func applyOneChange(try string, ch wsChange) error {
	if ch.Kind == "deleted" {
		ev := event("capability.retired", map[string]any{"type": ch.Type, "name": ch.Name})
		if _, err := self(try, ev, "hear"); err != nil {
			return fmt.Errorf("retire %s/%s: %w", ch.Type, ch.Name, err)
		}
		return nil
	}
	args := []string{"make", ch.Type, ch.Name, cmp.Or(ch.Summary, ch.Name)}
	if ch.Type == "command" && ch.Resident != "" {
		args = append(args, "--resident", ch.Resident)
	}
	if ch.Type == "view" {
		if len(ch.Consumes) > 0 {
			args = append(args, "--consumes", strings.Join(ch.Consumes, ","))
		}
		if ch.Brief {
			args = append(args, "--brief")
		}
	}
	if _, err := self(try, []byte(ch.Script), args...); err != nil {
		return fmt.Errorf("stage %s/%s: %w", ch.Type, ch.Name, err)
	}
	return nil
}

// unpackCmd extracts a packed command from SELF_HOME (or EMBODY_LIVE) into a directory.
func unpackCmd(args []string) error {
	if len(args) < 1 || strings.HasPrefix(args[0], "-") {
		return errors.New("usage: embody unpack <command> [dest-dir]")
	}
	name := args[0]
	dst := name
	if len(args) > 1 {
		dst = args[1]
	}
	home := cmp.Or(os.Getenv("SELF_HOME"), os.Getenv("EMBODY_LIVE"))
	if home == "" {
		return errors.New("unpack: set SELF_HOME or EMBODY_LIVE (or run inside an embody wake)")
	}
	raw, err := os.ReadFile(filepath.Join(home, "cap", "command", filepath.FromSlash(name), "run"))
	if err != nil {
		return fmt.Errorf("unpack %s: %w", name, err)
	}
	p, err := resident.Unpack(string(raw))
	if err != nil {
		return fmt.Errorf("unpack %s: %w", name, err)
	}
	if err := writePackedDir(dst, p, false); err != nil {
		return fmt.Errorf("unpack %s: %w", name, err)
	}
	fmt.Printf("unpacked %s (%d files) into %s\n", name, len(p.Files), dst)
	return nil
}
