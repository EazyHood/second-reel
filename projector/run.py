"""Benchmark or replay a single visitor on the pinned local model."""

import json
import math
import os
import statistics
from argparse import ArgumentParser
from pathlib import Path

from .agent import run_case
from .model import MODEL, REVISION, Matcher
from .program import FESTIVAL, PARAPHRASES, WISHES, cases, catalogue, check
from .telemetry import flush, setup


def summary(rows):
    calls = [s for r in rows for s in r["steps"] if s["op"] == "chat"]
    times = sorted(r["ms"] for r in rows)
    oracle = {k: {f.code for f in fs if check(route, f)["ok"]} for k, route, _, fs in cases()}
    desired = dict(zip(dict(WISHES), [f.code for f in FESTIVAL], strict=True))
    hits = reachable = misses = 0
    for r in rows:
        valid = oracle[r["case"]]
        film = r["film"]
        ideal = desired[r["case"].split("-")[1]]
        if film is not None and film not in valid:
            raise ValueError("Unreachable suggestion")
        if film is None and valid:
            misses += 1
        if ideal in valid:
            reachable += 1
            hits += int(film == ideal)
    return dict(
        visitors=len(rows),
        chats=len(calls),
        input=sum(s["input"] for s in calls),
        output=sum(s["output"] for s in calls),
        checks=sum(s["op"] == "check_connection" for r in rows for s in r["steps"]),
        denied=sum(
            s["op"] == "check_connection" and not s["ok"] for r in rows for s in r["steps"]
        ),
        issued=sum(r["film"] is not None for r in rows),
        missed=misses,
        impossible=sum(not oracle[r["case"]] for r in rows),
        first_choice_available=reachable,
        first_choice_picked=hits,
        p50_ms=round(statistics.median(times), 3),
        p95_ms=round(times[math.ceil(0.95 * len(times)) - 1], 3),
        api_charge_usd=0,
    )


def trial(weights, run, keys=None, policy=None, dsn=None, quiet=False, alternate=False):
    assert run in (
        "local",
        "pilot",
        "doors",
        "doors2",
        "double",
        "show",
        "test",
        "matinee",
        "festival",
        "live",
    )
    prompts = PARAPHRASES if alternate else WISHES
    sequence = [c for c in cases(prompts) if not keys or c[0] in keys]
    if not sequence or keys and len(sequence) != len(set(keys)):
        raise ValueError("Unknown programme")
    matcher = Matcher(weights)
    # Warm-up takes place before monitoring. It affects neither side.
    for _ in range(3):
        matcher.pick(sequence[0][2], sequence[0][3])
    recorder = setup(dsn)
    rows = []
    print("Ready", MODEL, matcher.device, len(sequence), "fixture requests", flush=True)
    for n, case in enumerate(sequence):
        order = ["propose", "filter"] if n % 2 == 0 else ["filter", "propose"]
        if policy:
            order = [policy]
        for mode in order:
            r = run_case(case, mode, matcher, run)
            if not quiet:
                print(
                    r["case"],
                    mode,
                    r["stop"],
                    r["film"] or "-",
                    round(r["ms"], 1),
                    "ms",
                    flush=True,
                )
                for s in r["steps"]:
                    if s["op"] == "chat":
                        print("  model", s["code"], s["input"], "in", s["output"], "out")
                    if s["op"] == "check_connection":
                        print("  gate", ", ".join(s["reasons"]) or "open")
            rows.append(r)
    flush()
    if recorder is not None:
        assert len(recorder.spans) == sum(1 + len(r["steps"]) for r in rows)
        for r in rows:
            group = [s for s in recorder.spans if s["trace_id"] == r["trace"]]
            (root,) = [s for s in group if s["is_segment"]]
            assert all(
                s.get("parent_span_id") == root["span_id"] for s in group if s is not root
            )
        print("Offline trace check", len(recorder.spans), "spans", flush=True)
    stats = {
        m: summary([r for r in rows if r["policy"] == m])
        for m in sorted(set(r["policy"] for r in rows))
    }
    print(json.dumps(stats, indent=1), flush=True)
    return {
        "run": run,
        "model": MODEL,
        "revision": REVISION,
        "device": matcher.device,
        "catalogue": dict(catalogue(), wishes=dict(prompts)),
        "metrics": stats,
        "rows": rows,
    }


def main():
    p = ArgumentParser()
    p.add_argument("weights", type=Path)
    p.add_argument("--case", dest="keys", action="append", choices=[c[0] for c in cases()])
    p.add_argument("--policy", choices=["propose", "filter"])
    p.add_argument("--output", type=Path)
    p.add_argument("--send", action="store_true", help="Send spans to your own Sentry project")
    p.add_argument("--quiet", action="store_true")
    p.add_argument("--alternate", action="store_true")
    a = p.parse_args()
    dsn = os.environ["SENTRY_DSN"] if a.send else None
    if a.output and a.output.exists():
        p.error("Use a new path")
    data = trial(a.weights, "local", a.keys, a.policy, dsn, a.quiet, a.alternate)
    if a.output:
        a.output.write_text(json.dumps(data, indent=1) + "\n", encoding="utf8")


if __name__ == "__main__":
    main()
