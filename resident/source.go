package resident

import (
	"bytes"
	"crypto/sha256"
	_ "embed"
	"encoding/hex"
	"fmt"
	"os"
	"path/filepath"
	"regexp"
	"slices"
	"strings"
	"unicode/utf8"
)

//go:embed embody_resident.h
var Header string

const HeaderName = "embody_resident.h"

type File struct {
	Rel  string
	Text string
}

var includeRe = regexp.MustCompile(`(?m)^[ \t]*#[ \t]*include[ \t]*"([^"]+)"`)

// Gather reads the main source, the extra files, and every local "quoted" include they reach.
func Gather(main string, extra ...string) ([]File, error) {
	g := gatherer{root: filepath.Dir(main), seen: map[string]bool{}}
	for _, path := range append([]string{main}, extra...) {
		if err := g.walk(path); err != nil {
			return nil, fmt.Errorf("gather %s: %w", path, err)
		}
	}
	return g.files, nil
}

type gatherer struct {
	root  string
	files []File
	seen  map[string]bool
}

func (g *gatherer) walk(path string) error {
	rel, err := filepath.Rel(g.root, path)
	if err != nil || rel == ".." || strings.HasPrefix(rel, ".."+string(filepath.Separator)) {
		return fmt.Errorf("%s is outside %s, the folder of the main source", path, g.root)
	}
	if g.seen[rel] {
		return nil
	}
	g.seen[rel] = true
	b, err := os.ReadFile(path)
	if err != nil {
		return fmt.Errorf("read source %s: %w", path, err)
	}
	if !utf8.Valid(b) || bytes.IndexByte(b, 0) >= 0 {
		return fmt.Errorf("source %s is not text", path)
	}
	g.files = append(g.files, File{Rel: filepath.ToSlash(rel), Text: string(b)})
	for _, m := range includeRe.FindAllSubmatch(b, -1) {
		inc := filepath.Join(filepath.Dir(path), string(m[1]))
		if _, err := os.Stat(inc); err != nil {
			if string(m[1]) == HeaderName && os.IsNotExist(err) {
				rel := filepath.Join(filepath.Dir(rel), HeaderName)
				if !g.seen[rel] {
					g.seen[rel] = true
					g.files = append(g.files, File{Rel: filepath.ToSlash(rel), Text: Header})
				}
			}
			continue
		}
		if err := g.walk(inc); err != nil {
			return fmt.Errorf("included from %s: %w", rel, err)
		}
	}
	return nil
}

const cc, cxx = `cc -O3 -march=native -o "$OUT" "$SRC" -lm`, `c++ -O3 -march=native -o "$OUT" "$SRC" -lm`

var builds = map[string]string{".c": cc, ".cc": cxx, ".cpp": cxx, ".cxx": cxx}

// DefaultBuild is the build line for a source file embody knows how to compile, by its extension.
func DefaultBuild(main string) string { return builds[strings.ToLower(filepath.Ext(main))] }

func shq(s string) string { return "'" + strings.ReplaceAll(s, "'", `'\''`) + "'" }

func unshq(s string) string {
	s = strings.TrimSpace(s)
	if len(s) >= 2 && s[0] == '\'' && s[len(s)-1] == '\'' {
		return strings.ReplaceAll(s[1:len(s)-1], `'\''`, "'")
	}
	return s
}

// Packed is the unpacked contents of a SourceScript bundle.
type Packed struct {
	Headers []string
	Build   string
	Main    string
	Files   []File
}

var sourcesMarkRe = regexp.MustCompile(`^__EMBODY_SOURCES_([0-9a-f]+)__$`)

// IsPacked reports whether script was produced by SourceScript / embody pack.
func IsPacked(script string) bool {
	return strings.Contains(script, "__EMBODY_SOURCES_")
}

// Unpack extracts the headers, build line, main file, and embedded source files
// from a packed script created by SourceScript / embody pack.
func Unpack(script string) (*Packed, error) {
	lines := strings.Split(script, "\n")
	p := &Packed{}
	hash, startIdx := findPackedHeader(lines, p)
	if startIdx < 0 {
		return nil, fmt.Errorf("not a packed embody source script")
	}
	fileMark := "__EMBODY_FILE_" + hash + "__ "
	p.Files = extractPackedFiles(lines[startIdx+1:], fileMark)
	if len(p.Files) == 0 {
		return nil, fmt.Errorf("packed script contains no files")
	}
	if p.Main == "" {
		p.Main = p.Files[0].Rel
	}
	return p, nil
}

