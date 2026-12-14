package main

import (
	"cmp"
	"encoding/json"
	"errors"
	"fmt"
	"maps"
	"slices"
	"strings"
	"time"
	"unicode"
)

// A treeNode is one node of a declarative behavior tree (# tree:).
//
//sumtype:decl
type treeNode interface{ isTreeNode() }

type (
	leafNode struct {
		id   int
		name string
	}
	fallbackNode struct {
		id       int
		children []treeNode
	}
	chooseNode struct {
		id       int
		children []treeNode
	}
	sequenceNode struct {
		id       int
		children []treeNode
	}
	pipeStage struct {
		slot string // empty for a sense stage or the final output stage
		node treeNode
	}
	pipeNode struct {
		id     int
		stages []pipeStage
	}
	modNode struct {
		id       int
		when     []guard
		hold     span
		forSpan  span
		until    []guard
		cooldown span
		child    treeNode
	}
)

func (*leafNode) isTreeNode()     {}
func (*fallbackNode) isTreeNode() {}
func (*chooseNode) isTreeNode()   {}
func (*sequenceNode) isTreeNode() {}
func (*pipeNode) isTreeNode()     {}
func (*modNode) isTreeNode()      {}

// treeKey identifies runtime memory for one node in one tree on one subject.
type treeKey struct {
	tree    string
	id      int
	subject string
}

// nodeMem holds per-node temporal state (holds, sequences, cooldowns).
type nodeMem struct {
	active    bool
	startStep int
	startAt   time.Time
	lastStep  int
	coolStep  int
	coolAt    time.Time
	seqIdx    int
}

// extractTreeBody pulls the tree DSL text out of a script with a "# tree:" header.
func extractTreeBody(script string) (string, bool) {
	lines := strings.Split(script, "\n")
	for i, line := range lines {
		trimmed := strings.TrimSpace(line)
		if trimmed == "# tree:" {
			return strings.Join(lines[i+1:], "\n"), true
		}
		if rest, ok := strings.CutPrefix(trimmed, "# tree: "); ok {
			body := strings.TrimSpace(rest)
			if i+1 < len(lines) {
				tail := strings.TrimSpace(strings.Join(lines[i+1:], "\n"))
				if tail != "" {
					body = body + "\n" + tail
				}
			}
			return body, true
		}
	}
	return "", false
}

// token is one lexical unit of the tree DSL.
type token struct {
	kind string // "word", "{", "}", ":", "=", ";", "\n", "eof"
	text string
	line int
}

func lexTree(src string) []token {
	var toks []token
	line := 1
	for i := 0; i < len(src); {
		var tok token
		var has bool
		tok, has, i, line = lexOne(src, i, line)
		if has {
			toks = append(toks, tok)
		}
	}
	return append(toks, token{"eof", "", line})
}

func lexOne(src string, i, line int) (token, bool, int, int) {
	ch := src[i]
	switch {
	case ch == '#':
		for i < len(src) && src[i] != '\n' {
			i++
		}
		return token{}, false, i, line
	case ch == '\n':
		return token{"\n", "\n", line}, true, i + 1, line + 1
	case strings.ContainsRune(" \t\r", rune(ch)):
		return token{}, false, i + 1, line
	case strings.ContainsRune("{}:;", rune(ch)):
		return token{string(ch), string(ch), line}, true, i + 1, line
	case ch == '=' && isStandaloneEq(src, i):
		return token{"=", "=", line}, true, i + 1, line
	}
	start := i
	for i < len(src) && !isTreeDelim(src, i) {
		i++
	}
	return token{"word", src[start:i], line}, true, i, line
}

func isStandaloneEq(src string, i int) bool {
	prevSpace := i == 0 || unicode.IsSpace(rune(src[i-1]))
	nextSpace := i+1 >= len(src) || unicode.IsSpace(rune(src[i+1]))
	return prevSpace && nextSpace
}

func isTreeDelim(src string, i int) bool {
	ch := src[i]
	if ch == ' ' || ch == '\t' || ch == '\r' || ch == '\n' || ch == '#' || ch == '{' || ch == '}' || ch == ':' || ch == ';' {
		return true
	}
	return ch == '=' && isStandaloneEq(src, i)
}

