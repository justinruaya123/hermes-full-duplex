"""Score joint-score trials through the same final spelling functions as Live."""

import json
import math
import statistics
import subprocess
import sys
from collections import defaultdict
from pathlib import Path

from dashboard.pronunciation import Spellings, load_english
from experiments.acoustic_bias import TERMS, score

CORRECT = r"""
const fs = require("node:fs")
const source = fs.readFileSync("desktop/plugin.js","utf8")
    .replace(/^import .*$/gm,"").replace("export default","const plugin =")
const {Vocabulary,explicitSpelling}=Function(source+"\nreturn {Vocabulary,explicitSpelling}")()
const lines=JSON.parse(fs.readFileSync(0,"utf8"))
console.log(JSON.stringify(lines.map(({terms,raw,spelling}) =>
    new Vocabulary().correct("chat",explicitSpelling.test(raw) ? raw : spelling,terms,true))))
"""


def corrected(rows):
    phones = load_english()
    if not phones:
        raise RuntimeError("Missing local eSpeak pronunciation dictionary")
    payload = []
    for row in rows:
        terms, raw = TERMS[row["group"]], row["raw"]
        spelling = Spellings(terms, phones).correct(raw)
        payload.append(dict(terms=terms, raw=raw, spelling=spelling))
    return json.loads(subprocess.check_output(["node", "-e", CORRECT],
                                               input=json.dumps(payload).encode()))


def timings(values):
    if not values:
        return "n/a"
    return f"{statistics.median(values):.1f}/{sorted(values)[math.ceil(.95*len(values))-1]:.1f}"


def report(path):
    groups = defaultdict(list)
    rows = [json.loads(line) for line in path.read_text().splitlines()]
    if not rows:
        raise ValueError("No scored clips")
    for row, text in zip(rows, corrected(rows), strict=True):
        row["text"] = text
        groups[row["mode"]].append(row)
    print(path.name, "WER | contextual hits | false | first, tail, nonfinal packet (p50/p95 ms)")
    for mode, batch in groups.items():
        for field in ("raw", "text"):
            errors, total, hits, count, false = map(sum, zip(*(
                score(x["ref"], x[field], TERMS[x["group"]]) for x in batch)))
            print(mode, len(batch), field, f"{errors}/{total} {100*errors/total:.2f}%",
                  f"{hits}/{count}", false, end=" ")
            if field == "text":
                print(timings([x["first"] for x in batch if x["first"] is not None]),
                      timings([x["tail"] for x in batch]),
                      timings([v for x in batch for v in x["costs"][:-1]]))
            else:
                print()
    path.with_suffix(".scores.json").write_text(json.dumps(groups))


if __name__ == "__main__":
    for filename in sys.argv[1:]:
        report(Path(filename))
