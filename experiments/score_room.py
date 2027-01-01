"""Score fixed room replays. No transcripts or speaker templates in the CSV."""
import argparse
import csv
import json
from pathlib import Path

from experiments.extraction_replay import score


def measure(root, arm, dataset):
    cases = json.loads((root / dataset / "cases.json").read_text())
    feed = [json.loads(line) for line in (root / f"{arm}-{dataset}.out").read_text().splitlines()]
    jobs = {e["job"]: e for e in feed if e["event"] == "result"}
    for mode in ("native", "realtime"):
        # First utterance per connection is a warmup. Score even missing captions and rejections.
        for number, (label, case) in enumerate(cases.items(), 2):
            group = [e for e in feed if e.get("mode") == mode and e.get("trial") == number]
            if not group or group[0]["label"] != label or group[0]["event"] != "trial":
                raise ValueError(f"Missing {mode} {label}")
            events = {e["event"]: e for e in group}
            if "error" in events or not ({"rejected", "committed", "final"} & events.keys()):
                raise ValueError(f"Incomplete {mode} {label}")
            job = jobs[group[0]["job"]]
            if not job["calls"] or not job["chars"]:
                raise ValueError("Missing real subagent result")
            partial = events.get("partial")
            committed = events.get("committed")
            errors, words = score(case["text"], committed["value"] if committed else "")
            end = round(committed["ms"] - case["last"]) if committed and words else None
            yield dict(arm=arm, dataset=dataset, mode=mode, label=label, target=case["key"],
                       speaker=case["speaker"], level=case["level"], words=words, edits=errors,
                       caption_ms=round(partial["ms"] - case["first"]) if partial else None,
                       commit_ms=end, committed=int(bool(committed)), early=int(end is not None and end < 0),
                       covered=int(all(r["covered"] for r in group)), job=job["job"],
                       model=job["model"], calls=job["calls"], seconds=job["seconds"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    rows = [row for arm in ("baseline", "isolated") for dataset in ("synth", "human")
            for row in measure(args.folder, arm, dataset)]
    with args.output.open("w") as fp:
        writer = csv.DictWriter(fp, fieldnames=rows[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
