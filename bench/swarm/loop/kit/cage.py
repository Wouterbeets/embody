"""Run a body in its own process that gets the state it is handed, and nothing else.

    with Body(body_dir, spec) as body:      # Controller(spec) is built on the other side
        command = body.act(state)           # one JSON line each way; body.note is the body's own remark

Inside, the body is an unprivileged user in an empty file system: the system's libraries and compiler, this Python without
the simulator, a private /tmp, and a fresh copy of its folder at /body. It can't see other processes, the network, the
world, the trial's name, or anything an earlier trial left behind. All of it disappears with the trial.

Whatever a body does wrong ends as its own BodyError: it may keep the world waiting for PATIENCE seconds in all, and it is
the first to go when the machine runs out of memory. A champion that could break the world instead could never be judged.

This needs root on Linux. Without that the body still gets its own process, but `body.cage` says "process" instead of
"full", and `loop.py judge` won't accept such a trial.
"""
import ctypes
import errno
import importlib.util
import json
import os
import platform
import resource
import secrets
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

HIDDEN = ("mujoco", "mujoco_menagerie")         # the worlds' simulator is not a body's to use
LINE = 1 << 20                                  # a reply longer than this is a broken body
NOTE = 2000                                     # characters of a remark that reach the log
PATIENCE = 120                                  # seconds a body may think in one trial; every track's timeout must be longer
SLOW = "too slow"                               # how the error of a body that used them up begins
LIMITS = {resource.RLIMIT_AS: 1 << 32, resource.RLIMIT_FSIZE: 1 << 26, resource.RLIMIT_NPROC: 256, resource.RLIMIT_CORE: 0}    # FSIZE also bounds stderr
KEYCTL = {"x86_64": 250, "aarch64": 219}        # system call numbers
RDONLY, NOSUID, REMOUNT, BIND, REC, PRIVATE = 1, 2, 32, 4096, 16384, 1 << 18


class BodyError(Exception):
    """The body crashed, or broke the protocol. The world is fine: the trial counts, as a zero."""


class Body:
    def __init__(self, folder, *args):
        down, self._up = os.pipe()
        self._down, up = os.pipe()
        self._err = tempfile.TemporaryFile()
        env = {"PATH": "/usr/local/bin:/usr/bin:/bin", "HOME": "/tmp", "LANG": "C.UTF-8", "PYTHONDONTWRITEBYTECODE": "1",
               "OMP_NUM_THREADS": "1", "OPENBLAS_NUM_THREADS": "1"}
        self._proc = subprocess.Popen([sys.executable, __file__, str(Path(folder).resolve()), str(down), str(up)], env=env,
                                      stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=self._err, pass_fds=(down, up))
        os.close(down)
        os.close(up)
        self._out, self._in = os.fdopen(self._up, "wb"), os.fdopen(self._down, "rb")
        self.note = None
        self._waited, self._since, self._slow, self._closed = 0., None, False, threading.Event()
        threading.Thread(target=self._watch, daemon=True).start()
        try:
            self.cage = self._ask(None)["cage"]     # said by the cage before any of the body's code runs
            self._ask(args)
        except BaseException:
            self.close()
            raise

    def _watch(self):
        while not self._closed.wait(.5):
            since = self._since
            if since is not None and self._waited + time.monotonic() - since > PATIENCE:
                self._slow = True
                self._proc.kill()               # ends the read or write that is waiting for it
                return

    def _ask(self, message):
        self._since = time.monotonic()
        try:
            return self._answer(message)
        except BodyError:
            if self._slow:
                raise BodyError(f"{SLOW}: over {PATIENCE} s in one trial") from None
            raise
        finally:
            self._waited, self._since = self._waited + time.monotonic() - self._since, None

    def _answer(self, message):
        try:
            if message is not None:
                self._out.write(json.dumps(message).encode() + b"\n")
                self._out.flush()
            line = self._in.readline(LINE)
            got = json.loads(line) if line.endswith(b"\n") else None
        except (OSError, ValueError, RecursionError) as err:
            raise BodyError(f"broken reply: {err}") from None
        if not isinstance(got, dict):
            self._proc.kill()
            self._proc.wait()
            self._err.seek(0, 2)
            self._err.seek(max(0, self._err.tell() - 600))
            raise BodyError("the body died: " + self._err.read().decode(errors="replace").strip())
        return got

    def act(self, state):
        got = self._ask(state)
        note = got.get("note")
        if len(note if isinstance(note, str) else json.dumps(note)) > NOTE:
            note = str(note)[:NOTE]
        self.note = note
        return got.get("u")

    def close(self):
        self._closed.set()
        self._proc.kill()           # takes everything the body started with it
        self._proc.wait()
        for f in (self._out, self._in, self._err):
            try:
                f.close()
            except OSError:
                pass

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()


# ------------------------------------------------------------- the other side ---

LIBC = ctypes.CDLL(None, use_errno=True)


def check(result):
    if result:
        err = ctypes.get_errno()
        raise OSError(err, os.strerror(err))


