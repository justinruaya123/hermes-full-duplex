import unittest
from experiments import load_replay as load


class ExtendedTests(unittest.TestCase):
    def test_stress_schedule_separates_controls_and_excludes_warmup(self):
        names = load.series()
        self.assertEqual(names[0], 'banana')
        self.assertGreaterEqual(len([x for x in names[1:] if x not in ('other', 'weather')]), 100)
        self.assertIn('weather', names)
        self.assertIn('other', names)
        self.assertIn('negative', names)
        self.assertIn('pair', names)

    def test_only_fully_covered_trials_can_count(self):
        self.assertTrue(load.covered(['RUNNING', 'RUNNING']))
        self.assertFalse(load.covered(['RUNNING', 'SUCCEEDED']))
        self.assertFalse(load.covered([]))

    def test_worker_handoff_and_truncated_trials_do_not_inflate_scores(self):
        from experiments.score_extended import summarize

        def event(kind, **fields):
            return dict(event=kind, mode="native", label="edit", trial=2,
                        job=1, worker="RUNNING", covered=True, **fields)
        trial = [event("trial"), event("partial", ms=1000),
                 event("committed", value="Change that to a vegetable.", ms=2350)]
        row, = summarize(trial)
        self.assertEqual(row['exact'], 1)
        self.assertEqual(row['bucket'], 'short')
        trial[-1]['worker'] = 'SUCCEEDED'
        self.assertEqual(summarize(trial)[0]['bucket'], 'transition')
        with self.assertRaises(ValueError):
            summarize(trial[:-1])
        with self.assertRaises(ValueError):
            summarize(trial + trial[-1:])

    def test_stop_summary_preserves_failed_cuts_and_transition_exclusions(self):
        from experiments.score_extended import stops

        def event(kind, ms):
            return dict(event=kind, mode='native', label='stop', trial=2,
                        job=1, worker='RUNNING', ms=ms, value='Stop.')
        trial = [event("trial", 0), event("duck", 20), event("final", 39), event("cut", 40)]
        self.assertEqual(stops(trial)[0]['cut_ms'], 40)
        trial[-1]['worker'] = 'SUCCEEDED'
        self.assertEqual(stops(trial)[0]['bucket'], 'transition')
        with self.assertRaises(ValueError):
            stops(trial[:-1])

    def test_phrase_probe_uses_same_terms_for_controls_and_only_writes_synthetic_audio(self):
        from experiments.phrase_replay import cases
        rows = list(cases())
        self.assertTrue(any(group == 'mixed' for _, group, _, _ in rows))
        self.assertTrue(any(group == 'control' for _, group, _, _ in rows))
        for _, _, _, hints in rows:
            self.assertEqual(len(hints), 2)
            self.assertTrue(all(len(pair.split()) == 2 for pair in hints))

    def test_stop_must_belong_to_a_single_child_and_follow_duck(self):
        from experiments.score_extended import stops

        def event(kind, ms, job=1):
            return dict(event=kind, mode='native', label='stop', trial=2,
                        job=job, worker='RUNNING', ms=ms, value='Stop.')

        for trial in ([event("trial", 0), event("duck", 5), event("final", 7), event("cut", 8, 2)],
                      [event("trial", 0), event("duck", 9), event("final", 7), event("cut", 8)],
                      [event("trial", 0), event("final", 7), event("cut", 8)]):
            with self.assertRaises(ValueError):
                stops(trial)

    def test_project_replay_has_fixed_budget_and_separate_negative_controls(self):
        from experiments.context_replay import TERMS, PROJECT_TERMS, PROJECT_LINES
        from experiments.score_extended import REFERENCE

        self.assertEqual(len(TERMS), len(PROJECT_TERMS))
        self.assertNotIn('Parakeet', TERMS)
        self.assertEqual(set(PROJECT_TERMS) - set(TERMS), {'Parakeet'})
        self.assertIn('cash price', PROJECT_LINES['money'])
        self.assertIn('parakeet flew', PROJECT_LINES['garden'])
        for clip, text in PROJECT_LINES.items():
            self.assertEqual(REFERENCE[clip], text)
        self.assertEqual(REFERENCE['mixed'], 'Use Freefall with Hermes.')

    def test_history_replay_uses_only_the_synthetic_chat(self):
        from experiments.context_replay import stored_terms
        from dashboard import plugin_api as api

        result = stored_terms(api)
        self.assertIn('Parakeet', result['confirmed'])
        self.assertNotIn('Paragate', result['confirmed'])
        self.assertLessEqual(len(result['confirmed']), 12)
        self.assertIn(('Paragate', 'Parakeet'), result['corrections'])

    def test_history_comparison_retains_exclusions_and_rejects_missing_trials(self):
        from experiments.score_history import compare

        def run(state):
            events = [dict(event='result', job=1, calls=1, chars=100)]
            for i, label in enumerate(['banana', 'edit', 'name', 'other'], 1):
                row = dict(mode='native', trial=i, label=label, job=1, worker='RUNNING')
                events.append(dict(row, event='trial'))
                if label == 'other':
                    events.append(dict(row, event='rejected', ms=900))
                    continue
                events.append(dict(row, event='partial', ms=1000))
                if label == 'name':
                    row['worker'] = state
                events.append(dict(row, event='committed', value='Change that to a vegetable.', ms=2400))
            return events

        a, b = run('RUNNING'), run('SUCCEEDED')
        rows = compare(a, b)
        self.assertEqual([r['clip'] for r in rows if r['matched']], ['edit', 'edit'])
        self.assertEqual(len(rows), 8)
        for invalid in (b[1:], b[:-2]):
            with self.assertRaises(ValueError):
                compare(a, invalid)

    def test_realtime_probe_separates_packet_phase_and_decode_and_flush(self):
        from experiments.context_replay import feed_timing

        frames = [(80, 83, False, False, False), (240, 263, True, False, False),
                  (400, 437, True, True, False), (560, 562, True, True, False),
                  (562, 615, False, False, True)]
        self.assertEqual(feed_timing(frames), dict(first_feed=80, verified=263, partial_feed=400,
                         partial_work=37, last_feed=560, flush=53, longest=37))
        self.assertIsNone(feed_timing(frames[:1])['verified'])

    def test_paired_history_preserves_continuous_long_turn_cues_and_stage_times(self):
        from experiments.score_history import compare

        def run(state):
            row = dict(mode='realtime', label='tech', trial=2, job=1, worker='RUNNING')
            return [dict(row, event='trial'), dict(row, event='partial', ms=1050),
                    dict(row, event='notice', ms=6100), dict(row, event='committed', ms=9750, value='Hi'),
                    dict(row, event='timing', worker=state, value={'partial_feed': 1000, 'flush': 40}),
                    dict(event='result', job=1, calls=1, chars=200)]

        before, after = compare(run('RUNNING'), run('RUNNING'))
        self.assertEqual((after['matched_long'], after['matched'], after['cues']), (1, 0, 1))
        self.assertEqual((after['partial_feed'], after['flush']), (1000, 40))
        a, b = compare(run('SUCCEEDED'), run('RUNNING'))
        self.assertFalse(a['matched_long'] or b['matched_long'])

    def test_tail_times_use_speech_bounds_and_retain_missing_controls(self):
        from experiments.score_history import speech_bounds, time_from_speech, tails
        pcm = bytes(640) + (b'\x80\0' * 160) + bytes(320) + b'\0\x01' * 65 + bytes(960)
        self.assertEqual(speech_bounds(pcm), (20, 50))
        with self.assertRaises(ValueError):
            speech_bounds(bytes(640))
        row = dict(first_ms=930, commit_ms=1600)
        time_from_speech(row, (320, 1100))
        self.assertEqual((row['caption_ms'], row['endpoint_ms']), (610, 500))
        row = dict(first_ms=None, commit_ms=None)
        time_from_speech(row, (320, 1100))
        self.assertIsNone(row['endpoint_ms'])
        self.assertEqual(tails(range(1, 41)), (20.5, 38, 40))

    def test_realtime_soak_requires_full_schedule_and_rejected_controls(self):
        from contextlib import redirect_stdout
        from io import StringIO
        from experiments.score_extended import report

        rows = [dict(mode='realtime', clip=name, exact=1, first_ms=980,
                     commit_ms=None if name == 'other' else 2500,
                     caption_ms=660, endpoint_ms=535,
                     bucket='short' if name not in ('other', 'weather') else 'control')
                for name in load.series()]
        output = StringIO()
        with redirect_stdout(output):
            report(rows, modes=('realtime',))
            self.assertIn('caption_ms', output.getvalue())
            with self.assertRaises(ValueError):
                report(rows[:-1], modes=('realtime',))
            rows[load.series().index('other')]['commit_ms'] = 999
            with self.assertRaises(ValueError):
                report(rows, modes=('realtime',))


