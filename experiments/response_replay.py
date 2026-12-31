"""Time real, muted answers in an isolated probe process. No token content is logged."""
import csv
import json
import sys
import time
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch

from experiments.score_extended import groups_for
from experiments.load_replay import covered
from experiments.score_history import speech_bounds, tails


def measured_stream(events, mark):
    seen = False
    for event in events:
        if not seen and event.choices and event.choices[0].delta.content:
            mark('token')
            seen = True
        yield event


@contextmanager
def instrument():
    from dashboard import plugin_api as api, realtime as live

    stream, render = api.stream_spoken, live.HeartVoice.render
    pending = False

    def mark(event):
        # Node and Python share the host wall clock. Only subtract the trial origin.
        print(json.dumps(dict(event=event, wall_ms=time.time_ns() // 1_000_000)), flush=True)

    def timed_stream(events, instructions, prepare):
        nonlocal pending
        pending = True
        answer = stream(measured_stream(events, mark), instructions, prepare)
        mark('validated')
        return answer

    async def timed_render(self, text):
        nonlocal pending
        measure = pending
        if measure:
            pending = False
            mark('synthesis')
        wav = await render(self, text)
        if measure:
            mark('rendered')
        return wav

    with patch.object(api, 'stream_spoken', timed_stream), patch.object(live.HeartVoice, 'render', timed_render):
        yield


def response_rows(events, bounds):
    jobs = {e['job'] for e in events if e['event'] == 'result' and e['calls'] and e['chars']}
    rows = []
    for (mode, trial), group in groups_for(events):
        head = group[0]
        kinds = [e['event'] for e in group]
        if (head['job'] not in jobs or head['event'] != 'trial'
                or any(kinds.count(k) != 1 for k in ('trial', 'final', 'token', 'finished'))
                or any(e['job'] != head['job'] or e['event'] in ('error', 'submit', 'rejected')
                       for e in group)):
            raise ValueError(f'Invalid workload or response in {mode} trial {trial}')
        marks = {}
        for event in group:
            marks.setdefault(event['event'], event)
        label = head['label']
        start, end = bounds[label]

        def stamp(kind):
            if kind not in marks:
                raise ValueError(f'Missing {kind} in {mode} trial {trial}')
            row = marks[kind]
            if 'wall_ms' in row:
                return row['wall_ms'] - marks['clock']['value']
            return row['ms']

        bucket = 'loaded' if covered(e['worker'] for e in group) else 'transition'
        row = dict(mode=mode, trial=trial, clip=label, job=head['job'],
                   bucket='warmup' if trial == 1 else bucket, caption_ms=stamp('partial')-start,
                   commit_ms=stamp('final')-end, token_ms=stamp('token')-end,
                   answer_ms=stamp('audio')-end, finished_ms=stamp('finished')-end,
                   notice=int('notice' in marks), transcript=marks['final']['value'],
                   answer=marks['finished']['value'])
        for kind in ('validated', 'synthesis', 'rendered'):
            row[kind+'_ms'] = stamp(kind)-end if kind in marks else None
        if not row['answer'] or not 0 <= row['commit_ms'] <= row['token_ms'] <= row['answer_ms'] <= row['finished_ms']:
            raise ValueError(f'Invalid response timing in {mode} trial {trial}')
        rows.append(row)
    return rows


def match_trials(rows):
    native = [r for r in rows if r['mode'] == 'native']
    realtime = [r for r in rows if r['mode'] == 'realtime']
    for a, b in zip(native, realtime, strict=True):
        if a['trial'] != b['trial'] or a['clip'] != b['clip']:
            raise ValueError('Unmatched question schedule')
        a['matched'] = b['matched'] = int(a['bucket'] == b['bucket'] == 'loaded')
    if not any(r['matched'] for r in native):
        raise ValueError('No paired answers under load')


if __name__ == '__main__':
    source, folder, target = map(Path, sys.argv[1:])
    events = list(map(json.loads, source.read_text().splitlines()))
    clips = {e['label'] for e in events if e['event'] == 'trial'}
    rows = response_rows(events, {c: speech_bounds((folder / (c+'.pcm')).read_bytes()) for c in clips})
    match_trials(rows)
    for mode in ('native', 'realtime'):
        loaded = [r for r in rows if r['mode'] == mode and r['matched']]
        if loaded:
            print(mode, len(loaded))
            for key in ('caption_ms', 'commit_ms', 'token_ms', 'validated_ms', 'synthesis_ms', 'rendered_ms', 'answer_ms'):
                print(key, tails(r[key] for r in loaded))
    with target.open('w', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=rows[0], lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)
