"""The two harnesses share the model, catalogue, connection test and tie handling."""

from time import perf_counter_ns

from .program import check
from .telemetry import Trace


def elapsed(t):
    return round((perf_counter_ns() - t) / 1e6, 4)


def run_case(case, policy, matcher, run="local"):
    key, route, wish, films = case
    if policy not in ("propose", "filter"):
        raise ValueError("Unknown policy")
    trace = Trace(key, policy, run)
    steps = []
    t0 = perf_counter_ns()
    result = None
    calls = 0
    with trace.root() as root:
        start = perf_counter_ns()
        with trace.tool("read_programme") as s:
            remaining = list(films)
            s.set_attribute("reel.candidates", len(remaining))
        steps.append(
            dict(op="read_programme", ms=elapsed(start), options=[f.code for f in remaining])
        )
        if policy == "filter":
            start = perf_counter_ns()
            with trace.tool("find_connections") as s:
                decisions = [check(route, f) for f in remaining]
                remaining = [f for f, d in zip(remaining, decisions) if d["ok"]]
                s.set_attribute("reel.candidates", len(remaining))
            steps.append(
                dict(
                    op="find_connections",
                    ms=elapsed(start),
                    options=[f.code for f in remaining],
                    examined=decisions,
                )
            )
        # The original search has a two-proposal latency budget. Returning no
        # option after exhausting this budget can miss a valid screening.
        while remaining and calls < 2:
            if len(remaining) == 1:
                selection = remaining[0]
            else:
                calls += 1
                start = perf_counter_ns()
                with trace.chat() as s:
                    selection, n_in, n_out = matcher.pick(wish, remaining)
                    if selection not in remaining:
                        raise ValueError("Invalid selection")
                    trace.tokens(s, n_in, n_out)
                    s.set_attributes(
                        {
                            "reel.candidates": len(remaining),
                            "reel.film": selection.code,
                            "reel.pass": calls,
                        }
                    )
                steps.append(
                    dict(
                        op="chat",
                        ms=elapsed(start),
                        options=[f.code for f in remaining],
                        code=selection.code,
                        input=n_in,
                        output=n_out,
                    )
                )
            start = perf_counter_ns()
            with trace.tool("check_connection") as s:
                verdict = check(route, selection)
                s.set_attributes(
                    {
                        "reel.film": selection.code,
                        "reel.valid": verdict["ok"],
                        "reel.reason": ",".join(verdict["reasons"]) or "ok",
                        "reel.bus_slack_min": verdict["bus_slack"],
                    }
                )
                if verdict["door_slack"] is not None:
                    s.set_attribute("reel.door_slack_min", verdict["door_slack"])
            steps.append(dict(op="check_connection", ms=elapsed(start), **verdict))
            if verdict["ok"]:
                result = selection.code
                break
            remaining.remove(selection)
        stop = "ticket" if result else ("budget" if remaining else "empty")
        root.set_attributes({"reel.stop": stop, "reel.call_count": calls})
        trace_id = root.trace_id
    return dict(
        case=key,
        policy=policy,
        trace=trace_id,
        stop=stop,
        film=result,
        steps=steps,
        ms=elapsed(t0),
    )