func findPackedHeader(lines []string, p *Packed) (string, int) {
	inHead := true
	for i, l := range lines {
		if i == 0 && strings.HasPrefix(l, "#!") {
			continue
		}
		if inHead {
			inHead = collectHeaderLine(l, p)
			if inHead {
				continue
			}
		}
		parseBuildMeta(l, p)
		if m := sourcesMarkRe.FindStringSubmatch(strings.TrimSpace(l)); m != nil {
			return m[1], i
		}
	}
	return "", -1
}

func collectHeaderLine(l string, p *Packed) bool {
	if strings.HasPrefix(l, "# ") {
		p.Headers = append(p.Headers, l)
		return true
	}
	return strings.TrimSpace(l) == ""
}

func parseBuildMeta(l string, p *Packed) {
	if rest, ok := strings.CutPrefix(l, "build="); ok {
		p.Build = unshq(rest)
	}
	if _, after, ok := strings.Cut(l, "SRC="); ok {
		if src, _, hasOut := strings.Cut(after, " OUT="); hasOut {
			p.Main = unshq(src)
		}
	}
}

func extractPackedFiles(lines []string, fileMark string) []File {
	var files []File
	var curRel string
	var curLines []string
	flush := func() {
		if curRel == "" {
			return
		}
		text := strings.Join(curLines, "\n")
		if !strings.HasSuffix(text, "\n") {
			text += "\n"
		}
		files = append(files, File{Rel: curRel, Text: text})
	}
	for i, l := range lines {
		if rel, ok := strings.CutPrefix(l, fileMark); ok {
			flush()
			curRel = strings.TrimSpace(rel)
			curLines = nil
			continue
		}
		if curRel == "" {
			continue
		}
		if i == len(lines)-1 && l == "" {
			continue
		}
		curLines = append(curLines, l)
	}
	flush()
	return files
}

// CacheName is the file-name prefix for a packed command's cached build in cap/build.
func CacheName(name string) string { return strings.ReplaceAll(name, "/", "_") }

func SourceScript(name string, files []File, build string) (string, error) {
	if len(files) == 0 {
		return "", fmt.Errorf("no source to build %s from", name)
	}
	if strings.TrimSpace(build) == "" {
		return "", fmt.Errorf("say how to build %s: no default build for %s", name, files[0].Rel)
	}
	h := sha256.New()
	fmt.Fprintf(h, "%s\x00", build)
	for _, f := range files {
		fmt.Fprintf(h, "%s\x00%d\x00%s", f.Rel, len(f.Text), f.Text)
	}
	sum := hex.EncodeToString(h.Sum(nil))
	end, mark := "__EMBODY_SOURCES_"+sum[:12]+"__", "__EMBODY_FILE_"+sum[:12]+"__"
	var b strings.Builder
	fmt.Fprintf(&b, `#!/bin/sh
set -e
: "${SELF_HOME:?a resident command runs with SELF_HOME set}"
build=%s
tool=${build%%%% *}
key=$( { cat "$0"; printf '\n%%s\n' "$build"; "$tool" --version 2>&1 | head -n 1; uname -m; grep -m 1 'model name' /proc/cpuinfo 2>/dev/null || true; } | sha256sum | cut -c 1-16)
bin="$SELF_HOME/cap/build/%s-$key"
if [ ! -x "$bin" ]; then
	mkdir -p "$SELF_HOME/cap/build"
	tmp=$(mktemp -d "$SELF_HOME/cap/build/.build-XXXXXX")
	trap 'rm -rf "$tmp"' EXIT
	awk -v dir="$tmp" -v mark=%s 'f == 0 && $0 == "%s" { f = 1; next } f && $1 == mark { if (path != "") close(path); path = dir "/" $2; d = path; sub("/[^/]*$", "", d); system("mkdir -p \"" d "\""); printf "" > path; next } f && path != "" { print > path }' "$0"
	(cd "$tmp" && SRC=%s OUT=out sh -c "$build") >&2
	mv -f "$tmp/out" "$bin"
	rm -rf "$tmp"
	trap - EXIT
fi
[ -z "$EMBODY_BUILD_ONLY" ] || exit 0
exec "$bin" "$@"
%s
`, shq(build), CacheName(name), shq(mark), end, shq(files[0].Rel), end)
	for _, f := range files {
		if strings.ContainsAny(f.Rel, " \t\n") {
			return "", fmt.Errorf("source path %q has whitespace", f.Rel)
		}
		lines := strings.Split(strings.TrimSuffix(f.Text, "\n"), "\n")
		if slices.ContainsFunc(lines, func(l string) bool { return l == end || strings.HasPrefix(l, mark) }) {
			return "", fmt.Errorf("source %s contains embody's own marker line", f.Rel)
		}
		fmt.Fprintf(&b, "%s %s\n%s\n", mark, f.Rel, strings.TrimSuffix(f.Text, "\n"))
	}
	return b.String(), nil
}