def mount(what, where, kind=None, flags=0, data=None):
    enc = lambda x: None if x is None else os.fsencode(str(x))
    check(LIBC.mount(enc(what), enc(where), enc(kind), ctypes.c_ulong(flags), enc(data)))


def die_with_parent():
    check(LIBC.prctl(1, signal.SIGKILL, 0, 0, 0))


def show(path, root):
    """Make one real path visible, read-only, at the same place under root."""
    path, there = Path(path), root / str(path).lstrip("/")
    if path.is_symlink():
        there.parent.mkdir(parents=True, exist_ok=True)
        there.symlink_to(os.readlink(path))
    elif path.exists() and not there.exists():
        if path.is_dir():
            there.mkdir(parents=True)
        else:
            there.parent.mkdir(parents=True, exist_ok=True)
            there.touch()
        mount(path, there, flags=BIND)
        if path.parts[1] != "dev":
            mount(None, there, flags=BIND | REMOUNT | RDONLY | NOSUID)


def build(folder, user):
    """An empty file system with a body in it. Runs in private namespaces, so the machine never sees these mounts."""
    mount(None, "/", flags=REC | PRIVATE)
    hide = [p for name in HIDDEN if (s := importlib.util.find_spec(name)) for p in s.submodule_search_locations or ()]
    root = Path("/sys")                         # only a place to mount on: always there, and nothing below needs it
    mount("cage", root, "tmpfs", NOSUID, "mode=755,size=1g")
    for p in ("/usr", "/bin", "/sbin", "/lib", "/lib32", "/lib64", "/etc/alternatives", "/etc/ld.so.cache", sys.base_prefix, sys.prefix,
              "/dev/null", "/dev/zero", "/dev/full", "/dev/random", "/dev/urandom"):
        show(p, root)
    for p in hide:
        mount("hidden", root / p.lstrip("/"), "tmpfs", RDONLY, "size=4k")
    (root / "tmp").mkdir(exist_ok=True)      # there already when this Python lives under /tmp
    (root / "tmp").chmod(0o1777)
    (root / "proc").mkdir()
    shutil.copytree(folder, root / "body", ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "*.so", ".git"))
    for p in (root / "body", *(root / "body").rglob("*")):
        os.chown(p, user, user, follow_symlinks=False)
    os.chroot(root)
    os.chdir("/body")


def enclose(folder):
    """Move into the cage. Returns "full", or "process" where the machine doesn't allow one."""
    try:
        if os.geteuid():
            raise PermissionError("not root")
        if platform.machine() not in KEYCTL:
            raise OSError("unknown kind of machine")
        os.unshare(os.CLONE_NEWNS | os.CLONE_NEWPID | os.CLONE_NEWNET | os.CLONE_NEWIPC | os.CLONE_NEWUTS)
    except (AttributeError, OSError) as err:
        print(f"cage: no full cage here ({err})", file=sys.stderr)
        copy = Path(tempfile.mkdtemp(prefix="cage-")) / "body"
        shutil.copytree(folder, copy, ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "*.so", ".git"))
        os.chdir(copy)
        return "process"
    # A user of its own for every trial: the kernel keeps keys and counts per user, and they would outlive the cage.
    user = 1 << 20 | secrets.randbits(30)
    build(folder, user)
    pid = os.fork()                             # the first child is process 1 of its own world
    if pid:
        os.waitpid(pid, 0)
        os._exit(0)
    mount("proc", "/proc", "proc", NOSUID)
    Path("/proc/self/oom_score_adj").write_text("1000")
    for what, most in LIMITS.items():
        resource.setrlimit(what, (most, most))
    os.setgroups([])
    os.setgid(user)
    os.setuid(user)
    if LIBC.syscall(KEYCTL[platform.machine()], 1, None) < 0 and ctypes.get_errno() != errno.ENOSYS:     # a new session key ring
        raise OSError(ctypes.get_errno(), "no key ring of its own")
    check(LIBC.prctl(38, 1, 0, 0, 0))           # no new privileges, ever
    return "full"


def plain(x):
    return x.tolist() if hasattr(x, "tolist") else str(x)


def serve(folder, down, up):
    if sys.platform == "linux":
        die_with_parent()
    cage = enclose(folder)
    if sys.platform == "linux":
        die_with_parent()                       # again: a fork and a change of user both clear it
    here = os.getcwd()
    sys.argv, sys.path[0] = ["body"], here
    get, put = os.fdopen(down, "rb"), os.fdopen(up, "wb")

    def say(x):
        put.write(json.dumps(x, default=plain).encode() + b"\n")
        put.flush()

    say({"cage": cage})
    args = json.loads(get.readline())
    spec = importlib.util.spec_from_file_location("controller", os.path.join(here, "controller.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    c = mod.Controller(*args)
    say({})
    for line in get:
        u = c.act(json.loads(line))
        say({"u": u, "note": getattr(c, "note", None)})


if __name__ == "__main__":
    serve(sys.argv[1], int(sys.argv[2]), int(sys.argv[3]))