class ContinuationTests(unittest.TestCase):
    def test_synthetic_gap_and_reference_include_the_second_phrase(self):
        from experiments.context_replay import PAUSES, pause_audio
        from experiments.score_extended import REFERENCE, words
        from experiments.score_history import speech_bounds

        voice = b'\0\x10' * 1600
        for name, (prefix, continuation, gap) in PAUSES.items():
            phrase = bytes(3200) + voice + bytes(3200)
            start, end = speech_bounds(pause_audio(phrase, phrase, gap))
            self.assertEqual(end - start, 200 + gap)
            self.assertEqual(words(REFERENCE[name]), words(prefix) + words(continuation))

    def test_last_paused_utterance_with_a_job_transition_is_kept_but_unpaired(self):
        from experiments.score_extended import REFERENCE
        from experiments.score_history import compare

        def events(state):
            rows = []
            for trial, label in enumerate(('banana', 'pause6'), 1):
                row = dict(mode='native', trial=trial, label=label, job=1, worker='RUNNING')
                rows.append(dict(row, event='trial'))
                rows.append(dict(row, event='partial', ms=900))
                if trial == 2:
                    row['worker'] = state
                rows.append(dict(row, event='committed', ms=4900, value=REFERENCE[label]))
            return rows + [dict(event='result', job=1, calls=1, chars=100)]

        rows = compare(events('RUNNING'), events('SUCCEEDED'))
        self.assertEqual(rows[-1]['bucket'], 'transition')
        self.assertTrue(rows[-1]['exact'])
        self.assertFalse(any(row['matched'] for row in rows))


class ReplayBoundaryTests(unittest.IsolatedAsyncioTestCase):
    async def test_each_clip_consumes_its_own_clear_receipt(self):
        from unittest.mock import AsyncMock
        from experiments.context_replay import clear_audio

        ws = AsyncMock()
        ws.recv.side_effect = ['{"type":"input_audio_buffer.cleared"}',
                               '{"type":"conversation.item.input_audio_transcription.delta"}']
        await clear_audio(ws)
        ws.send.assert_awaited_once_with('{"type":"input_audio_buffer.clear"}')
        self.assertIn("delta", await ws.recv())
        ws.recv.side_effect = ['{"type":"error","error":{"code":"bad_input"}}']
        with self.assertRaisesRegex(RuntimeError, 'bad_input'):
            await clear_audio(ws)
