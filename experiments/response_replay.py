"""Time real, muted answers in an isolated probe process. No token content is logged."""
from contextvars import ContextVar
import csv
import json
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
    phrase, answer = live.phrase_reply, live.EarlyReply.answer
    trace = ContextVar('trace', default=None)
    claiming = ContextVar('claiming', default=False)

    def mark(event):
        if trace.get() is not None:
            trace.get().setdefault(event, time.time_ns() // 1_000_000)

    def publish(result):
        for event, stamp in result.pop('_trace', {}).items():
            print(json.dumps(dict(event=event, wall_ms=stamp)), flush=True)
        return result

    async def timed_answer(*args, **kwargs):
        token = claiming.set(True)
        try:
            return publish(await answer(*args, **kwargs))
        finally:
            claiming.reset(token)

    async def timed_phrase(*args, **kwargs):
        token = trace.set({})
        try:
            if kwargs.get('private'):
                print(json.dumps(dict(event='draft_attempt')), flush=True)
                mark('draft')
            result = await phrase(*args, **kwargs)
            result['_trace'] = trace.get()
            if claiming.get() or kwargs.get('private'):
                return result
            return publish(result)
        finally:
            trace.reset(token)

    def timed_stream(events, instructions, prepare):
        result = stream(measured_stream(events, mark), instructions, prepare)
        mark('validated')
        return result

    async def timed_render(self, text):
        mark('synthesis')
        wav = await render(self, text)
        mark('rendered')
        return wav

    with (patch.object(api, 'stream_spoken', timed_stream),
          patch.object(live.HeartVoice, 'render', timed_render),
          patch.object(live, 'phrase_reply', timed_phrase),
          patch.object(live.EarlyReply, 'answer', timed_answer)):
        yield


def standalone_rows(events, bounds, mode):
    """A direct context_replay run has a clock per clip and no worker receipts."""
    tagged = []
    trial = 0
    for event in events:
        if event["event"] in ("ready", "done"):
            continue
        if event["event"] == "clock":
            trial += 1
            tagged.append(dict(mode=mode, trial=trial, event="trial", label=event["label"], job=None))
        if not trial or "job" in event:
            raise ValueError("Expected a direct answer replay")
        tagged.append(dict(event, mode=mode, trial=trial, job=None))
    if not trial:
        raise ValueError("Missing clips")
    return response_rows(tagged, bounds, standalone=True)


def response_rows(events, bounds, *, standalone=False):
    jobs = {e['job'] for e in events if e['event'] == 'result' and e['calls'] and e['chars']}
    rows = []
    for (mode, trial), group in groups_for(events):
        head = group[0]
        kinds = [e['event'] for e in group]
        if ((not standalone and head['job'] not in jobs) or head['event'] != 'trial'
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

        if standalone:
            bucket = 'first' if trial == 1 else 'warm'
        elif trial == 1:
            bucket = 'warmup'
        else:
            bucket = 'loaded' if covered(e['worker'] for e in group) else 'transition'
        row = dict(mode=mode, trial=trial, clip=label, job=head['job'],
                   bucket=bucket, caption_ms=stamp('partial')-start,
                   commit_ms=stamp('final')-end, token_ms=stamp('token')-end,
                   answer_ms=stamp('audio')-end, finished_ms=stamp('finished')-end,
                   attempts=kinds.count('draft_attempt'), notice=int('notice' in marks), transcript=marks['final']['value'],
                   answer=marks['finished']['value'])
        for kind in ('draft', 'validated', 'synthesis', 'rendered'):
            row[kind+'_ms'] = stamp(kind)-end if kind in marks else None
        # A reused draft supplies the one committed answer. Older traces
        # recorded reuse without counting private attempts.
        row['discarded'] = max(0, row['attempts'] - int('draft' in marks))
        row['requests'] = 1 + row['discarded']
        start_ms = row['draft_ms'] if 'draft' in marks else row['commit_ms']
        # Measure each interval on its own turn. A private request can
        # start before commit. A cache hit still counts toward delivery.
        row['to_token_ms'] = row['token_ms'] - start_ms
        row['heart_ms'] = None
        if 'synthesis' in marks and 'rendered' in marks:
            row['heart_ms'] = row['rendered_ms'] - row['synthesis_ms']
            if row['heart_ms'] < 0:
                raise ValueError(f'Invalid render timing in {mode} trial {trial}')
        if (not row['answer'] or not 0 <= row['commit_ms'] <= row['answer_ms'] <= row['finished_ms']
                or not 0 <= start_ms <= row['token_ms'] <= row['answer_ms']):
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
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("source", type=Path)
    parser.add_argument("folder", type=Path)
    parser.add_argument("target", type=Path)
    parser.add_argument("--standalone", choices=("native", "realtime"))
    args = parser.parse_args()
    source, folder, target = args.source, args.folder, args.target
    events = list(map(json.loads, source.read_text().splitlines()))
    clips = {e['label'] for e in events if e['event'] == ('clock' if args.standalone else 'trial')}
    bounds = {c: speech_bounds((folder / (c+'.pcm')).read_bytes()) for c in clips}
    if args.standalone:
        rows = standalone_rows(events, bounds, args.standalone)
        from statistics import median
        print(args.standalone, 'first answer ms', rows[0]['answer_ms'])
        if len(rows) > 1:
            print('warm', len(rows)-1, 'median answer ms', median(r['answer_ms'] for r in rows[1:]))
    else:
        rows = response_rows(events, bounds)
        match_trials(rows)
        for mode in ('native', 'realtime'):
            loaded = [r for r in rows if r['mode'] == mode and r['matched']]
            if loaded:
                print(mode, len(loaded), 'requests', sum(r['requests'] for r in loaded),
                      'discarded', sum(r['discarded'] for r in loaded),
                      'under_1s', sum(r['answer_ms'] < 1000 for r in loaded))
                for key in ('caption_ms', 'commit_ms', 'token_ms', 'validated_ms', 'synthesis_ms', 'rendered_ms',
                            'to_token_ms', 'heart_ms', 'answer_ms'):
                    values = [r[key] for r in loaded if r[key] is not None]
                    if values:
                        print(key, tails(values))
    with target.open('w', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=rows[0], lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)
