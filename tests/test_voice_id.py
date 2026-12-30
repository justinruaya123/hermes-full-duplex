import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from dashboard import plugin_api as api


class VoiceIdTests(unittest.TestCase):
    def test_confirmation_must_match_all_three_samples(self):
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
                api.save_voice([1.] + [0.] * 255)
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
                api, 'voice_vector', return_value=[0., 1.]), patch.object(engine, 'decode') as decode:
            self.assertFalse(await engine.feed(bytes(32000), True))
            self.assertFalse(engine.started)
            decode.assert_not_called()

    async def test_recognized_voice_can_interrupt_before_decode(self):
        engine = api.Nemotron()
        engine.reference = [1., 0.]
        with patch.object(api, 'voiced_segment', return_value=bytes(25600)), patch.object(
                api, 'voice_vector', return_value=[1., 0.]), patch.object(engine, 'decode') as decode:
            first = bytes(32000)
            await engine.feed(first, False)
            self.assertTrue(engine.started)
            decode.assert_not_called()
            await engine.feed(b'xx', True)
            decode.assert_awaited_once_with(first + b'xx', True)
