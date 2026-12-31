import io
import unittest
import wave
from types import SimpleNamespace
from unittest.mock import Mock

import numpy as np

from dashboard.heart_voice import render


class HeartTests(unittest.TestCase):
    def test_trim_outer_silence_but_keep_real_pause(self):
        model = Mock()
        signal = np.zeros(48000, dtype=np.float32)
        signal[10000:13000] = 0.25
        signal[29000:34000] = -0.2
        model.generate.return_value = SimpleNamespace(audio=signal, sample_rate=24000)
        with wave.open(io.BytesIO(render(model, "One. Two."))) as audio:
            self.assertEqual(audio.getframerate(), 24000)
            self.assertEqual(audio.getnchannels(), 1)
            pcm = np.frombuffer(audio.readframes(audio.getnframes()), "<i2")
            self.assertLess(len(pcm), 28000)
            self.assertEqual(np.argmax(pcm < 0) - np.argmax(pcm > 0), 19000)
        model.generate.assert_called_once_with("One. Two.", voice="af_heart",
                                               sample_rate=24000, speed=1.0)

    def test_empty_or_bad_audio_is_never_a_success(self):
        model = Mock()
        for pcm in ([], [0, 0], [0.4, np.nan]):
            model.generate.return_value = SimpleNamespace(audio=pcm, sample_rate=24000)
            with self.assertRaises(ValueError):
                render(model, "Hmm.")

    def test_worker_caps_unused_buffers_before_loading_weights(self):
        import sys
        from unittest.mock import patch
        from dashboard import heart_voice

        mlx, kokoro = Mock(), Mock()
        kokoro.KokoroTTS.from_pretrained.side_effect = lambda path: mlx.core.set_cache_limit.assert_called_once()
        with patch.dict(sys.modules, {'mlx': mlx, 'mlx.core': mlx.core, 'kokoro_mlx': kokoro}), \
                patch.object(sys, 'stdin', SimpleNamespace(buffer=[])):
            heart_voice.main()
        mlx.core.set_cache_limit.assert_called_once_with(512 * 1024**2)