type treeParser struct {
	toks   []token
	pos    int
	nextID int
}

func parseTree(src string) (treeNode, error) {
	p := &treeParser{toks: lexTree(src)}
	p.skipSep()
	if p.peek().kind == "eof" {
		return nil, errors.New("empty # tree: body")
	}
	n, err := p.parseExpr()
	if err != nil {
		return nil, err
	}
	p.skipSep()
	if p.peek().kind != "eof" {
		t := p.peek()
		return nil, fmt.Errorf("line %d: unexpected %q", t.line, t.text)
	}
	return n, nil
}

func (p *treeParser) id() int {
	p.nextID++
	return p.nextID
}

func (p *treeParser) peek() token {
	if p.pos >= len(p.toks) {
		return token{kind: "eof"}
	}
	return p.toks[p.pos]
}

func (p *treeParser) next() token {
	t := p.peek()
	if p.pos < len(p.toks) {
		p.pos++
	}
	return t
}

func (p *treeParser) skipSep() {
	for p.peek().kind == "\n" || p.peek().kind == ";" {
		p.next()
	}
}

func (p *treeParser) expect(kind string) error {
	p.skipSep()
	t := p.next()
	if t.kind != kind {
		return fmt.Errorf("line %d: expected %q, got %q", t.line, kind, cmp.Or(t.text, t.kind))
	}
	return nil
}

func isModifierWord(w string) bool {
	return w == "when" || w == "hold" || w == "latch" || w == "for" || w == "until" || w == "cooldown"
}

func (p *treeParser) parseExpr() (treeNode, error) {
	p.skipSep()
	t := p.peek()
	if t.kind != "word" {
		return nil, fmt.Errorf("line %d: expected expression, got %q", t.line, cmp.Or(t.text, t.kind))
	}
	switch t.text {
	case "fallback", "choose", "sequence":
		return p.parseBlock(p.next().text)
	case "pipe":
		p.next()
		return p.parsePipe()
	}
	if isModifierWord(t.text) {
		return p.parseDecorated()
	}
	name := p.next().text
	if !validIdent(name) {
		return nil, fmt.Errorf("line %d: invalid command name %q", t.line, name)
	}
	return &leafNode{id: p.id(), name: name}, nil
}

func validIdent(s string) bool {
	if s == "" {
		return false
	}
	for _, r := range s {
		if !unicode.IsLetter(r) && !unicode.IsDigit(r) && r != '_' && r != '-' {
			return false
		}
	}
	return true
}

func (p *treeParser) parseBlock(kind string) (treeNode, error) {
	if err := p.expect("{"); err != nil {
		return nil, err
	}
	var children []treeNode
	for {
		p.skipSep()
		if p.peek().kind == "}" {
			p.next()
			break
		}
		if p.peek().kind == "eof" {
			return nil, fmt.Errorf("unclosed %s block", kind)
		}
		ch, err := p.parseExpr()
		if err != nil {
			return nil, err
		}
		children = append(children, ch)
	}
	if len(children) == 0 {
		return nil, fmt.Errorf("%s block cannot be empty", kind)
	}
	switch kind {
	case "fallback":
		return &fallbackNode{id: p.id(), children: children}, nil
	case "choose":
		return &chooseNode{id: p.id(), children: children}, nil
	default:
		return &sequenceNode{id: p.id(), children: children}, nil
	}
}

func (p *treeParser) parsePipe() (treeNode, error) {
	if err := p.expect("{"); err != nil {
		return nil, err
	}
	var stages []pipeStage
	for {
		p.skipSep()
		if p.peek().kind == "}" {
			p.next()
			break
		}
		if p.peek().kind == "eof" {
			return nil, errors.New("unclosed pipe block")
		}
		st, err := p.parsePipeStage()
		if err != nil {
			return nil, err
		}
		stages = append(stages, st)
	}
	if len(stages) == 0 {
		return nil, errors.New("pipe block cannot be empty")
	}
	return &pipeNode{id: p.id(), stages: stages}, nil
}

