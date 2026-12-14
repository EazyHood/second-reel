"""Fast checks that need neither weights nor an account."""

import unittest
from dataclasses import replace
from types import SimpleNamespace

from projector.agent import run_case
from projector.program import FESTIVAL, LOOKUP, ROUTES, cases, check
from projector.telemetry import ATTRIBUTES, NAMES, clean, flush, setup


class Doors(unittest.TestCase):
    def test_slates(self):
        expect = dict(
            late="signal",
            early="tide soup blue signal orbit birds",
            quiet="soup signal orbit birds",
            lift="blue signal orbit birds",
            bus="soup",
            empty="",
            edge="signal",
            extra="signal orbit birds",
        )
        for r in ROUTES:
            kept = [f.code for f in FESTIVAL if check(r, f)["ok"]]
            self.assertEqual(kept, expect[r.code].split())

    def test_midnight(self):
        # 23:42 to 00:09 is 27 minutes. A 12-minute route plus a 3-minute
        # doors margin leaves 12. Final exit 01:26 plus 5 to the bus is 01:31.
        d = check(ROUTES[0], LOOKUP["signal"])
        self.assertTrue(d["ok"])
        self.assertEqual((d["door_slack"], d["bus_slack"]), (12, 3))

    def test_exact_deadline(self):
        d = ROUTES[6]
        self.assertTrue(check(d, LOOKUP["signal"])["ok"])
        self.assertEqual(check(d, LOOKUP["signal"])["bus_slack"], 0)
        self.assertEqual(
            check(replace(d, deadline="2026-12-20T01:30"), LOOKUP["signal"])["reasons"], ["bus"]
        )

    def test_exact_door(self):
        d = ROUTES[3]
        self.assertEqual(check(d, LOOKUP["blue"])["door_slack"], 0)
        self.assertTrue(check(d, LOOKUP["blue"])["ok"])
        self.assertEqual(check(replace(d, margin=4), LOOKUP["blue"])["reasons"], ["doors"])

    def test_access(self):
        d = ROUTES[0]
        self.assertEqual(check(d, LOOKUP["soup"])["reasons"], ["stairs"])
        self.assertEqual(check(d, LOOKUP["blue"])["reasons"], ["captions", "bus"])
        self.assertEqual(check(d, LOOKUP["tide"])["door_slack"], -8)
        self.assertEqual(check(d, LOOKUP["orbit"])["bus_slack"], -1)


class Calls(unittest.TestCase):
    def setUp(self):
        self.rec = setup()
        self.mock = SimpleNamespace(pick=lambda w, f: (f[0], 11, 1))

    def test_zero_or_one_skips_chat(self):
        for case in cases():
            if case[1].code in {"empty", "late", "bus", "edge"}:
                r = run_case(case, "filter", None, "test")
                self.assertEqual(r["stop"], "empty" if case[1].code == "empty" else "ticket")
                self.assertFalse(any(s["op"] == "chat" for s in r["steps"]))

    def test_two_try_limit(self):
        r = run_case(next(cases()), "propose", self.mock, "test")
        self.assertIsNone(r["film"])
        self.assertEqual(r["stop"], "budget")
        self.assertEqual([s["code"] for s in r["steps"] if s["op"] == "chat"], ["tide", "soup"])

    def test_no_guess_outside_pool(self):
        case = next(c for c in cases() if c[1].code == "quiet")
        mock = SimpleNamespace(pick=lambda w, f: (LOOKUP["blue"], 11, 1))
        with self.assertRaises(ValueError):
            run_case(case, "filter", mock, "test")

    def test_both_modes_all_routes(self):
        for case in cases():
            for policy in ("filter", "propose"):
                r = run_case(case, policy, self.mock, "test")
                self.assertLessEqual(sum(s["op"] == "chat" for s in r["steps"]), 2)
                if policy == "filter":
                    self.assertEqual(r["film"] is None, case[1].code == "empty")
                if r["film"]:
                    self.assertTrue(check(case[1], LOOKUP[r["film"]])["ok"])

    def test_batch_propagation(self):
        jobs = [run_case(c, "propose", self.mock, "test") for c in list(cases())[:6]]
        flush()
        self.assertEqual(len({r["trace"] for r in jobs}), 6)
        for job in jobs:
            seq = [s for s in self.rec.spans if s["trace_id"] == job["trace"]]
            self.assertEqual(len(seq), 6)
            (root,) = [s for s in seq if s["is_segment"]]
            for s in seq:
                self.assertTrue(set(s["attributes"]) <= ATTRIBUTES)
                self.assertTrue(s["name"] in NAMES)
                self.assertFalse(
                    {
                        "process.command_args",
                        "thread.name",
                        "server.address",
                        "gen_ai.input.messages",
                    }
                    & set(s["attributes"])
                )
                if s is not root:
                    self.assertEqual(s["parent_span_id"], root["span_id"])

    def test_allowlist(self):
        test = {
            "name": "invoke_agent Second Reel",
            "attributes": {
                "unknown": "example",
                "gen_ai.input.messages": "NO",
                "reel.policy": "filter",
            },
        }
        self.assertEqual(clean(test, None)["attributes"], {"reel.policy": "filter"})
        self.assertIsNone(clean({"name": "unrelated"}, None))

    def tearDown(self):
        flush()


if __name__ == "__main__":
    unittest.main()
