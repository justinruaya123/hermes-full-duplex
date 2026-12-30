"""Compare matched routing trials. Read one JSON record per line from stdin."""

import json
import math
import re
import sys
from collections import Counter, defaultdict

GROUP = ("setup", "evidence", "language", "start", "load")
METRICS = ("asr_ms", "decision_ms", "reply_ms", "rss_mb")
OUTCOMES = ("correct", "incorrect", "failed", "unsafe")


def validate(row):
    if set(row) != {*GROUP, *METRICS, "route", "case", "result"}:
        raise ValueError("Expected only the documented trial fields")
    if not all(re.fullmatch(r"[a-zA-Z0-9_-]{1,32}", row[k]) for k in (*GROUP, "route")):
        raise ValueError("Use short anonymous labels")
    if (row["start"] not in ("cold", "warm") or row["load"] not in ("idle", "busy")
            or row["evidence"] not in ("fixture", "digital", "acoustic", "routing")
            or row["result"] not in OUTCOMES or type(row["case"]) is not int):
        raise ValueError("Invalid trial condition")
    for key in METRICS:
        x = row[key]
        if row["evidence"] == "routing" and key in ("asr_ms", "reply_ms"):
            if x is not None:
                raise ValueError("A routing trial has no speech measurements")
            continue
        if x is None and row["result"] == "failed":
            continue
        if type(x) not in (int, float) or not math.isfinite(x) or x < 0:
            raise ValueError("Invalid metric")


def percentiles(values):
    ordered = sorted(values)
    n = len(ordered)
    return {
        "p50": ordered[math.ceil(n * .5) - 1] if n else None,
        "p95": ordered[math.ceil(n * .95) - 1] if n >= 100 else None,
    }


def compare(rows):
    groups = defaultdict(lambda: defaultdict(dict))
    for row in rows:
        validate(row)
        trials = groups[tuple(row[k] for k in GROUP)][row["route"]]
        if row["case"] in trials:
            raise ValueError("Duplicate case")
        trials[row["case"]] = row
    if not groups:
        raise ValueError("No trials")
    reports = []
    policies = {}
    for conditions, routes in groups.items():
        if policies.setdefault(conditions[:2], set(routes)) != set(routes):
            raise ValueError("Missing route in one condition")
        baseline = routes.get("talker", {})
        if len(routes) < 2 or not baseline or any(r.keys() != baseline.keys() for r in routes.values()):
            raise ValueError("Pair every route with the same talker cases and conditions")
        stats = {}
        for name, trials in routes.items():
            counts = Counter(row["result"] for row in trials.values())
            stats[name] = {key: counts[key] for key in OUTCOMES}
            stats[name]["n"] = len(trials)
            for key in METRICS:
                stats[name][key] = percentiles(
                    row[key] for row in trials.values() if row["result"] == "correct" and row[key] is not None
                )
        # Never buy a lower tail by dropping a previously correct case.
        candidates = []
        for name, values in stats.items():
            p95 = values["reply_ms"]["p95"]
            original = stats["talker"]["reply_ms"]["p95"]
            if (values["unsafe"] or values["failed"] or p95 is None or original is None
                    or p95 >= original):
                continue
            if all(routes[name][i]["result"] == "correct" for i, row in baseline.items()
                   if row["result"] == "correct"):
                candidates.append(name)
        reports.append(dict(zip(GROUP, conditions), routes=stats, faster_candidates=candidates))
    return reports


if __name__ == "__main__":
    print(json.dumps(compare(json.loads(line) for line in sys.stdin if line.strip()), indent=2))
