"""Materialise all possible constrained next decisions for the browser.

The Python harness and its Sentry benchmark call Qwen at each branch. The
web harness executes the same agent policies with a table of raw logits for
a finite input language. No prompt or model call is sent by the visitor.
"""

import json
import math
from argparse import ArgumentParser
from itertools import combinations
from pathlib import Path

from .model import MODEL, REVISION, Matcher
from .program import FESTIVAL, WISHES, cases, catalogue


def buckets():
    seen = set()
    for _, _, _, films in cases():
        for size in range(2, len(films) + 1):
            for part in combinations(films, size):
                codes = tuple(f.code for f in part)
                if codes in seen:
                    continue
                seen.add(codes)
                yield part


def digest(festival):
    rec = json.loads(festival.read_text(encoding="utf8"))
    if (
        rec.get("catalogue") != catalogue()
        or rec.get("revision") != REVISION
        or rec.get("model") != MODEL
    ):
        raise ValueError("Use the same model and the main six wishes")
    if {(r["case"], r["policy"]) for r in rec["rows"]} != {
        (k, p) for k, *_ in cases() for p in ("propose", "filter")
    }:
        raise ValueError("Run the complete slate first")
    return rec


def main():
    ap = ArgumentParser()
    ap.add_argument("weights", type=Path)
    ap.add_argument("festival", type=Path)
    ap.add_argument("--output", type=Path, default=Path("docs/data/festival.json"))
    args = ap.parse_args()
    rec = digest(args.festival)
    matcher = Matcher(args.weights)
    order = [f.code for f in FESTIVAL]

    def key(codes):
        return "".join(str(order.index(c)) for c in codes)

    scores = {w: {} for w, _ in WISHES}
    for i, films in enumerate(buckets()):
        for name, wish in WISHES:
            logits, n = matcher.pick(wish, films, include_scores=True)
            if (not all(map(math.isfinite, logits))) or len(logits) != len(films):
                raise ValueError("Bad score")
            scores[name][key(f.code for f in films)] = [n, *logits]
        if i % 20 == 0:
            print("Scored", i + 1, "lists", flush=True)
    verified = 0
    for row in rec["rows"]:
        name = row["case"].split("-")[1]
        row["trace"] = row["trace"][:12]
        for s in row["steps"]:
            if s["op"] != "chat":
                continue
            n, *vals = scores[name][key(s["options"])]
            if (
                s["input"] != n
                or s["output"] != 1
                or s["options"][vals.index(max(vals))] != s["code"]
            ):
                raise ValueError(
                    "Model decisions differ from benchmark, examine runtime precision"
                )
            verified += 1
    rec["logits"] = scores
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(rec, allow_nan=False, separators=(",", ":")) + "\n", encoding="utf8"
    )
    print(
        "Ordered menus",
        len(scores[name]),
        "model calls checked",
        verified,
        "raw tables",
        sum(map(len, scores.values())),
    )


if __name__ == "__main__":
    main()
