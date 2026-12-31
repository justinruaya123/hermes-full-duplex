"""Compare paired history replays. Read baseline and candidate JSONL in that order."""
import argparse
import csv
import json
import math
from pathlib import Path
from statistics import median

from experiments.acoustic_bias import score
from experiments.score_extended import REFERENCE, summarize


def speech_bounds(pcm):
    """Synthetic 16 kHz mono PCM16 only. Ignore the variable trailing silence."""
    import numpy as np

    samples = np.frombuffer(pcm, dtype="<i2")
    frames = np.pad(samples, (0, -len(samples) % 160)).reshape(-1, 160)
    active = np.flatnonzero(np.mean(frames.astype(np.float32) ** 2, axis=1) >= 100 ** 2)
    if not len(active):
        raise ValueError("Silent timing reference")
    return int(active[0]) * 10, int(active[-1] + 1) * 10


def time_from_speech(row, bounds):
    start, end = bounds
    row['speech_start_ms'], row['speech_end_ms'] = start, end
    row['caption_ms'] = None if row['first_ms'] is None else row['first_ms'] - start
    row['endpoint_ms'] = None if row['commit_ms'] is None else row['commit_ms'] - end


def tails(values):
    ordered = sorted(values)
    return (median(ordered), *(ordered[math.ceil(len(ordered) * p) - 1] for p in (.95, .99)))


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
        if 'endpoint_ms' in before[0]:
            for key in ('caption_ms', 'endpoint_ms'):
                for group in (before, after):
                    print(key, group[0]['revision'], 'median/p95/p99', tails(r[key] for r in group))
        for rev in ('base', 'candidate'):
            long = [r for r in rows if r['mode'] == mode and r['revision'] == rev and r['matched_long']]
            if long:
                print(mode, rev, 'long turns with a cue', sum(bool(r['cues']) for r in long), 'of', len(long))
        for key in ('first_ms', 'commit_ms'):
            changes = [b[key] - a[key] for a, b in zip(before, after, strict=True)]
            print(key, median(r[key] for r in before), median(r[key] for r in after),
                  'paired median', median(changes), 'range', min(changes), max(changes))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('baseline', 'candidate', 'target'):
        parser.add_argument(name, type=Path)
    parser.add_argument('--pcm', type=Path, help='Measure latency against the original synthetic clips')
    args = parser.parse_args()
    trials = compare(*(list(map(json.loads, path.read_text().splitlines()))
                       for path in (args.baseline, args.candidate)))
    if args.pcm:
        bounds = {name: speech_bounds((args.pcm / (name + '.pcm')).read_bytes())
                  for name in {row['clip'] for row in trials}}
        for row in trials:
            time_from_speech(row, bounds[row['clip']])
    report(trials)
    with args.target.open('w', newline='') as file:
        writer = csv.DictWriter(file, fieldnames=trials[0], lineterminator='\n')
        writer.writeheader()
        writer.writerows(trials)
