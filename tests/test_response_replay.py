import unittest
from types import SimpleNamespace

from experiments.response_replay import measured_stream, response_rows


class ResponseReplayTests(unittest.TestCase):
    def test_one_token_event_ignores_metadata_and_never_exposes_text(self):
        rows = []
        events = [SimpleNamespace(choices=[])]
        for content in (None, '', '{"say":"', 'hello"}'):
            events.append(SimpleNamespace(choices=[
                SimpleNamespace(delta=SimpleNamespace(content=content))]))
        self.assertEqual(list(measured_stream(events, rows.append)), events)
        self.assertEqual(rows, ['token'])

    def test_exclude_cues_warmup_and_worker_transitions(self):
        events = []
        for trial in range(1, 4):
            for event, ms in [('trial', 0), ('partial', 900), ('final', 2050), ('notice', 2100),
                              ('token', 2200), ('audio', 2610), ('audio', 3900), ('finished', 4200)]:
                events.append(dict(mode='native', label='banana', job=1, trial=trial,
                                   worker='RUNNING' if trial != 3 or event != 'audio' else 'SUCCEEDED',
                                   event=event, ms=ms, value='Yellow.'))
        events.append(dict(event='result', job=1, calls=1, chars=200))
        rows = response_rows(events, {'banana': (300, 1600)})
        self.assertEqual([r['bucket'] for r in rows], ['warmup', 'loaded', 'transition'])
        self.assertEqual(rows[1]['answer_ms'], 1010)
        self.assertEqual(rows[1]['token_ms'], 600)
        self.assertEqual(rows[1]['commit_ms'], 450)
        for missing in ('audio', 'token', 'result', 'finished'):
            with self.assertRaises(ValueError):
                response_rows([r for r in events if r['event'] != missing], {'banana': (300, 1600)})

    def test_match_the_same_questions_under_continuous_load(self):
        from experiments.response_replay import match_trials

        rows = [
            dict(mode=mode, trial=i, clip=clip, bucket=bucket)
            for mode in ('native', 'realtime')
            for i, (clip, bucket) in enumerate([
                ('banana', 'warmup'), ('math', 'loaded'), ('ice', 'loaded')
            ], 1)
        ]
        rows[-1]['bucket'] = 'transition'
        match_trials(rows)
        self.assertEqual([r['matched'] for r in rows], [0, 1, 0, 0, 1, 0])
        rows[-1]['clip'] = 'math'
        with self.assertRaises(ValueError):
            match_trials(rows)

    def test_never_attribute_a_second_reply_to_a_single_request(self):
        events = [dict(mode='native', label='banana', job=1, trial=1, worker='RUNNING',
                       event=kind, ms=i * 100, value='Yellow.')
                  for i, kind in enumerate(['trial', 'partial', 'final', 'token', 'audio',
                                            'finished', 'token', 'audio', 'finished'])]
        events.append(dict(event='result', job=1, calls=1, chars=200))
        with self.assertRaises(ValueError):
            response_rows(events, {'banana': (10, 200)})

    def test_early_answer_may_start_privately_but_cannot_play_before_commit(self):
        rows = [dict(event=k, ms=ms, label='week', job=1, mode='native',
                     trial=1, worker='RUNNING', value='Seven days.')
                for k, ms in [('trial', 0), ('partial', 700), ('draft', 1750),
                              ('token', 1950), ('final', 2050), ('audio', 2350), ('finished', 3010)]]
        rows.append(dict(event='result', job=1, calls=1, chars=200))
        bounds = {'week': (300, 1600)}
        result, = response_rows(rows, bounds)
        self.assertEqual(result['draft_ms'], 150)
        self.assertEqual(result['answer_ms'], 750)
        with self.assertRaises(ValueError):
            response_rows([r for r in rows if r['event'] != 'draft'], bounds)
        rows[5]['ms'] = 2049
        with self.assertRaises(ValueError):
            response_rows(rows, bounds)

    def test_reused_draft_counts_as_the_answer_and_misses_cost_one_more(self):
        for attempts, reused, total in [(0, False, 1), (1, True, 1), (1, False, 2), (2, True, 2)]:
            kinds = ['trial', 'partial'] + ['draft_attempt'] * attempts
            if reused:
                kinds.append('draft')
            kinds.extend(['final', 'token', 'audio', 'finished'])
            rows = [dict(event=k, ms=i*100, label='week', job=1, mode='native',
                         trial=1, worker='RUNNING', value='Seven days.')
                    for i, k in enumerate(kinds)]
            rows.append(dict(event='result', job=1, calls=1, chars=100))
            result, = response_rows(rows, {'week': (0, 150)})
            self.assertEqual(result['requests'], total)
            self.assertEqual(result['discarded'], total - 1)
