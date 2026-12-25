#!/usr/bin/env python3
"""Is the cut body the same program as the original?   python3 same_code.py [ORIGINAL] [NEW]   (exit code 0: yes)

1. Every function, method and class of the original is looked up in the new body under its old module and name, through the
   imports; methods through the base classes. Its syntax tree, docstrings apart, must be identical.
2. A split function is listed in SPLITS. Its parts are put back in place of the calls; the result must be the original tree.
3. Module-level statements and class-level statements are compared as a whole: what was lost, what was added.
4. Every global name that a piece of code uses must lead to the same definition as before (import aliases included).
5. Every name a module defined can still be imported from it. All other files must be byte for byte the same.
"""
import ast, builtins, sys
from collections import Counter
from pathlib import Path

A = Path(sys.argv[1] if len(sys.argv) > 1 else "/root/kbody")
B = Path(sys.argv[2] if len(sys.argv) > 2 else "/root/kcut/body")

# split function -> [(what stands there now, the part it calls, statements at the head of the part that only repeat the caller's locals,
#                     what the part's `return X` becomes, statements that follow the part)]
SPLITS = {
    ("tasks", "TaskRung._ground"): [
        ("self._search_on(state)\nreturn", "_search_on", "bus = self.ctx.bus", None, ""),
        ("self._approach(state, seen)", "_approach", "bus, name = self.ctx.bus, self.name", None, "")],
    ("tasks", "TaskRung._seen"): [
        ("return self._seen_object(eye, state)", "_seen_object", "", None, ""),
        ("f = self._door_edge(f)", "_door_edge", "", lambda v: ast.Assign([ast.Name("f", ast.Store())], v), "")],
    ("tasks", "TaskRung._choose"): [
        ("pool, now = self._door_skills(pool, trust)\nif now:\n    return now", "_door_skills", "",
         lambda v: None if ast.unparse(v) == "(pool, None)" else ast.Return(v.elts[1]), "")],
    ("manip", "ManipServo._advance"): [
        ("self._park(state, s, dur)\nreturn", "_park", "", None, "return"),
        ("self._probe(state, meas, s)\nreturn", "_probe", "", None, "return")],
}
# one table is put together from the skill files: ANCHORS = {**DRAWER, ...}. Its value is compared instead.
MERGED = {("tasks", "ANCHORS")}

dump = lambda n: ast.dump(n)
DEFS = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)


def bare(node):
    """a copy of the tree without docstrings"""
    node = ast.parse(ast.unparse(node)).body[0]
    for n in ast.walk(node):
        if isinstance(n, DEFS) and ast.get_docstring(n, clean=False) is not None:
            n.body = n.body[1:] or [ast.Pass()]
    return node


def is_doc(n):
    return isinstance(n, ast.Expr) and isinstance(n.value, ast.Constant) and isinstance(n.value.value, str)


def stored(stmt):
    inner = {id(x) for c in ast.walk(stmt) if isinstance(c, ast.comprehension) for x in ast.walk(c.target)}
    return {n.id for n in ast.walk(stmt) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store) and id(n) not in inner}


class Body:
    def __init__(self, root):
        self.root, self.names, self.loose, self.trees = root, {}, {}, {}
        for p in sorted(root.glob("*.py")):
            m, tree = p.stem, ast.parse(p.read_text())
            names, self.loose[m], self.trees[m] = {}, [], tree
            for n in tree.body:
                if isinstance(n, ast.ImportFrom):
                    for a in n.names:
                        assert a.name != "*", f"{p.name}: star import"
                        names[a.asname or a.name] = ("from", n.module, a.name)
                elif isinstance(n, ast.Import):
                    for a in n.names:
                        names[a.asname or a.name.split(".")[0]] = ("module", a.name, None)
                elif isinstance(n, DEFS):
                    assert n.name not in names, f"{p.name}: {n.name} defined twice"
                    names[n.name] = ("here", m, n)
                elif not is_doc(n):
                    self.loose[m].append(n)
                    for x in stored(n):
                        names[x] = ("here", m, n)
            self.names[m] = names

    def find(self, m, x):
        """where the name x of module m comes from in the end: ("here", module, node), ("outside", module, name), ("module", name, None) or None"""
        got = self.names[m].get(x)
        while got and got[0] == "from":
            if got[1] not in self.names:
                return "outside", got[1], got[2]
            got = self.names[got[1]].get(got[2])
        return got

    def members(self, m, cls):
        """methods and other statements of a class with its bases inside the body, the module each is in, names that occur twice"""
        todo, seen, methods, loose, twice, outer = [(m, cls)], set(), {}, [], [], []
        while todo:
            m, c = todo.pop(0)
            if id(c) in seen:
                continue
            seen.add(id(c))
            for n in c.body:
                if isinstance(n, DEFS):
                    twice += [n.name] if n.name in methods else []
                    methods[n.name] = (m, n)
                elif not is_doc(n):
                    loose.append((m, n))
            for b in c.bases:
                got = self.find(m, b.id) if isinstance(b, ast.Name) else None
                if got and got[0] == "here" and isinstance(got[2], ast.ClassDef):
                    todo.append((got[1], got[2]))
                else:
                    outer.append(ast.unparse(b))
        names = Counter(x for _, n in loose for x in stored(n))
        return methods, loose, twice + [x for x, k in names.items() if k > 1] + [x for x in names if x in methods], outer