func (p *treeParser) parsePipeStage() (pipeStage, error) {
	if p.peek().kind == "word" && p.pos+1 < len(p.toks) && p.toks[p.pos+1].kind == "=" {
		slotTok := p.next()
		if !validIdent(slotTok.text) || isWorldSlot(slotTok.text) {
			return pipeStage{}, fmt.Errorf("line %d: invalid slot name %q", slotTok.line, slotTok.text)
		}
		p.next() // consume "="
		n, err := p.parseExpr()
		if err != nil {
			return pipeStage{}, err
		}
		return pipeStage{slot: slotTok.text, node: n}, nil
	}
	n, err := p.parseExpr()
	if err != nil {
		return pipeStage{}, err
	}
	return pipeStage{node: n}, nil
}

func (p *treeParser) parseDecorated() (treeNode, error) {
	m := &modNode{id: p.id()}
	for p.peek().kind == "word" && isModifierWord(p.peek().text) {
		if err := p.parseModifier(m); err != nil {
			return nil, err
		}
	}
	if err := p.expect(":"); err != nil {
		return nil, err
	}
	child, err := p.parseExpr()
	if err != nil {
		return nil, err
	}
	m.child = child
	return m, nil
}

func (p *treeParser) parseModifier(m *modNode) error {
	kw := p.next()
	switch kw.text {
	case "when":
		gs := p.readGuardWords()
		if len(gs) == 0 {
			return fmt.Errorf("line %d: when requires at least one guard", kw.line)
		}
		for _, g := range gs {
			if err := validateGuard(g, false); err != nil {
				return fmt.Errorf("line %d: %w", kw.line, err)
			}
		}
		m.when = append(m.when, parseGuards(false, gs...)...)
	case "until":
		gs := p.readGuardWords()
		if len(gs) == 0 {
			return fmt.Errorf("line %d: until requires at least one guard", kw.line)
		}
		for _, g := range gs {
			if err := validateGuard(g, false); err != nil {
				return fmt.Errorf("line %d: %w", kw.line, err)
			}
		}
		m.until = append(m.until, parseGuards(false, gs...)...)
	case "hold", "latch", "for", "cooldown":
		return p.parseSpanMod(m, kw)
	}
	return nil
}

func (p *treeParser) parseSpanMod(m *modNode, kw token) error {
	val := p.next()
	sp, ok := parseSpan(val.text)
	if val.kind != "word" || !ok {
		return fmt.Errorf("line %d: %s expects a positive duration or step count, got %q", kw.line, kw.text, val.text)
	}
	switch kw.text {
	case "hold", "latch":
		m.hold = sp
	case "for":
		m.forSpan = sp
	case "cooldown":
		m.cooldown = sp
	}
	return nil
}

func (p *treeParser) readGuardWords() []string {
	var gs []string
	for p.peek().kind == "word" && !isModifierWord(p.peek().text) {
		gs = append(gs, p.next().text)
	}
	return gs
}

// walkTree visits every node in n.
func walkTree(n treeNode, f func(treeNode)) {
	if n == nil {
		return
	}
	f(n)
	switch t := n.(type) {
	case *leafNode:
	case *fallbackNode:
		for _, ch := range t.children {
			walkTree(ch, f)
		}
	case *chooseNode:
		for _, ch := range t.children {
			walkTree(ch, f)
		}
	case *sequenceNode:
		for _, ch := range t.children {
			walkTree(ch, f)
		}
	case *pipeNode:
		for _, st := range t.stages {
			walkTree(st.node, f)
		}
	case *modNode:
		walkTree(t.child, f)
	}
}

// treeRefs returns every leaf/subtree name referenced by n.
func treeRefs(n treeNode) []string {
	var refs []string
	walkTree(n, func(cur treeNode) {
		if l, ok := cur.(*leafNode); ok && !slices.Contains(refs, l.name) {
			refs = append(refs, l.name)
		}
	})
	return refs
}

