"""Compare paired history replays. Read baseline and candidate JSONL in that order."""
import csv
import json
import sys
from pathlib import Path
from statistics import median

from experiments.acoustic_bias import score
from experiments.score_extended import REFERENCE, summarize


def compare(before, after):
    groups = []
    trace = {}
    for revision, events in [('base', before), ('candidate', after)]:
        for e in events:
            if e['event'] == 'timing':
                trace[revision, e['mode'], e['trial']] = e['value']
        jobs = {e['job'] for e in events if e['event'] == 'result' and e['calls'] and e['chars']}
        rows = [dict(revision=revision, **r) for r in summarize(events)]
        if not rows or any(r['job'] not in jobs for r in rows):
            raise ValueError('Missing successful Hermes job')
        groups.append(rows)

    for a, b in zip(*groups, strict=True):
        if any(a[k] != b[k] for k in ('mode', 'trial', 'clip')):
            raise ValueError('Unmatched schedule')
        for row in (a, b):
            control = row['clip'] == 'other'
            if control and row['commit_ms'] is not None:
                raise ValueError('Non-owner accepted')
            row['reference'] = '(reject)' if control else REFERENCE[row['clip']]
            row['edits'] = None if control else score(row['reference'], row['transcript'], [])[0]
            row['matched'] = int(a['bucket'] == b['bucket'] == 'short')
            row['matched_long'] = int(a['bucket'] == b['bucket'] == 'long')
            timing = trace.get((row['revision'], row['mode'], row['trial']), {})
            for key in ('first_feed', 'verified', 'partial_feed', 'partial_work', 'last_feed', 'flush', 'longest'):
                row[key] = timing.get(key)
    return groups[0] + groups[1]


def report(rows):
    for mode in sorted({r['mode'] for r in rows}):
        before, after = [[r for r in rows if r['matched'] and r['mode'] == mode and r['revision'] == rev]
                         for rev in ('base', 'candidate')]
        for group in (before, after):
            if not group or any(r['first_ms'] is None or r['commit_ms'] is None for r in group):
                raise ValueError('Missing caption or commit in matched trial')
            print(mode, group[0]['revision'], len(group), 'exact', sum(r['exact'] for r in group),
                  'edits', sum(r['edits'] for r in group))
        for rev in ('base', 'candidate'):
            long = [r for r in rows if r['mode'] == mode and r['revision'] == rev and r['matched_long']]
            if long:
                print(mode, rev, 'long turns with a cue', sum(bool(r['cues']) for r in long), 'of', len(long))
        for key in ('first_ms', 'commit_ms'):
            changes = [b[key] - a[key] for a, b in zip(before, after, strict=True)]
            print(key, median(r[key] for r in before), median(r[key] for r in after),
                  'paired median', median(changes), 'range', min(changes), max(changes))


if __name__ == '__main__':
    baseline, candidate, target = map(Path, sys.argv[1:])
    trials = compare(*(list(map(json.loads, path.read_text().splitlines()))
                       for path in (baseline, candidate)))
    report(trials)
    with target.open('w', newline='') as file:
        writer = csv.DictWriter(file, fieldnames=trials[0], lineterminator='\n')
        writer.writeheader()
        writer.writerows(trials)