def put_back(fn, parts, methods):
    """the split function with its parts in place of the calls"""
    fn = bare(fn)
    done = []
    for now, part, head, ret, tail in parts:
        want, body = [dump(n) for n in ast.parse(_fn(now)).body[0].body], bare(methods[part][1]).body
        if head:
            assert dump(body[0]) == dump(ast.parse(head).body[0]), f"{part}: unexpected head"
            body = body[1:]
        if ret:
            class Returns(ast.NodeTransformer):
                def visit_Return(self, n):
                    return ret(n.value)
            body = [x for x in (Returns().visit(n) for n in body) if x is not None]
        body = body + (ast.parse(_fn(tail)).body[0].body if tail else [])
        for n in ast.walk(fn):
            for field in ("body", "orelse"):
                L = getattr(n, field, None)
                if isinstance(L, list):
                    for i in range(len(L)):
                        if [dump(x) for x in L[i:i + len(want)]] == want:
                            L[i:i + len(want)] = body
                            done.append(part)
                            break
        args = [a.arg for a in methods[part][1].args.args]
        call = next(c for c in ast.walk(ast.parse(_fn(now))) if isinstance(c, ast.Call))
        assert args == ["self"] + [a.id for a in call.args], f"{part}: parameters are not the caller's own names"
    assert sorted(done) == sorted(p[1] for p in parts), f"parts put back: {done}"
    return ast.parse(ast.unparse(ast.fix_missing_locations(fn))).body[0]


def _fn(text):
    return "def f():\n" + "\n".join("    " + l for l in text.split("\n"))


def same_names(old, new, m, a, n, b):
    """global names used in tree a (module m of old) that lead elsewhere from tree b (module n of new)"""
    bad = []
    for x in sorted({k.id for t in (a, b) for k in ast.walk(t) if isinstance(k, ast.Name)}):
        p, q = old.find(m, x), new.find(n, x)
        if p is None and (q is None or not hasattr(builtins, x) and x not in {k.id for k in ast.walk(b) if isinstance(k, ast.Name) and isinstance(k.ctx, ast.Load)}):
            continue
        if p is not None and p[0] == "here":            # the same place that the old module's name leads to
            r = new.find(p[1], x if x in new.names[p[1]] else "") if old.names[m][x][0] == "here" else new.find(p[1], old.names[m][x][2])
            ok = q is not None and r is not None and q[0] == "here" and q[2] is r[2]
        else:
            ok = p == q
        if not ok:
            bad.append(x)
    return bad


