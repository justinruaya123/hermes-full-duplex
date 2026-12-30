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
            decode.assert_not_called()

    async def test_recognized_voice_can_interrupt_before_decode(self):
        engine = api.Nemotron()
        engine.reference = [1., 0.]
        with patch.object(api, 'voiced_segment', return_value=bytes(25600)), patch.object(
                api, 'voice_vector', return_value=[1., 0.]), patch.object(
                api, 'matches', return_value=True), patch.object(engine, 'decode') as decode:
            first = bytes(32000)
            await engine.feed(first, False)
            self.assertTrue(engine.started)
            decode.assert_not_called()
            await engine.feed(b'xx', True)
            decode.assert_awaited_once_with(first + b'xx', True)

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
            decode.assert_not_called()
