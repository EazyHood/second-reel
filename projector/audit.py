"""Replay the 96 benchmark rows locally with the exact stored model scores.

Regenerates SDK envelopes in RAM. Verifies policy decisions, token totals and
span parentage. Timings and trace IDs belong to their original executions.
"""

import json
from collections import Counter, defaultdict
from pathlib import Path

from .agent import run_case
from .model import MODEL, REVISION
from .program import FESTIVAL, cases, catalogue, check
from .run import summary
from .telemetry import flush, setup

FILE = Path(__file__).resolve().parents[1] / "docs" / "data" / "festival.json"


class Archive:
    def __init__(self, record):
        self.wishes = {v: k for k, v in record["catalogue"]["wishes"].items()}
        self.table = record["logits"]

    def pick(self, wish, films):
        menu = "".join(str(FESTIVAL.index(f)) for f in films)
        n, *values = self.table[self.wishes[wish]][menu]
        assert len(values) == len(films)
        return films[values.index(max(values))], n, 1


def replay(data):
    if not __debug__:
        raise RuntimeError("Assertions must be enabled.")
    assert (data["model"], data["revision"]) == (MODEL, REVISION)
    assert data["catalogue"] == catalogue()
    assert len(data["rows"]) == 96 and len({r["trace"] for r in data["rows"]}) == 96
    index = {(row["case"], row["policy"]): row for row in data["rows"]}
    assert len(index) == 96
    cache = Archive(data)
    recorder = setup()
    live = []
    partitions = defaultdict(Counter)
    for case in cases():
        key, route, _, films = case
        pool = sum(check(route, f)["ok"] for f in films)
        for policy in ("propose", "filter"):
            run = run_case(case, policy, cache, "test")
            old = index[key, policy]
            assert old["stop"] == run["stop"] and old["film"] == run["film"]
            stats = partitions[min(pool, 2), policy]
            stats.update(visits=1, issued=int(run["film"] is not None))
            for a, b in zip(old["steps"], run["steps"], strict=True):
                assert {k: v for k, v in a.items() if k != "ms"} == {
                    k: v for k, v in b.items() if k != "ms"
                }
                if b["op"] == "chat":
                    stats.update(calls=1, tokens=b["input"] + b["output"])
            live.append(run)
    flush()
    for policy in ("propose", "filter"):
        assert (
            summary([r for r in data["rows"] if r["policy"] == policy])
            == data["metrics"][policy]
        )
    assert len({r["trace"] for r in live}) == 96
    assert len(recorder.spans) == sum(1 + len(r["steps"]) for r in live) == 460
    for row in live:
        spans = [s for s in recorder.spans if s["trace_id"] == row["trace"]]
        (root,) = [s for s in spans if s["is_segment"]]
        assert len(spans) == len(row["steps"]) + 1
        assert all(
            s["attributes"]["reel.case"]["value"] == row["case"]
            and s["attributes"]["reel.policy"]["value"] == row["policy"]
            for s in spans
        )
        assert all(s.get("parent_span_id") == root["span_id"] for s in spans if s is not root)
        for direction in ["input", "output"]:
            attr = "gen_ai.usage." + direction + "_tokens"
            assert sum(s["attributes"].get(attr, {}).get("value", 0) for s in spans) == sum(
                s.get(direction, 0) for s in row["steps"]
            )
    return partitions


if __name__ == "__main__":
    groups = replay(json.loads(FILE.read_bytes()))
    print("Replayed 96 runs, verified 460 local spans. No requests to Sentry.")
    print("options   policy     visits   calls   tokens  issued")
    for (count, key), s in sorted(groups.items()):
        print(
            f"{['none', 'one', 'many'][count]:<10}{key:<11}{s['visits']:>5}{s['calls']:>8}{s['tokens']:>9}{s['issued']:>8}"
        )