def main():
    old, new = Body(A), Body(B)
    same, split, differ, notes, used = 0, [], [], [], set()

    def compare(label, m, a, n, b, key=None, methods=None):
        nonlocal same
        used.add(id(b))
        ok = dump(bare(a)) == dump(bare(b))
        if not ok and key in SPLITS:
            try:
                whole = put_back(b, SPLITS[key], methods)
                ok = dump(whole) == dump(bare(a))
            except (AssertionError, KeyError, StopIteration) as err:
                notes.append(f"{label}: {err}")
            if ok:
                split.append(f"{label} -> " + ", ".join(p[1] for p in SPLITS[key]))
                for p in SPLITS[key]:
                    k, part = methods[p[1]]
                    used.add(id(part))
                    lost = [x for x in same_names(old, new, m, a, k, part) if x in {y.id for y in ast.walk(part) if isinstance(y, ast.Name)}]
                    if lost:
                        differ.append(f"{label}/{p[1]}: names lead elsewhere: {lost}")
                here = {y.id for y in ast.walk(b) if isinstance(y, ast.Name)}
                lost = [x for x in same_names(old, new, m, a, n, b) if x in here]
                if lost:
                    differ.append(f"{label}: names lead elsewhere: {lost}")
                return
        elif ok:
            lost = same_names(old, new, m, a, n, b)
            if not lost:
                same += 1
                return
            differ.append(f"{label}: names lead elsewhere: {lost}")
            return
        differ.append(f"{label}: tree differs")

    for m, names in old.names.items():
        if m not in new.names:
            differ.append(f"{m}.py is gone")
            continue
        for x, (kind, _, a) in names.items():
            if kind != "here":
                continue
            got = new.find(m, x)
            if got is None or got[0] != "here":
                differ.append(f"{m}.{x}: cannot be imported from {m} any more")
                continue
            _, n, b = got
            if isinstance(a, ast.ClassDef) and isinstance(b, ast.ClassDef):
                am, al, over, ao = old.members(m, a)     # over: what a subclass redefines, before as now
                bm, bl, twice, bo = new.members(n, b)
                if twice != over:
                    differ.append(f"{m}.{x}: defined in more than one part: {twice}")
                if ao != bo or [dump(d) for d in a.decorator_list] != [dump(d) for d in b.decorator_list] or [dump(k) for k in a.keywords] != [dump(k) for k in b.keywords]:
                    differ.append(f"{m}.{x}: bases or decorators differ")
                p, q = Counter(dump(s) for _, s in al), Counter(dump(s) for _, s in bl)
                if p != q:
                    differ.append(f"{m}.{x}: class-level statements differ: lost {len(p - q)}, added {len(q - p)}")
                else:
                    for k, s in bl:
                        t = next(s0 for _, s0 in al if dump(s0) == dump(s))
                        lost = same_names(old, new, m, t, k, s)
                        if lost:
                            differ.append(f"{m}.{x}: class-level names lead elsewhere: {lost}")
                    same += 1                               # the class itself: bases, decorators, class-level statements
                for f, (_, fa) in am.items():
                    if f in bm:
                        compare(f"{m}.{x}.{f}", m, fa, *bm[f], key=(m, f"{x}.{f}"), methods=bm)
                    else:
                        differ.append(f"{m}.{x}.{f}: lost")
                added = [f for f, (_, fb) in bm.items() if f not in am and id(fb) not in used]
                if added:
                    differ.append(f"{m}.{x}: methods added: {added}")
            elif isinstance(a, DEFS) and isinstance(b, DEFS):
                compare(f"{m}.{x}", m, a, n, b)

    # module-level statements
    where = lambda body: Counter((dump(s)) for L in body.loose.values() for s in L)
    p, q = where(old), where(new)
    text = {dump(s): f"{m}: {ast.unparse(s)[:100]}" for body in (new, old) for m, L in body.loose.items() for s in L}
    lost, added = list((p - q).elements()), list((q - p).elements())
    merged = []
    for m, x in MERGED:
        a, (_, n, b) = old.find(m, x)[2], new.find(m, x)
        parts = [new.find(n, v.id)[2] for k, v in zip(b.value.keys, b.value.values) if k is None]
        whole = {k: v for t in parts for k, v in ast.literal_eval(t.value).items()}
        if list(whole.items()) == list(ast.literal_eval(a.value).items()) and len(parts) == len(b.value.keys):
            merged.append(f"{m}.{x}: put together in {n}.py from {len(parts)} skill files, same value, same order")
            lost.remove(dump(a)); added.remove(dump(b))
            for t in parts:
                added.remove(dump(t))
    for m, L in old.loose.items():                      # and what their names lead to
        for a in L:
            if dump(a) in {dump(old.find(*k)[2]) for k in MERGED}:
                continue
            for x in stored(a):
                got = new.find(m, x)
                if got and got[0] == "here" and dump(got[2]) == dump(a):
                    bad = same_names(old, new, m, a, got[1], got[2])
                    if bad:
                        differ.append(f"{m}.{x}: names lead elsewhere: {bad}")
                elif got:
                    differ.append(f"{m}.{x}: another statement than before")
    before = {id(n) for t in old.trees.values() for n in t.body}
    kept = {id(n) for m in old.names for x, g in old.names[m].items() if g[0] == "here" for n in [(new.find(m, x) or (0, 0, 0))[2]]}
    parts = {id(c) for m in new.names for x, g in new.names[m].items() if g[0] == "here" and isinstance(g[2], ast.ClassDef) and id(g[2]) in kept
             for b in g[2].bases if isinstance(b, ast.Name) for c in [(new.find(m, b.id) or (0, 0, 0))[2]]}
    extra = [f"{m}.{x}" for m in new.names for x, g in new.names[m].items() if g[0] == "here" and isinstance(g[2], DEFS) and id(g[2]) not in kept | parts]
    if extra:
        differ.append(f"functions or classes added: {extra}")
    future = [m for m in old.names if ("annotations" in old.names[m]) != ("annotations" in new.names.get(m, {}))]
    if future:
        differ.append(f"`from __future__ import annotations` differs in {future}")

    files = lambda r: {str(f.relative_to(r)): f for f in r.rglob("*") if f.is_file() and f.suffix != ".py"}
    fa, fb = files(A), files(B)
    data = [f for f in fa if f not in fb or fa[f].read_bytes() != fb[f].read_bytes()]

    show = lambda title, L: print(f"{title}: {len(L)}" + "".join(f"\n    {x}" for x in L))
    print(f"original {A}: {len(old.names)} modules; new {B}: {len(new.names)} modules")
    print(f"identical functions, methods and classes: {same}")
    show("deliberate splits, identical once the parts are put back", split)
    show("tables put together from parts", merged)
    show("NOT identical", differ)
    show("notes", notes)
    show("module-level statements lost", [text[s] for s in lost])
    show("module-level statements added", [text[s] for s in added])
    show("other files lost or changed", data)
    show("other files added", sorted(set(fb) - set(fa)))
    bad = differ or notes or lost or added or data
    print("RESULT:", "NOT the same" if bad else "same program")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
