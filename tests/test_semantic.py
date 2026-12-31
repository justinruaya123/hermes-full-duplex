import unittest
from unittest.mock import AsyncMock, Mock, patch

from dashboard import plugin_api as api


class SemanticTests(unittest.IsolatedAsyncioTestCase):
    def test_classify_once_per_pause_and_ignore_isolated_vad_spikes(self):
        score = Mock(side_effect=[False, True])
        detector = api.TurnDetector(score)
        pcm = bytes(1024 * 10)
        with patch.object(api, "speech_scores", side_effect=[
            [1]*5 + [0]*5, [0]*6 + [1] + [0]*3, [1]*10, [1]*4 + [0]*6
        ]):
            self.assertEqual(detector.feed(pcm), {"quiet": 5, "complete": False})
            self.assertEqual(detector.feed(pcm), {"quiet": 15, "complete": False})
            self.assertEqual(detector.feed(pcm), {"quiet": 0, "complete": None})
            self.assertEqual(detector.feed(pcm), {"quiet": 6, "complete": True})
        self.assertEqual(score.call_count, 2)

    async def test_untrusted_audio_cannot_trigger_model_or_decode(self):
        stream = api.Nemotron()
        stream.detector = Mock()
        stream.reference = [1]
        stream.decode = AsyncMock()
        with patch.object(api, "voiced_segment", return_value=b""):
            await stream.feed(bytes(16000), False)
        stream.decode.assert_not_called()
        stream.detector.feed.assert_not_called()
        await stream.close()
        self.assertIsNone(stream.detector)

    async def test_missing_requested_model_closes_turn_and_reports_setup_error(self):
        with patch.object(api.Nemotron, "open", new_callable=AsyncMock), patch.object(
            api, "turn_model", side_effect=FileNotFoundError
        ):
            with self.assertRaises(api.HTTPException) as error:
                await api.start(api.Start(asr="nemotron", semantic=True))
        self.assertEqual(error.exception.status_code, 503)
        self.assertIn("Smart Turn", error.exception.detail)
        self.assertFalse(api.turns)

    def test_audio_context_is_bounded_to_eight_seconds(self):
        detector = api.TurnDetector(Mock())
        with patch.object(api, "speech_scores", return_value=[1]*40):
            for _ in range(10):
                detector.feed(bytes(40960))
        self.assertEqual(len(detector.audio), 8 * 16000 * 2)
        detector.score.assert_not_called()

    def test_resampler_fragment_does_not_count_as_a_whole_silence_frame(self):
        detector = api.TurnDetector(Mock(return_value=True))
        with patch.object(api, 'speech_scores', side_effect=lambda data: [0] * ((len(data)+1023)//1024)):
            self.assertEqual(detector.feed(bytes(5120-32))['quiet'], 4)
            self.assertIsNone(detector.complete)
            self.assertEqual(detector.feed(bytes(32))['quiet'], 5)
            self.assertEqual(detector.feed(bytes(16))['quiet'], 5)
            detector.score.assert_called_once_with(bytes(3072))
