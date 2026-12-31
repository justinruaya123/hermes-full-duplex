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

    def test_early_deadline_needs_a_finished_phrase_and_no_returning_voice(self):
        detector = api.TurnDetector(Mock())
        detector.complete = True
        detector.confidence = .95
        detector.quiet = 8
        self.assertEqual(detector.deadline("Please use metric units"), 10)
        self.assertEqual(detector.deadline("What time is it"), 13)
        for fragment in ["Please use the", "I wanted to, um,", "Compare blue and",
                         "Change it because", "I'd like to know if", "Maybe we could",
                         "Please wait lang kasi", "The paper is about…"]:
            self.assertEqual(detector.deadline(fragment), 40, fragment)
        detector.resuming = True
        self.assertEqual(detector.deadline("Please use metric units"), 40)
        detector.quiet = 40
        self.assertGreater(detector.deadline("Please use metric units"), 40)
        detector.complete = None
        self.assertIsNone(detector.deadline("Please use metric units"))

    def test_uncertain_release_can_hide_a_connector_until_flush(self):
        detector = api.TurnDetector(Mock(return_value=.64))
        with patch.object(api, "speech_scores", return_value=[1]*5 + [0]*9):
            detector.feed(bytes(14*1024))
        self.assertTrue(detector.complete)
        self.assertGreater(detector.deadline("Compare the two options"), 18)
        self.assertEqual(detector.deadline("Compare the two options and"), 40)

    def test_unfinished_question_only_rechecks_once_on_real_clean_silence(self):
        score = Mock(return_value=True)
        detector = api.TurnDetector(score)
        detector.complete = False
        detector.quiet = 15
        detector.audio = bytearray(b'\0\x10' * 8000 + bytes(15*1024))
        self.assertEqual(detector.deadline('What should I do with the'), 40)
        score.assert_not_called()
        for _ in range(2):
            self.assertEqual(detector.deadline('How cold is the water'), 14)
        score.assert_called_once_with(detector.audio[:-5120])
        detector.audio[-1] = 30
        detector.complete = False
        detector.rechecked = False
        self.assertEqual(detector.deadline('How cold is the water'), 40)
        score.assert_called_once()

    async def test_deadline_only_applies_to_verified_local_listening(self):
        for enrolled, playback, text in [(True, False, 'Compare two options'),
                                         (False, False, 'Compare two options'),
                                         (True, True, 'Compare two options'),
                                         (True, False, '')]:
            stream = api.Nemotron()
            stream.started = True
            stream.reference = [1] if enrolled else None
            stream.playback = playback
            stream.decode = AsyncMock(return_value=text)
            stream.detector = Mock(complete=True)
            stream.detector.feed.return_value = {'quiet': 12, 'complete': False}
            stream.detector.deadline.return_value = 14
            await stream.feed(bytes(1024), False)
            if enrolled and not playback and text:
                self.assertEqual(stream.pause, {'quiet': 12, 'complete': True, 'target': 14})
            else:
                stream.detector.deadline.assert_not_called()
                self.assertNotIn('target', stream.pause)

    def test_new_voice_clears_a_previous_pause_recheck(self):
        detector = api.TurnDetector(Mock(return_value=.95))
        detector.rechecked = detector.complete = True
        detector.quiet = 15
        with patch.object(api, 'speech_scores', return_value=[1]*4):
            detector.feed(bytes(4096))
        self.assertFalse(detector.rechecked)
        self.assertIsNone(detector.deadline('Finish that thought'))

    def test_qualified_question_can_resolve_uncertainty_on_one_clean_recheck(self):
        for initial, complete in [(.35, False), (.64, True)]:
            d = api.TurnDetector(Mock(return_value=.88))
            d.audio = bytearray(b'\0\x10' * 8000 + bytes(15*1024))
            d.confidence, d.complete, d.quiet = initial, complete, 15
            for _ in range(2):
                self.assertEqual(d.deadline("What does that cost? Include the tax"), 14)
            self.assertTrue(d.complete)
            d.score.assert_called_once()
            self.assertEqual(len(d.score.call_args.args[0]), 16000 + 9*1024)

    def test_uncertain_question_keeps_waiting_for_an_unfinished_qualifier(self):
        for text in ["How much? Include the", "How much? Include taxes and",
                     "Is it ready? I want to", "Is it ready? Please give me a",
                     "What time is it? Please answer in", "Is it ready? Hold on,"]:
            d = api.TurnDetector(Mock(return_value=.99))
            d.audio = bytearray(b'\0\x10' * 8000 + bytes(15*1024))
            d.confidence, d.complete, d.quiet = .35, False, 15
            self.assertEqual(d.deadline(text), 40, text)
            d.score.assert_not_called()

    def test_marginal_positive_does_not_shorten_after_failed_recheck(self):
        for confidence in (.4, .84):
            d = api.TurnDetector(Mock(return_value=confidence))
            d.audio = bytearray(b'\0\x10' * 8000 + bytes(15*1024))
            d.confidence, d.complete, d.quiet = .65, True, 15
            for _ in range(2):
                self.assertEqual(d.deadline("What does that cost? Include the tax"), 21)
            d.score.assert_called_once()

    def test_comparison_can_hide_its_linking_word_until_the_next_packet(self):
        d = api.TurnDetector(Mock())
        d.confidence, d.complete, d.quiet = .95, True, 9
        for words in ("Let's compare the Mac", "Choose between tea", "You can use either the pen"):
            self.assertGreaterEqual(d.deadline(words), 24)
        for words in ("Compare the Mac with a PC", "Choose between tea and coffee",
                      "Use either the pen or the pencil"):
            self.assertEqual(d.deadline(words), 10)
        d.complete = False
        self.assertEqual(d.deadline("Please compare the Mac"), 40)
