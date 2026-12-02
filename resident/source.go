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

func WriteHeader(dir string) error {
	path := filepath.Join(dir, HeaderName)
	if have, err := os.ReadFile(path); err == nil && string(have) == Header {
		return nil
	}
	if err := os.MkdirAll(dir, 0o755); err != nil {
		return fmt.Errorf("make %s: %w", dir, err)
	}
	if err := os.WriteFile(path, []byte(Header), 0o644); err != nil {
		return fmt.Errorf("write %s: %w", path, err)
	}
	return nil
}

type File struct {
	Rel  string
	Text string
}

var includeRe = regexp.MustCompile(`(?m)^[ \t]*#[ \t]*include[ \t]*"([^"]+)"`)

func Gather(main string, extra ...string) ([]File, error) {
	root := filepath.Dir(main)
	var files []File
	seen := map[string]bool{}
	var walk func(path string) error
	walk = func(path string) error {
		rel, err := filepath.Rel(root, path)
		if err != nil || rel == ".." || strings.HasPrefix(rel, ".."+string(filepath.Separator)) {
			return fmt.Errorf("%s is outside %s, the folder of the main source", path, root)
		}
		if seen[rel] {
			return nil
		}
		seen[rel] = true
		b, err := os.ReadFile(path)
		if err != nil {
			return fmt.Errorf("read source %s: %w", path, err)
		}
		if !utf8.Valid(b) || bytes.IndexByte(b, 0) >= 0 {
			return fmt.Errorf("source %s is not text", path)
		}
		files = append(files, File{Rel: filepath.ToSlash(rel), Text: string(b)})
		for _, m := range includeRe.FindAllSubmatch(b, -1) {
			inc := filepath.Join(filepath.Dir(path), string(m[1]))
			if _, err := os.Stat(inc); err != nil {
				continue
			}
			if err := walk(inc); err != nil {
				return fmt.Errorf("included from %s: %w", rel, err)
			}
		}
		return nil
	}
	for _, path := range append([]string{main}, extra...) {
		if err := walk(path); err != nil {
			return nil, fmt.Errorf("gather %s: %w", path, err)
		}
	}
	return files, nil
}

func DefaultBuild(main string) string {
	switch strings.ToLower(filepath.Ext(main)) {
	case ".c":
		return `cc -O3 -march=native -o "$OUT" "$SRC" -lm`
	case ".cc", ".cpp", ".cxx":
		return `c++ -O3 -march=native -o "$OUT" "$SRC" -lm`
	}
	return ""
}

func IsScript(b []byte) bool {
	return bytes.HasPrefix(b, []byte("#!")) && utf8.Valid(b) && bytes.IndexByte(b, 0) < 0
}

func shq(s string) string { return "'" + strings.ReplaceAll(s, "'", `'\''`) + "'" }

func cacheName(name string) string { return strings.ReplaceAll(name, "/", "_") }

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
key=$( { printf '%%s\n%%s\n' %s "$build"; "$tool" --version 2>&1 | head -n 1; uname -m; grep -m 1 'model name' /proc/cpuinfo 2>/dev/null || true; } | sha256sum | cut -c 1-16)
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
`, shq(build), shq(sum), cacheName(name), shq(mark), end, shq(files[0].Rel), end)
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

func CommandScript(cmdLine string) string {
	return "#!/bin/sh\nexec " + cmdLine + "\n"
}