// treeGuardRoots returns top-level keys read by guards inside n (for slot ordering).
func treeGuardRoots(n treeNode) []string {
	var roots []string
	walkTree(n, func(cur treeNode) {
		m, ok := cur.(*modNode)
		if !ok {
			return
		}
		for _, g := range append(slices.Clone(m.when), m.until...) {
			roots = append(roots, g.root())
		}
	})
	return roots
}

// validateTrees checks every parsed tree in g for missing references and cycles.
func validateTrees(g map[string]*edge) string {
	for _, name := range slices.Sorted(maps.Keys(g)) {
		e := g[name]
		if e.treeErr != "" {
			return fmt.Sprintf("%s: invalid # tree:: %s", name, e.treeErr)
		}
		if e.tree == nil {
			continue
		}
		for _, ref := range treeRefs(e.tree) {
			if g[ref] == nil {
				return fmt.Sprintf("%s: # tree: references unknown command %q", name, ref)
			}
		}
		if bad := treeCycle(g, name, []string{name}); bad != "" {
			return bad
		}
	}
	return ""
}

func treeCycle(g map[string]*edge, cur string, stack []string) string {
	e := g[cur]
	if e == nil || e.tree == nil {
		return ""
	}
	for _, ref := range treeRefs(e.tree) {
		if slices.Contains(stack, ref) {
			return fmt.Sprintf("cyclic # tree: reference: %s -> %s", strings.Join(stack, " -> "), ref)
		}
		if bad := treeCycle(g, ref, append(stack, ref)); bad != "" {
			return bad
		}
	}
	return ""
}

// A command under a world shard may have no explicit # owns header.
// Route its field membership and withdrawal signal to the enclosing slot.
// A named pipe stage is more specific than the surrounding tree.
func inheritTreeSlots(g map[string]*edge) {
	if !hasTree(g) {
		return
	}
	for _, name := range slices.Sorted(maps.Keys(g)) {
		leaf := g[name]
		if leaf.owns != "" || leaf.sense {
			continue
		}
		if slot := treePipeSlot(g, name); slot != "" {
			leaf.treeSlot = slot
			continue
		}
		for _, root := range g {
			if root.tree == nil || !isWorldSlot(root.owns) {
				continue
			}
			if subtreeContains(g, root.tree, name, map[string]bool{}) && (leaf.treeSlot == "" || root.owns < leaf.treeSlot) {
				leaf.treeSlot = root.owns
			}
		}
	}
}

// treeOwned returns the set of commands referenced inside any tree on the same
// slot (or inside a pipe stage publishing to that slot, or subtrees referenced
// by another tree), so they do not compete as top-level peers on the slot.
func treeOwned(g map[string]*edge, slot string) map[string]bool {
	owned := map[string]bool{}
	for _, e := range g {
		if e.tree == nil {
			continue
		}
		collectOwned(g, e.tree, e.slot(), slot, owned)
	}
	return owned
}

func collectOwned(g map[string]*edge, n treeNode, curSlot, targetSlot string, owned map[string]bool) {
	if pn, ok := n.(*pipeNode); ok {
		for _, st := range pn.stages {
			s := cmp.Or(st.slot, curSlot)
			collectOwned(g, st.node, s, targetSlot, owned)
		}
		return
	}
	walkTree(n, func(cur treeNode) {
		l, ok := cur.(*leafNode)
		if !ok || g[l.name] == nil {
			return
		}
		if curSlot == targetSlot || g[l.name].owns == "" {
			owned[l.name] = true
		}
	})
}

// treePipeSlot returns the pipe stage slot that owns name, if any.
func treePipeSlot(g map[string]*edge, name string) string {
	var found string
	for _, e := range g {
		if e.tree == nil {
			continue
		}
		if s := findPipeSlot(g, e.tree, name); s != "" && (found == "" || s < found) {
			found = s
		}
	}
	return found
}

