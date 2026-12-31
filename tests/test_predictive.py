import asyncio
import threading
import unittest
from unittest.mock import AsyncMock, Mock, patch

from dashboard import plugin_api as api


class PredictiveTests(unittest.IsolatedAsyncioTestCase):
    def test_audio_is_contiguous_and_requires_two_frames_with_future_speech(self):
        detector = api.ListenerCue()
        # A high score on its own or near an end of turn must stay silent.
        with patch.object(detector, "step", side_effect=[
            (0.6, 0.96), (0.8, 0.1), (0.6, 0.97), (0.5, 0.97)
        ]) as step:
            data = bytes(range(256)) * 20
            self.assertIsNone(detector.feed(data[:1024]))
            self.assertIsNone(detector.feed(data[1024:3840]))
            self.assertEqual(detector.feed(data[3840:]), 0)
            self.assertEqual(b"".join(x.args[0] for x in step.call_args_list), data)

    async def test_blocked_predictor_cannot_hold_up_asr_or_finalization(self):
        gate = threading.Event()
        engine = api.Nemotron()
        engine.reference = [1]
        engine.started = True
        engine.predictor = api.ListenerCue()
        engine.predictor.feed = lambda _: gate.wait(2)
        engine.detector = Mock()
        engine.detector.feed.return_value = {"quiet": 0, "complete": None}
        engine.decode = AsyncMock(return_value="words")
        try:
            for end in (False, False, True):
                self.assertEqual(await asyncio.wait_for(engine.feed(bytes(5120), end), .3), "words")
            self.assertNotIn("listener", engine.pause)
            await engine.close()
            self.assertIsNone(engine.predictor)
        finally:
            gate.set()

    async def test_unverified_sound_never_reaches_the_listener(self):
        engine = api.Nemotron()
        engine.reference = [1]
        engine.detector = Mock()
        engine.predictor = Mock()
        with patch.object(api, 'voiced_segment', return_value=b''):
            await engine.feed(bytes(5120), False)
        self.assertEqual(engine.predictor.mock_calls, [])

    async def test_missing_asset_is_explicit_without_downgrading_voice_id(self):
        with patch.object(api.Nemotron, 'open', new_callable=AsyncMock), patch.object(
            api, "turn_model", return_value=Mock()
        ), patch.object(api, "LISTENER_MODEL") as path:
            path.is_file.return_value = False
            with self.assertRaises(api.HTTPException):
                await api.start(api.Start(asr='nemotron', semantic=True, predictive=True))
        self.assertFalse(api.turns)

    def test_predictions_expire_and_never_promote_a_pause(self):
        predictor = api.ListenerCue()
        with patch.object(api, "monotonic", return_value=10):
            for stamp, quiet, expected in ((9.5, 0, False), (9.9, 2, False), (9.95, 0, True)):
                predictor.last = stamp
                pause = {"quiet": quiet, "complete": None}
                predictor.read(pause)
                self.assertEqual(bool(pause.get("listener")), expected)
                self.assertIsNone(pause["complete"])
                self.assertEqual(predictor.last, 0)

    async def test_bad_model_is_reported_and_does_not_stop_recognition(self):
        engine = api.Nemotron()
        engine.started = True
        engine.predictor = api.ListenerCue()
        engine.detector = Mock()
        engine.detector.feed.return_value = {"quiet": 0, "complete": None}
        engine.decode = AsyncMock(return_value="words")
        with patch.object(api, "listener_model", side_effect=ValueError):
            self.assertEqual(await engine.feed(bytes(5120), False), "words")
            if engine.predictor.worker:
                await asyncio.gather(engine.predictor.worker, return_exceptions=True)
            engine.predictor.read(engine.pause)
        self.assertTrue(engine.pause["listener_unavailable"])
        self.assertEqual(await engine.feed(b"", True), "words")

    async def test_overrun_skips_stale_cue_but_next_packet_can_recover(self):
        predictor = api.ListenerCue()
        blocked = asyncio.get_running_loop().create_future()
        predictor.worker = blocked
        predictor.sent = api.monotonic()
        predictor.submit(bytes(5120))
        self.assertFalse(predictor.failed)
        blocked.set_result(0)
        pause = {"quiet": 0}
        predictor.read(pause)
        self.assertNotIn("listener", pause)
        with patch.object(predictor, "feed", return_value=0):
            predictor.submit(bytes(5120))
            await predictor.worker
            predictor.read(pause)
            self.assertTrue(pause.get("listener"))

    def test_sustained_prediction_needs_a_long_turn_and_future_speech(self):
        cue = api.ListenerCue()
        with patch.object(cue, 'step', return_value=(.38, .96)):
            self.assertIsNone(cue.feed(bytes(1280 * 60)))
        with patch.object(cue, 'step', return_value=(.42, .8)):
            self.assertIsNone(cue.feed(bytes(1280 * 20)))
        with patch.object(cue, 'step', return_value=(.38, .96)):
            self.assertIsNone(cue.feed(bytes(1280 * 2)))
            self.assertEqual(cue.feed(bytes(1280)), 0)

    def test_long_turn_needs_five_contiguous_soft_predictions(self):
        cue = api.ListenerCue()
        with patch.object(cue, "step", return_value=(.30, .96)):
            self.assertIsNone(cue.feed(bytes(1280 * 124)))
        with patch.object(cue, "step", return_value=(.32, .91)):
            self.assertIsNone(cue.feed(bytes(1280)))
        with patch.object(cue, "step", return_value=(.30, .96)):
            self.assertIsNone(cue.feed(bytes(1280 * 4)))
            self.assertEqual(cue.feed(bytes(1280)), 0)

    async def test_realtime_alternates_only_cached_cues_after_cooldown(self):
        from dashboard import realtime_provider as rt
        engine = Mock(predictive=True, cue_pcm=b"first", alt_cue_pcm=b"second")
        session = rt.Session(None, engine)
        session.begin = AsyncMock()
        result = {"quiet": 0}
        await session.backchannel(result)
        session.begin.assert_awaited_once_with("Hmm.", None, b"first")
        session.fresh()
        await session.backchannel(result)
        self.assertEqual(session.begin.await_count, 1)
        session.next_cue = 0
        await session.backchannel(result)
        session.begin.assert_awaited_with("Mm-hmm.", None, b"second")
        self.assertEqual(session.history, [])

    def test_long_sustained_score_tolerates_a_dip_but_never_a_future_speech_gap(self):
        for dip, expected in [((.24, .96), 0), ((.24, .86), None), ((.05, .99), None)]:
            cue = api.ListenerCue()
            scores = [(.1, .96)]*120 + [(.30, .95)]*2 + [dip] + [(.31, .95)]*2
            with patch.object(cue, "step", side_effect=scores):
                self.assertEqual(cue.feed(bytes(1280 * 125)), expected)

    def test_long_opportunity_keeps_the_probability_floor_and_future_gate(self):
        for value, future, expected in [(.26, .95, 0), (.24, .95, None), (.26, .91, None)]:
            cue = api.ListenerCue()
            with patch.object(cue, 'step', return_value=(value, future)):
                self.assertIsNone(cue.feed(bytes(1280 * 124)))
                self.assertEqual(cue.feed(bytes(1280)), expected)

    def test_prediction_is_revoked_when_future_speech_falls_before_packet_end(self):
        cue = api.ListenerCue()
        with patch.object(cue, 'step', side_effect=[(.49, .95), (.51, .96), (.49, .5)]):
            self.assertIsNone(cue.feed(bytes(1280 * 3)))

    def test_fresh_listener_passages_do_not_reuse_calibration_lines(self):
        from experiments import cue_replay as probe

        self.assertEqual(len(set(probe.FRESH)), 6)
        self.assertTrue(set(probe.FRESH).isdisjoint(probe.HELD + probe.LONG))
        self.assertTrue(set(probe.CONTROLS).isdisjoint(probe.SHORT))

    def test_verified_listener_aligns_only_the_first_clean_prefix(self):
        speech = b'\x00\x10' * 5120
        for ms in (192, 224, 256, 320, 360, 440, 480):
            cue = api.ListenerCue()
            data = bytes(32 * ms) + speech
            with patch.object(cue, 'step', return_value=(0., 0.)) as step:
                cue.feed(data)
                cue.feed(data)
                rendered = b''.join(call.args[0] for call in step.call_args_list) + cue.tail
            self.assertEqual(rendered, bytes(10240) + speech + data)

    def test_listener_keeps_ambiguous_noise_and_real_prefix_samples(self):
        speech = b'\x00\x10' * 5120
        for data in (speech, bytes(10240), b'\x28\0' * 3584 + speech,
                     b'\x01\0' + bytes(14078) + speech,
                     bytes(7168) + speech[:256] + bytes(1024) + speech):
            cue = api.ListenerCue()
            with patch.object(cue, 'step', return_value=(0., 0.)) as step:
                cue.feed(data)
                rendered = b''.join(call.args[0] for call in step.call_args_list) + cue.tail
            self.assertEqual(rendered, data)

    def test_listener_padding_does_not_age_the_prediction(self):
        cue = api.ListenerCue()
        with patch.object(cue, 'step', return_value=(.26, .98)):
            self.assertIsNone(cue.feed(bytes(7168) + b'\0\x10' * (79_600 - 3584)))
            self.assertIsNotNone(cue.feed(bytes(1600)))

    def test_listener_replay_preserves_audio_and_reports_real_time_after_lead_change(self):
        from experiments.cue_replay import replay_packets
        speech = b'\0\x10' * 16000
        data = bytes(10240) + speech
        for lead in (224, 320, 440):
            packets = list(replay_packets(data, lead))
            self.assertEqual(len(packets[0]), 25600)
            self.assertEqual(b''.join(packets), bytes(lead * 32) + speech)
            self.assertLessEqual(max(map(len, packets[1:])), 5120)
        with self.assertRaises(ValueError):
            list(replay_packets(speech, 224))
        self.assertEqual(len(next(replay_packets(data, None))), 5120)

    async def test_listener_alignment_is_private_to_verified_predictor(self):
        engine = api.Nemotron()
        engine.reference = [1]
        engine.predictor = api.ListenerCue()
        engine.detector = Mock()
        engine.detector.feed.return_value = {"quiet": 0, "complete": None}
        engine.decode = AsyncMock(return_value='hello')
        data = bytes(7168) + b'\0\x10' * 9600
        with patch.object(api, 'voiced_segment', return_value=data), \
                patch.object(api, 'voice_vector', return_value=[1]), \
                patch.object(api, 'matches', return_value=True), \
                patch.object(engine.predictor, 'step', return_value=(0., 0.)) as step:
            await engine.feed(data, False)
            if engine.predictor.worker:
                await engine.predictor.worker
            engine.decode.assert_awaited_once_with(data, False)
            engine.detector.feed.assert_called_once_with(data)
            observed = b''.join(call.args[0] for call in step.call_args_list)
            self.assertEqual(observed + engine.predictor.tail, bytes(3072) + data)
        await engine.close()
