import unittest

from experiments.routes import compare


def trials(n=100):
    for case in range(n):
        for route, delay in [("talker", 50), ("local", 20)]:
            yield dict(case=case, route=route, setup="mac1", evidence="fixture",
                       language="taglish", start="warm", load="busy", result="correct",
                       asr_ms=150, decision_ms=delay, reply_ms=case + delay + 200,
                       rss_mb=512)


class Routes(unittest.TestCase):
    def test_matched_percentiles_are_not_release_evidence(self):
        group, = compare(trials())
        self.assertEqual(group["routes"]["local"]["reply_ms"], {"p50": 269, "p95": 314})
        self.assertEqual(group["faster_candidates"], ["local"])
        self.assertEqual(group["evidence"], "fixture")

    def test_sample_floor_errors_and_dropped_trials(self):
        group, = compare(trials(99))
        self.assertIsNone(group["routes"]["local"]["reply_ms"]["p95"])
        self.assertFalse(group["faster_candidates"])
        rows = list(trials(101))
        for outcome in ("incorrect", "failed", "unsafe"):
            rows[-1]["result"] = outcome
            group, = compare(rows)
            self.assertFalse(group["faster_candidates"])
            self.assertEqual(group["routes"]["local"][outcome], 1)
        with self.assertRaises(ValueError):
            compare(rows[:-1])

    def test_no_duplicate_or_unmatched_load_or_raw_content(self):
        rows = list(trials(1))
        for change in ({"load": "idle"}, {"start": "cold"}, {"transcript": "private"},
                       {"asr_ms": -1}, {"reply_ms": float("nan")}, {"case": 2}):
            with self.assertRaises(ValueError):
                compare([rows[0], rows[1] | change])
        with self.assertRaises(ValueError):
            compare(rows + rows)