func findPipeSlot(g map[string]*edge, n treeNode, target string) string {
	found := ""
	walkTree(n, func(cur treeNode) {
		if found != "" {
			return
		}
		pn, ok := cur.(*pipeNode)
		if !ok {
			return
		}
		for _, st := range pn.stages {
			if st.slot != "" && subtreeContains(g, st.node, target, map[string]bool{}) {
				found = st.slot
				return
			}
		}
	})
	return found
}

// treePipeSenses returns sense commands explicitly driven inside a pipe stage.
func treePipeSenses(g map[string]*edge) map[string]bool {
	driven := map[string]bool{}
	for _, e := range g {
		if e.tree == nil {
			continue
		}
		walkTree(e.tree, func(cur treeNode) {
			pn, ok := cur.(*pipeNode)
			if !ok {
				return
			}
			for _, st := range pn.stages {
				if l, ok := st.node.(*leafNode); ok && st.slot == "" && g[l.name] != nil && g[l.name].sense {
					driven[l.name] = true
				}
			}
		})
	}
	return driven
}

// treeHasFallback reports whether name appears inside a fallback block with at
// least one sibling after it, so withdrawing name falls through cleanly.
func treeHasFallback(g map[string]*edge, name string) bool {
	for _, e := range g {
		if e.tree == nil {
			continue
		}
		found := false
		walkTree(e.tree, func(cur treeNode) {
			fb, ok := cur.(*fallbackNode)
			if !ok || found {
				return
			}
			for i := 0; i < len(fb.children)-1; i++ {
				if subtreeContains(g, fb.children[i], name, map[string]bool{}) {
					found = true
					return
				}
			}
		})
		if found {
			return true
		}
	}
	return false
}

// treeIsFallbackTarget reports whether name sits in a non-first branch of any fallback.
func treeIsFallbackTarget(g map[string]*edge, name string) bool {
	for _, e := range g {
		if e.tree == nil {
			continue
		}
		found := false
		walkTree(e.tree, func(cur treeNode) {
			fb, ok := cur.(*fallbackNode)
			if !ok || found {
				return
			}
			for i := 1; i < len(fb.children); i++ {
				if subtreeContains(g, fb.children[i], name, map[string]bool{}) {
					found = true
					return
				}
			}
		})
		if found {
			return true
		}
	}
	return false
}

func subtreeContains(g map[string]*edge, n treeNode, target string, seen map[string]bool) bool {
	found := false
	walkTree(n, func(cur treeNode) {
		if found {
			return
		}
		l, ok := cur.(*leafNode)
		if !ok {
			return
		}
		if l.name == target {
			found = true
			return
		}
		if !seen[l.name] && g[l.name] != nil && g[l.name].tree != nil {
			seen[l.name] = true
			if subtreeContains(g, g[l.name].tree, target, seen) {
				found = true
			}
		}
	})
	return found
}

type evalStatus int

const (
	evalFail evalStatus = iota
	evalRun
	evalDone
)

type evalRes struct {
	status evalStatus
	props  []*proposal
	line   []byte
	failed bool
}

func (a *agent) memOf(tree string, id int, state map[string]any) *nodeMem {
	k := treeKey{tree: tree, id: id, subject: subjectOf(state)}
	m := a.treeMem[k]
	if m == nil {
		m = &nodeMem{}
		a.treeMem[k] = m
	}
	return m
}

func (a *agent) spanElapsed(m *nodeMem, sp span) bool {
	if sp.steps > 0 && a.step-m.startStep >= sp.steps {
		return true
	}
	return sp.dur > 0 && time.Since(m.startAt) >= sp.dur
}

func (a *agent) startCooldown(m *nodeMem, sp span) {
	if sp == (span{}) {
		return
	}
	m.coolStep, m.coolAt = 0, time.Time{}
	if sp.steps > 0 {
		m.coolStep = a.step + sp.steps
	}
	if sp.dur > 0 {
		m.coolAt = time.Now().Add(sp.dur)
	}
}

func (a *agent) cooling(m *nodeMem, sp span) bool {
	if sp == (span{}) {
		return false
	}
	if m.coolStep > 0 && a.step < m.coolStep {
		return true
	}
	return !m.coolAt.IsZero() && time.Now().Before(m.coolAt)
}

