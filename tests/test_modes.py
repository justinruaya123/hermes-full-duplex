import unittest

from experiments.nemotron_modes import contexts, scan


class ModeTests(unittest.TestCase):
    def test_only_installed_streaming_windows_with_the_same_history(self):
        config = {'encoder': {'att_context_size': [[56, 3], [56, 0], [24, 1], [56, -1]]}}
        self.assertEqual(contexts(config), [0, 3])

    def test_first_caption_precedes_flush_and_late_results_are_marked(self):
        class Session:
            text = ''

            def feed(self, data):
                if len(data) < 2560:
                    self.text = 'first'

            def result(self):
                return self

            def finalize(self):
                self.text = 'final'

        for length, first in [(2560, None), (3200, 200)]:
            row = scan(Session(), [0] * length, 160)
            self.assertEqual(row['first_input_ms'], first)
            self.assertEqual(row['transcript'], 'final')
            self.assertGreaterEqual(row['flush_ms'], 0)

    def test_dboris_adapter_uses_native_push_and_flush_without_replaying_the_prefix(self):
        from experiments.dboris_replay import PushStream

        class Session:
            text = ''
            seen = []

            def push(self, data):
                self.seen.append(len(data))
                self.text = 'words'
                return self

            def flush(self):
                self.text = 'complete'
                return self

        engine = Session()
        row = scan(PushStream(engine), [0] * 5300, 160)
        self.assertEqual(engine.seen, [2560, 2560, 180])
        self.assertEqual(row['first_input_ms'], 160)
        self.assertEqual(row['transcript'], 'complete')

    def test_precision_probe_gives_every_clip_the_same_bounded_vocabulary(self):
        from experiments.precision_replay import HINTS

        self.assertLessEqual(max(map(len, HINTS.values())), 8)
        self.assertEqual(HINTS['pairs'][-2:], HINTS['scoped'][-2:])
        self.assertEqual(set(HINTS['scoped']) - set(HINTS['pairs']), {'Parakeet'})
        self.assertEqual(set(HINTS['pairs']) - set(HINTS['scoped']), {'Redis'})
