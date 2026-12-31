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
