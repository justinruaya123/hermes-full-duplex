import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from dashboard import plugin_api as api


class VoiceIdTests(unittest.TestCase):
    @patch.object(api, "matches", side_effect=lambda a, b: a == b)
    def test_confirmation_must_match_all_three_samples(self, _match):
        a, b = [1., 0.], [0., 1.]
        with self.assertRaises(ValueError):
            api.voice_reference([a, a, a, b])
        with self.assertRaises(ValueError):
            api.voice_reference([a, b, a, a])
        self.assertEqual(list(api.voice_reference([a] * 4)), a)

    def test_template_is_private_profile_scoped_and_deletable(self):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root)
            with patch.object(api, 'owner', return_value=path):
                api.save_voice([1.] + [0.] * 511)
                self.assertEqual(api.voice_path().stat().st_mode & 0o777, 0o600)
                self.assertEqual(api.load_voice()[0], 1.)
                with patch.object(api, 'owner', return_value=path/'profiles'/'other'):
                    self.assertIsNone(api.load_voice())
                api.delete_voice(api.Profile(profile='default'))
                self.assertIsNone(api.load_voice())


class SpeakerGate(unittest.IsolatedAsyncioTestCase):
    async def test_wrong_voice_cannot_decode_or_interrupt(self):
        engine = api.Nemotron()
        engine.reference = [1., 0.]
        with patch.object(api, 'voiced_segment', return_value=bytes(25600)), patch.object(
                api, 'voice_vector', return_value=[0., 1.]), patch.object(
                api, 'matches', return_value=False), patch.object(engine, 'decode') as decode:
            self.assertFalse(await engine.feed(bytes(32000), True))
            self.assertFalse(engine.started)
            self.assertTrue(engine.rejected)
            decode.assert_not_called()

    async def test_recognized_voice_decodes_verified_prefix_once(self):
        engine = api.Nemotron()
        engine.reference = [1., 0.]
        with patch.object(api, 'voiced_segment', return_value=bytes(25600)), patch.object(
                api, 'voice_vector', return_value=[1., 0.]), patch.object(
                api, 'matches', return_value=True), patch.object(engine, 'decode') as decode:
            first = bytes(32000)
            await engine.feed(first, False)
            self.assertTrue(engine.started)
            decode.assert_awaited_once_with(first, False)
            await engine.feed(b'xx', True)
            self.assertEqual(decode.await_count, 2)
            decode.assert_awaited_with(b'xx', True)

    async def test_incompatible_reference_cannot_pass_as_current(self):
        with tempfile.TemporaryDirectory() as d, patch.object(api, 'owner', return_value=Path(d)):
            api.voice_path().write_text('[1, 0]')
            self.assertTrue(api.needs_enrollment())
            with self.assertRaises(api.HTTPException) as exc:
                await api.Nemotron().open()
            self.assertEqual(exc.exception.status_code, 409)

    async def test_no_speech_never_calls_speaker_model(self):
        engine = api.Nemotron()
        engine.reference = [1., 0.]
        with patch.object(api, 'voiced_segment', return_value=b''), patch.object(
                api, 'voice_vector') as extract, patch.object(engine, 'decode') as decode:
            self.assertEqual(await engine.feed(bytes(32000), True), '')
            self.assertFalse(engine.rejected)
            extract.assert_not_called()
            decode.assert_not_called()

    async def test_short_speech_is_checked_before_discarding(self):
        engine = api.Nemotron()
        engine.reference = [1., 0.]
        def segment(data, frames):
            return data if frames <= 12 else b''
        with patch.object(api, 'voiced_segment', side_effect=segment), patch.object(
                api, 'voice_vector', return_value=[1., 0.]), patch.object(
                api, 'matches', return_value=True), patch.object(engine, 'decode') as decode:
            await engine.feed(bytes(20480), False)
            self.assertTrue(engine.started)
            decode.assert_awaited_once_with(bytes(20480), False)

    async def test_matched_speech_reaches_decoder_in_the_same_packet(self):
        engine = api.Nemotron()
        engine.reference = [1., 0.]
        with patch.object(api, 'voiced_segment', return_value=bytes(20480)), patch.object(
                api, 'voice_vector', return_value=[1., 0.]), patch.object(
                api, 'matches', return_value=True), patch.object(engine, 'decode', return_value="Wait") as decode:
            self.assertEqual(await engine.feed(bytes(20480), False), "Wait")
            decode.assert_awaited_once_with(bytes(20480), False)

    async def test_missing_enrollment_cannot_silently_disable_identity_check(self):
        with patch.object(api, 'load_voice', return_value=None), patch.object(
                api, 'nemotron_ready', return_value=True):
            with self.assertRaises(api.HTTPException):
                await api.start(api.Start(asr='nemotron', require_voice=True))

    async def test_short_verified_stop_can_only_silence_playback(self):
        import numpy as np

        for text, expected in [('Stop.', 'Stop.'), ('Stop task.', ''), ('Send it.', '')]:
            engine = api.Nemotron()
            engine.playback = True
            engine.reference = [1., 0.]
            scores = np.r_[np.zeros(6), np.ones(8), np.zeros(6)]
            with patch.object(api, 'speech_scores', return_value=scores), patch.object(
                    api, 'voice_vector', return_value=[1., 0.]) as vector, patch.object(
                    api, 'matches', return_value=True) as match, patch.object(
                    engine, 'decode', return_value=text) as decode:
                self.assertIsNone(await engine.feed(bytes(20 * 1024), False))
                self.assertTrue(engine.short_stop)
                self.assertFalse(engine.started)
                decode.assert_not_called()
                self.assertEqual(await engine.feed(bytes(1024), True), expected)
                vector.assert_called_once_with(bytes(18 * 1024))
                match.assert_called_once_with(engine.reference, [1., 0.], 0.5)

    async def test_short_stop_rejects_taps_other_speakers_and_ordinary_listening(self):
        import numpy as np

        for active, playback, accepted in [(2, True, True), (8, False, True), (8, True, False)]:
            engine = api.Nemotron()
            engine.playback = playback
            engine.reference = [1., 0.]
            scores = np.r_[np.zeros(6), np.ones(active), np.zeros(6)]
            with patch.object(api, 'speech_scores', return_value=scores), patch.object(
                    api, 'voice_vector', return_value=[1., 0.]), patch.object(
                    api, 'matches', return_value=accepted), patch.object(engine, 'decode') as decode:
                self.assertEqual(await engine.feed(bytes(20 * 1024), True), '')
                decode.assert_not_called()

