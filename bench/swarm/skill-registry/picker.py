"""Which skill does a request ask for? A small open sentence encoder (all-MiniLM-L6-v2, 90 MB, on the robot, no network) compares the
request with every card. `words` is the plain baseline: shared words, weighted by how rare they are.

Rule: go down the ranking while a card scores at least FLOOR and is within MARGIN of the best one; skip cards this body cannot use."""
import json
import math
import os
import re
from collections import Counter
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
MODEL = Path(os.environ.get("MINILM", Path.home() / "minilm/x/onnx"))
BODY = dict(robot="g1", tool="none", wire="29 joint targets at 50 Hz, running gains", think="reflex")
RULE = json.loads((HERE / "rule.json").read_text()) if (HERE / "rule.json").exists() else {"meaning": [0.3, 0.1], "words": [0.1, 0.1]}


def misfit(card, body=BODY):
    """Why this body cannot use the card's skill, or an empty string."""
    return ", ".join(f"needs {k} {v!r}" for k, v in card["needs"].items() if body[k] != v)


class Meaning:
    def __init__(self, cards):
        import onnxruntime as ort
        from tokenizers import Tokenizer
        self.tok = Tokenizer.from_file(str(MODEL / "tokenizer.json"))
        self.tok.enable_truncation(256); self.tok.enable_padding()
        o = ort.SessionOptions(); o.intra_op_num_threads = 1; o.log_severity_level = 3
        self.net = ort.InferenceSession(str(MODEL / "model.onnx"), o, providers=["CPUExecutionProvider"])
        self.names, self.cards = list(cards), self.embed([c["says"] for c in cards.values()])

    def embed(self, texts):
        e = self.tok.encode_batch(texts)
        ids, mask = np.array([x.ids for x in e]), np.array([x.attention_mask for x in e])
        h = self.net.run(None, {"input_ids": ids, "attention_mask": mask, "token_type_ids": 0 * ids})[0]
        v = (h * mask[..., None]).sum(1) / mask.sum(1, keepdims=True)
        return v / np.linalg.norm(v, axis=1, keepdims=True)

    def rank(self, text):
        s = self.cards @ self.embed([text])[0]
        return [(self.names[i], round(float(s[i]), 3)) for i in np.argsort(-s)]


class Words:
    def __init__(self, cards):
        cut = lambda t: set(re.findall(r"[a-z]+", t.lower()))
        self.cut, self.docs = cut, {n: cut(c["says"]) for n, c in cards.items()}
        df = Counter(w for d in self.docs.values() for w in d)
        self.idf = {w: math.log(len(cards) / n) for w, n in df.items()}

    def rank(self, text):
        q = self.cut(text)
        total = sum(self.idf.get(w, 3.0) for w in q) or 1
        s = {n: round(sum(self.idf[w] for w in d & q) / total, 3) for n, d in self.docs.items()}
        return sorted(s.items(), key=lambda x: -x[1])


def shortlist(ranking, cards, rule):
    """Usable skills in the order to try them, and why the better ones were passed over."""
    floor, margin = rule
    near = [(n, s) for n, s in ranking if s >= floor and s >= ranking[0][1] - margin]
    return [n for n, _ in near if not misfit(cards[n])], {n: misfit(cards[n]) for n, _ in near if misfit(cards[n])}


def cards():
    return json.loads((HERE / "registry/index.json").read_text())


def judge(ranker, rows, index, rule):
    """Share right: the first skill to install is the right one, or nothing is installed when nothing fits."""
    first = [(shortlist(ranker.rank(r["text"]), index, rule)[0] or ["none"])[0] for r in rows]
    return first


def main():
    rows, index = json.loads((HERE / "requests.json").read_text()), cards()
    import sys
    if sys.argv[1] == "tune":
        dev, rule = [r for r in rows if r["split"] == "dev"], {}
        for name, R in (("meaning", Meaning), ("words", Words)):
            k, best = R(index), None
            for floor in np.arange(0, .7, .02):
                for margin in (0, .02, .04, .06, .08, .1, .15, .2):
                    n = sum(a == r["right"] for a, r in zip(judge(k, dev, index, (floor, margin)), dev))
                    if best is None or n > best[0]:
                        best = n, round(float(floor), 2), margin
            rule[name] = best[1:]
            print(name, f"{best[0]} of {len(dev)} dev requests, floor {best[1]}, margin {best[2]}")
        (HERE / "rule.json").write_text(json.dumps(rule) + "\n")
    else:
        split, out = sys.argv[1], {}
        part = [r for r in rows if r["split"] == split]
        for name, R in (("meaning", Meaning), ("words", Words)):
            got = judge(R(index), part, index, RULE[name])
            out[name] = [dict(r, picked=g, ok=g == r["right"]) for r, g in zip(part, got)]
            print(name, sum(x["ok"] for x in out[name]), "of", len(part))
            kinds = dict.fromkeys((r["right"], r["kind"]) for r in part)
            for k in kinds:
                x = [r for r in out[name] if (r["right"], r["kind"]) == k]
                print("   ", *k, sum(r["ok"] for r in x), "of", len(x), "| wrong:", [(r["text"], r["picked"]) for r in x if not r["ok"]])
        (HERE / f"results/picks-{split}.json").write_text(json.dumps(out, indent=0) + "\n")


if __name__ == "__main__":
    main()
