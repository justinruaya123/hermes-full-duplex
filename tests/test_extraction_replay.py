"""Synthetic replay contract. Never use the profile's voiceprint."""
import unittest

from experiments import extraction_replay as replay


class ExtractionReplay(unittest.TestCase):
    def test_mix_uses_active_speech_level_and_keeps_target_timing(self):
        import numpy as np

        target = np.array([0, .2, -.2, 0], dtype=np.float32)
        other = np.array([.4, .4, -.4, -.4], dtype=np.float32)
        result = replay.mix(target, other, 0)
        np.testing.assert_allclose(result, [.2, .4, -.4, -.2], atol=1e-6)
        np.testing.assert_allclose(target, [0, .2, -.2, 0])

    def test_rejected_target_counts_as_all_deletions(self):
        self.assertEqual(replay.score('Hello, how are you?', ''), (4, 4))
        self.assertEqual(replay.score('No.', 'NO!'), (0, 1))
        self.assertEqual(replay.score('', 'Stop task.'), (2, 0))

    def test_an_unmatched_hop_cannot_be_silently_dropped(self):
        import numpy as np

        with self.assertRaises(ValueError):
            replay.process(lambda audio: audio[:-1], np.zeros(2560, dtype=np.float32))

    def test_split_does_not_change_input_order_or_read_future_audio(self):
        import numpy as np

        packet = np.arange(2560, dtype=np.float32)
        events = list(replay.parts(packet, split=True))
        self.assertEqual([(at, len(x)) for at, x in events], [(128, 1920), (160, 640)])
        np.testing.assert_array_equal(np.concatenate([x for _, x in events]), packet)
        self.assertEqual([(at, len(x)) for at, x in replay.parts(packet, False)], [(160, 2560)])

    def test_quieter_overlap_uses_power_ratios_without_clipping(self):
        import numpy as np

        target = np.array([.9, -.9, .9, -.9], dtype=np.float32)
        other = np.array([.5, .5, -.5, -.5], dtype=np.float32)
        for level in (12, 18):
            audio = replay.mix(target, other, level)
            self.assertLessEqual(float(np.max(np.abs(audio))), .970001)
            ratio = (audio[0] - audio[1]) / (audio[0] + audio[1])
            self.assertAlmostEqual(20 * np.log10(ratio), level, places=4)

    def test_quieter_replay_pairs_the_same_two_secondary_levels(self):
        self.assertEqual(replay.levels(quiet=False), (6, 0))
        self.assertEqual(replay.levels(quiet=True), (12, 18))

    def test_unpaced_rows_publish_costs_but_no_latency_or_text(self):
        from experiments.extraction_score import measurement

        row = dict(paced=False, key='banana', db='6', path='raw', speaker='Daniel',
                   costs=[2, 4, 15], tails=[2, 4, 15], early=False, verified=800,
                   caption=900, end=300, text='a banana', reason='cap', words=2, errors=0)
        screen = measurement(row)
        self.assertNotIn('text', screen)
        self.assertEqual(screen['has_final'], 1)
        self.assertEqual(screen['packet_p95_ms'], 15)
        self.assertIsNone(screen['first_caption_ms'])
        row.update(paced=True, text='', reason='change')
        human = measurement(row)
        self.assertEqual(human['has_final'], 0)
        self.assertEqual(human['first_caption_ms'], 900)


class GateReplay(unittest.IsolatedAsyncioTestCase):
    async def test_a_speaker_change_discards_a_partial_without_finalizing(self):
        from types import SimpleNamespace
        from unittest.mock import AsyncMock
        import numpy as np

        engine = SimpleNamespace(started=True, rejected=False, pause={}, close=AsyncMock())

        async def feed(data, end):
            self.assertFalse(end)
            engine.rejected = engine.feed.await_count == 2
            return None if engine.rejected else 'Stop'

        engine.feed = AsyncMock(side_effect=feed)
        api = SimpleNamespace(Nemotron=lambda: engine, turn_model=lambda: None, TurnDetector=lambda _: None)
        audio = np.zeros(3 * replay.PACKET, dtype=np.float32)
        case = ('test', '0', 'other', audio, 0, len(audio), 'Stop task')
        result = await replay.trial(api, replay.extractor('raw', None, None), object(), case, False)
        self.assertEqual(result['reason'], 'change')
        self.assertEqual(result['text'], '')
        self.assertEqual(result['errors'], 2)
        self.assertEqual(result['caption_audio_ms'], 160)
        self.assertTrue(result['early'])
        engine.close.assert_awaited_once()