class RoomSpeech(unittest.IsolatedAsyncioTestCase):
    async def test_a_sustained_other_speaker_cannot_finish_the_owners_request(self):
        engine = api.Nemotron()
        engine.reference = [1., 0.]
        with patch.object(api, 'voiced_segment', side_effect=lambda pcm, _: pcm), patch.object(
                api, 'voice_vector', return_value=engine.reference), patch.object(
                api, 'matches', side_effect=[True, False, False]), patch.object(
                engine, 'decode', return_value='Stop task.') as decode:
            self.assertTrue(await engine.feed(bytes(20480), False))
            self.assertTrue(await engine.feed(bytes(30720), False))
            self.assertFalse(await engine.feed(bytes(30720), False))
            self.assertTrue(engine.rejected)
            self.assertFalse(await engine.feed(b'', True))
            self.assertEqual(decode.await_count, 2)

    async def test_recovery_does_not_decode_the_preceding_rejected_speaker(self):
        engine = api.Nemotron()
        engine.reference = [1., 0.]
        with patch.object(api, 'voiced_segment', side_effect=lambda pcm, _: pcm), patch.object(
                api, 'voice_vector', return_value=engine.reference), patch.object(
                api, 'matches', side_effect=[False, True]), patch.object(engine, 'decode') as decode:
            await engine.feed(b'x' * 30720, False)
            await engine.feed(b'y' * 30720, False)
            decode.assert_awaited_once_with(b'y' * 30720, False)

    async def test_a_single_weak_window_cannot_end_a_request(self):
        engine = api.Nemotron()
        engine.reference = [1., 0.]
        with patch.object(api, 'voiced_segment', side_effect=lambda pcm, _: pcm), patch.object(
                api, 'voice_vector', return_value=engine.reference), patch.object(
                api, 'matches', side_effect=[True, False, True, False]), patch.object(
                engine, 'decode', return_value='Finish the guide.'):
            await engine.feed(bytes(20480), False)
            for _ in range(3):
                await engine.feed(bytes(30720), False)
            self.assertEqual(await engine.feed(b'', True), 'Finish the guide.')
            self.assertFalse(engine.rejected)

class ShortDecision(unittest.IsolatedAsyncioTestCase):
    async def test_only_bound_local_verified_decision_words_survive(self):
        import numpy as np
        for phrase, bound, matched, expected in [
            ("Yes.", True, True, "Yes."), ("No.", True, True, "No."),
            ("Yes.", False, True, ""), ("Yes.", True, False, ""),
            ("Open Brave", True, True, ""), ("Stop task", True, True, "")
        ]:
            engine = api.Nemotron()
            engine.reference = [1., 0.]
            engine.short_reply = bound
            scores = np.r_[np.zeros(6), np.ones(8), np.zeros(6)]
            with patch.object(api, "speech_scores", return_value=scores), patch.object(
                    api, "voice_vector", return_value=engine.reference), patch.object(
                    api, "matches", return_value=matched), patch.object(
                    engine, "decode", return_value=phrase) as decode:
                self.assertEqual(await engine.feed(bytes(20480), True), expected)
                if not bound or not matched:
                    decode.assert_not_called()

    async def test_weak_short_onset_can_recover_with_normal_owner_evidence(self):
        engine = api.Nemotron()
        engine.reference = [1., 0.]
        with patch.object(api, "voiced_segment", lambda pcm, _: pcm), patch.object(
                api, "voice_vector", side_effect=[[.36, .93], [.46, .89]]), patch.object(
                api, "matches", lambda r, v, threshold=.42: v[0] >= threshold), patch.object(
                engine, "decode", return_value="Open Brave"):
            self.assertFalse(await engine.feed(bytes(14336), False))
            self.assertEqual(await engine.feed(bytes(14336), False), "Open Brave")