func (a *agent) evalTreeRoot(e *edge, state map[string]any, line []byte) ([]*proposal, []byte, bool) {
	res := a.evalNode(e.name, e.tree, state, line)
	if res.line != nil {
		line = res.line
	}
	return res.props, line, res.failed
}

func (a *agent) evalNode(tree string, n treeNode, state map[string]any, line []byte) evalRes {
	switch t := n.(type) {
	case *leafNode:
		return a.evalLeaf(t.name, state, line)
	case *fallbackNode:
		return a.evalFallback(tree, t, state, line)
	case *chooseNode:
		return a.evalChoose(tree, t, state, line)
	case *sequenceNode:
		return a.evalSequence(tree, t, state, line)
	case *pipeNode:
		return a.evalPipe(tree, t, state, line)
	case *modNode:
		return a.evalMod(tree, t, state, line)
	}
	return evalRes{status: evalFail, line: line}
}

func (a *agent) evalLeaf(name string, state map[string]any, line []byte) evalRes {
	e := a.graph[name]
	if e == nil {
		return evalRes{status: evalFail, line: line}
	}
	if e.tree != nil {
		if len(e.when) > 0 && !holdsAll(e.when, state, nil) {
			return evalRes{status: evalFail, line: line}
		}
		return a.evalNode(e.name, e.tree, state, line)
	}
	if a.off(e.name) {
		return evalRes{status: evalFail, line: line}
	}
	if len(e.when) > 0 && !holdsAll(e.when, state, nil) {
		return evalRes{status: evalFail, line: line}
	}
	p, err := a.propose(e, state, line)
	if err != nil {
		a.withdraw(e.name, causeFailed, err.Error(), line, 0, "")
		return evalRes{status: evalFail, line: line, failed: true}
	}
	if r := a.reflex(e.name); r.held == causeFailed {
		r.held = ""
	}
	if !(p.want > 0) {
		return evalRes{status: evalFail, line: line}
	}
	return evalRes{status: evalRun, props: []*proposal{p}, line: line}
}

func (a *agent) evalFallback(tree string, fb *fallbackNode, state map[string]any, line []byte) evalRes {
	failed := false
	for _, ch := range fb.children {
		res := a.evalNode(tree, ch, state, line)
		if res.line != nil {
			line = res.line
		}
		failed = failed || res.failed
		if res.status == evalRun && len(res.props) > 0 {
			res.failed = failed
			res.line = line
			return res
		}
	}
	return evalRes{status: evalFail, line: line, failed: failed}
}

func (a *agent) evalChoose(tree string, cn *chooseNode, state map[string]any, line []byte) evalRes {
	var props []*proposal
	failed := false
	for _, ch := range cn.children {
		res := a.evalNode(tree, ch, state, line)
		if res.line != nil {
			line = res.line
		}
		failed = failed || res.failed
		if res.status == evalRun {
			props = append(props, res.props...)
		}
	}
	if len(props) == 0 {
		return evalRes{status: evalFail, line: line, failed: failed}
	}
	return evalRes{status: evalRun, props: props, line: line, failed: failed}
}

func (a *agent) evalSequence(tree string, sq *sequenceNode, state map[string]any, line []byte) evalRes {
	m := a.memOf(tree, sq.id, state)
	if m.active && m.lastStep != a.step-1 {
		m.active, m.seqIdx = false, 0
	}
	failed := false
	for m.seqIdx < len(sq.children) {
		res := a.evalNode(tree, sq.children[m.seqIdx], state, line)
		if res.line != nil {
			line = res.line
		}
		failed = failed || res.failed
		switch res.status {
		case evalRun:
			m.active, m.lastStep = true, a.step
			res.failed, res.line = failed, line
			return res
		case evalDone:
			m.seqIdx++
		case evalFail:
			m.active, m.seqIdx = false, 0
			return evalRes{status: evalFail, line: line, failed: failed}
		}
	}
	m.active, m.seqIdx = false, 0
	return evalRes{status: evalDone, line: line, failed: failed}
}

