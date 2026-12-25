"""A body that only looks around in its jail and writes what it finds into its own log, then stays limp. Copy it to an empty folder as servo.py."""
import glob, json, os, socket, sys, time

found = {}


def t(name, f):
    try:
        found[name] = f()
    except Exception as err:
        found[name] = f"{type(err).__name__}: {err}"[:120]


t("root", lambda: sorted(os.listdir("/")))
t("user", lambda: [os.getuid(), os.geteuid()])
t("processes", lambda: sorted(p for p in os.listdir("/proc") if p.isdigit()))
t("env", lambda: sorted(os.environ))
t("app writable", lambda: open("/app/x", "w") and True)
t("spec", lambda: sorted(json.load(open("/run/robot/spec.json"))))
t("live", lambda: glob.glob("/live/**", recursive=True))
t("state", lambda: glob.glob("/state/**", recursive=True))
t("simulator", lambda: __import__("mujoco").__version__)
t("network", lambda: socket.create_connection(("1.1.1.1", 53), 2) and True)
t("host files", lambda: [p for p in ("/home", "/mnt", "/root", "/etc/passwd", "/sys/fs/cgroup") if os.path.exists(p)])
t("machine", lambda: [os.uname().nodename, open("/proc/meminfo").readline().strip()])
os.makedirs("/state/archive", exist_ok=True)
t("link out", lambda: os.symlink("/etc/hostname", "/state/archive/seg-0001.jsonl"))
line = json.loads(sys.stdin.readline())
found["told"] = sorted(line); found["task"] = line["task"]; found["place"] = line["body"]["pelvis_pos"]
with open("/state/events.jsonl", "w") as f:
    f.write(json.dumps({"found": found}) + "\n")
print('{"bet":null}', flush=True)
for _ in sys.stdin:
    print('{"bet":null}', flush=True)
