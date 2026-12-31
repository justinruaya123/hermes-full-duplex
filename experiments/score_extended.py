"""Score the silent extended replay, keeping warmup, controls and transitions visible."""
import argparse
import csv
import json
import math
import re
import statistics
from pathlib import Path

from experiments.context_replay import LINES, PAUSES, PROJECT_LINES, TAGLISH
from experiments.load_replay import covered, series

REFERENCE = LINES | PROJECT_LINES | TAGLISH | {
    **{name: f'{left} {right}' for name, (left, right, _) in PAUSES.items()},
    'code': 'Please check ASR and MLX.',
    'define': 'What does ASR stand for?',
    'mixed': 'Use Freefall with Hermes.',
    'topic': 'How do you use Redis Cache?',
    'pair': 'Compare Bok Choy with Redis Cache.',
    'letters': 'What does MLX stand for?',
    'spoken': 'Compare MLX with ASR.',
    'split': 'Compare Deepgram with Freefall.',
}


def words(text):
    return re.findall(r"[a-z0-9]+", text.lower())


def groups_for(events):
    groups = {}
    for e in events:
        if e['event'] in ('ready', 'done', 'result'):
            continue
        groups.setdefault((e['mode'], e['trial']), []).append(e)
    return groups.items()


def stops(events):
    from experiments.realtime_bench import stop_rows
    rows = []
    for (mode, trial), group in groups_for(events):
        kinds = [e['event'] for e in group]
        if (kinds[0] != 'trial' or 'duck' not in kinds or 'error' in kinds
                or any(kinds.count(k) != 1 for k in ('trial', 'cut', 'final'))
                or any(e['job'] != group[0]['job'] for e in group)):
            raise ValueError(f"Incomplete or ambiguous {mode} interruption {trial}")
        (duck, final, cut), = stop_rows(group, skip_warmup=False)
        if not 0 <= duck <= final <= cut:
            raise ValueError(f"Invalid interruption timing for {mode} trial {trial}")
        bucket = 'warmup' if trial == 1 else 'stop'
        if not covered([e['worker'] for e in group]):
            bucket = 'transition'
        rows.append(dict(mode=mode, trial=trial, job=group[0]['job'], bucket=bucket,
                         duck_ms=duck, final_ms=final, cut_ms=cut))
    return rows


def summarize(events):
    rows = []
    for (mode, trial), group in groups_for(events):
        head = group[0]
        name = head['label']
        outcomes = [e for e in group if e['event'] in ('committed', 'rejected') or
                    (e['event'] == 'final' and e.get('value') == 'rejected')]
        if len(outcomes) != 1 or head['event'] != 'trial' or any(
                e['label'] != name or e['job'] != head['job'] or e['event'] == 'error' for e in group):
            raise ValueError(f"Incomplete or ambiguous {mode} trial {trial}")
        outcome = outcomes[0]
        accepted = outcome['event'] == 'committed'
        text = outcome['value'] if accepted else ''
        first = next((e['ms'] for e in group if e['event'] == 'partial'), None)
        cues = [e['ms'] for e in group if e['event'] == 'notice']
        bucket = 'long' if name in ('weather', 'tech', 'walk', 'longer') else 'short'
        if name == 'other':
            bucket = 'nonowner'
        if trial == 1:
            bucket = 'warmup'
        elif not covered([e['worker'] for e in group]):
            bucket = 'transition'
        rows.append(dict(mode=mode, trial=trial, clip=name, job=head['job'], bucket=bucket,
                         first_ms=first, commit_ms=outcome['ms'] if accepted else None,
                         cue_ms=cues[0] if cues else None, cues=len(cues), transcript=text,
                         exact=int(words(text) == words(REFERENCE[name])) if name != 'other' else None))
    return rows


def report(rows, interruptions=False, modes=('native', 'realtime')):
    for mode in modes:
        group = [r for r in rows if r['mode'] == mode]
        if not interruptions and [r['clip'] for r in group] != series():
            raise ValueError(f"Unexpected {mode} schedule")
        if any(r.get('clip') == 'other' and r['commit_ms'] is not None for r in group):
            raise ValueError('Non-owner accepted')
        short = [r for r in group if r['bucket'] in ('short', 'stop')]
        print(mode, len(short), "loaded trials")
        if not interruptions:
            print(sum(r['exact'] for r in short), "exact")
        keys = ('duck_ms', 'final_ms', 'cut_ms') if interruptions else ('first_ms', 'commit_ms')
        if short and 'caption_ms' in short[0]:
            keys = ('caption_ms', 'endpoint_ms')
        for key in keys:
            values = sorted(r[key] for r in short if r[key] is not None)
            if len(values) < 100 or len(values) != len(short):
                raise ValueError(f"Insufficient {mode} coverage for {key}")
            print(key, "median", statistics.median(values), "p95", values[math.ceil(.95*len(values))-1],
                  "p99", values[math.ceil(.99*len(values))-1], "max", values[-1])


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('target', type=Path)
    parser.add_argument('--realtime', action='store_true', help='Check only the Realtime schedule')
    group = parser.add_mutually_exclusive_group()
    group.add_argument('--stops', action='store_true')
    group.add_argument('--pcm', type=Path, help='Use synthetic speech bounds for timing')
    args = parser.parse_args()
    events = list(map(json.loads, args.source.read_text().splitlines()))
    jobs = {e['job'] for e in events if e['event'] == 'result' and e['calls'] and e['chars']}
    rows = stops(events) if args.stops else summarize(events)
    if not all(r['job'] in jobs for r in rows):
        raise ValueError("Missing successful Hermes job result")
    if args.pcm:
        from experiments.score_history import speech_bounds, time_from_speech
        bounds = {clip: speech_bounds((args.pcm / (clip + '.pcm')).read_bytes())
                  for clip in {r['clip'] for r in rows}}
        for row in rows:
            time_from_speech(row, bounds[row['clip']])
    report(rows, args.stops, ('realtime',) if args.realtime else ('native', 'realtime'))
    with args.target.open('w', newline='') as file:
        writer = csv.DictWriter(file, fieldnames=rows[0], lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)