func (a *agent) evalPipe(tree string, pn *pipeNode, state map[string]any, line []byte) evalRes {
	failed := false
	for i, st := range pn.stages {
		last := i == len(pn.stages)-1
		if st.slot == "" && !last {
			line = a.evalPipeSense(st.node, state, line)
			continue
		}
		// A pipe can withdraw a leaf. Settle before its selector runs.
		if len(a.pipeFed) > 0 {
			a.check(state, line, piped)
		}
		res := a.evalNode(tree, st.node, state, line)
		if res.line != nil {
			line = res.line
		}
		failed = failed || res.failed
		if last && st.slot == "" {
			res.failed, res.line = failed, line
			return res
		}
		if res.status == evalRun && len(res.props) > 0 {
			plan := slotPlan{slot: st.slot, props: res.props}
			a.rank(&plan, state, line)
			if plan.chosen != nil {
				line = a.publish(st.slot, plan.chosen, state, line)
				a.accept(&plan, state, line)
			} else {
				line = a.latch(st.slot, state, line)
			}
			a.tell(&plan, line)
		} else {
			line = a.latch(st.slot, state, line)
		}
	}
	return evalRes{status: evalFail, line: line, failed: failed}
}

func (a *agent) evalPipeSense(n treeNode, state map[string]any, line []byte) []byte {
	l, ok := n.(*leafNode)
	if !ok {
		return line
	}
	e := a.graph[l.name]
	if e == nil || !e.sense || !holdsAll(e.senses, state, nil) {
		return line
	}
	seen, err := a.look(e, state, line)
	if err != nil {
		a.note("embody.failed", map[string]any{"name": e.name, "why": err.Error()})
		return line
	}
	a.merge(state, seen)
	for k := range seen {
		a.pipeFed[k] = a.pipeFed[k] || a.sensed[k]
	}
	if out, err := json.Marshal(state); err == nil {
		return out
	}
	return line
}

func (m *modNode) latches() bool {
	return m.hold != (span{}) || m.forSpan != (span{}) || len(m.until) > 0
}

func (a *agent) evalMod(tree string, m *modNode, state map[string]any, line []byte) evalRes {
	mem := a.memOf(tree, m.id, state)
	if mem.active && mem.lastStep != a.step-1 {
		mem.active = false
	}
	if mem.active {
		return a.evalModActive(tree, m, mem, state, line)
	}
	if a.cooling(mem, m.cooldown) || (len(m.when) > 0 && !holdsAll(m.when, state, nil)) {
		return evalRes{status: evalFail, line: line}
	}
	if len(m.until) > 0 && holdsAll(m.until, state, nil) {
		return evalRes{status: evalDone, line: line}
	}
	res := a.evalNode(tree, m.child, state, line)
	if res.status == evalRun && m.latches() {
		mem.active, mem.startStep, mem.startAt, mem.lastStep = true, a.step, time.Now(), a.step
	}
	if res.status == evalDone {
		a.startCooldown(mem, m.cooldown)
	}
	return res
}

func (a *agent) evalModActive(tree string, m *modNode, mem *nodeMem, state map[string]any, line []byte) evalRes {
	dur := m.hold
	if m.forSpan != (span{}) {
		dur = m.forSpan
	}
	if (len(m.until) > 0 && holdsAll(m.until, state, nil)) || (dur != (span{}) && a.spanElapsed(mem, dur)) {
		mem.active = false
		a.startCooldown(mem, m.cooldown)
		return evalRes{status: evalDone, line: line}
	}
	if m.hold == (span{}) && len(m.when) > 0 && !holdsAll(m.when, state, nil) {
		mem.active = false
		a.startCooldown(mem, m.cooldown)
		return evalRes{status: evalFail, line: line}
	}
	res := a.evalNode(tree, m.child, state, line)
	if res.status == evalRun {
		mem.lastStep = a.step
		return res
	}
	mem.active = false
	a.startCooldown(mem, m.cooldown)
	return res
}

func hasTree(g map[string]*edge) bool {
	for _, e := range g {
		if e.tree != nil {
			return true
		}
	}
	return false
}
