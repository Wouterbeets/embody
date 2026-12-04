import json, sys
from pathlib import Path

base = Path(__file__).resolve().parents[3] / "init.jsonl"
lines = [json.loads(l) for l in base.read_text().splitlines() if l.strip()]

for md in sys.argv[1:]:
    md = Path(md)
    text = md.read_text().rstrip("\n")
    out = []
    for e in lines:
        e = json.loads(json.dumps(e))
        if e["name"] == "script.authored" and e["payload"]["name"] == "embody":
            e["payload"]["script"] = "#!/bin/sh\ncat <<'EOF'\n" + text + "\nEOF\n"
        out.append(e)
    md.with_suffix(".jsonl").write_text("".join(json.dumps(e, ensure_ascii=False) + "\n" for e in out))
    print(md.with_suffix(".jsonl"))
