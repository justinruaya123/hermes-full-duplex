"""Parallel, enrollment-bound speech separation. No profile data or network."""
import asyncio
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch

from dashboard import plugin_api as api


class IsolationTests(unittest.IsolatedAsyncioTestCase):

    async def test_isolated_retry_needs_raw_support_strong_gain_and_no_playback(self):
        for raw, clean, playing, accepted in [
            (.35, .55, False, True), (.31, .51, False, True), (.15, .70, False, False),
            (.36, .49, False, False), (.48, .51, False, False),
            (.35, .55, True, False),
        ]:
            with self.subTest(raw=raw, clean=clean, playing=playing):
                engine = api.Nemotron()
                engine.reference = api.VoiceReference([1., 0.], [.3] * 256)
                engine.rejected = True
                engine.playback = playing
                engine.isolator = lambda pcm, end: b'y' * len(pcm)
                engine.decode = AsyncMock(return_value='hello')
                engine.isolated_prefix.extend(b'z' * 10240)
                engine.pending.extend(b'r' * 10240)
                def vector(pcm):
                    score = clean if len(pcm) == 40960 and pcm.endswith(b'y') else raw
                    return [score, (1-score**2)**.5]
                with patch.object(api, 'voice_vector', vector), \
                        patch.object(api, 'matches', lambda r, v, threshold=.42: v[0] >= threshold), \
                        patch.object(api, 'voiced_segment', lambda pcm, n: pcm), \
                        patch.object(api, 'speech_window', lambda *args: (args[0], False)):
                    await engine.feed(b'x' * 30720, False)
                self.assertEqual(engine.started, accepted)
                self.assertEqual(engine.rejected, not accepted)
                if accepted:
                    engine.decode.assert_awaited_once_with(b'y' * 30720, False)
                    self.assertFalse(engine.pending or engine.isolated_prefix)
                else:
                    engine.decode.assert_not_awaited()
                await engine.close()

    async def test_isolated_playback_match_can_only_lower_gain_once(self):
        for raw, clean, expected in [(.35, .55, 1), (.19, .8, 0), (.45, .51, 0)]:
            with self.subTest(raw=raw, clean=clean):
                engine = api.Nemotron()
                engine.reference = [1.]
                engine.rejected = engine.playback = True
                engine.on_duck = AsyncMock()
                engine.isolator = lambda pcm, end: b'y' * len(pcm)
                engine.decode = AsyncMock()
                with (patch.object(api, 'speech_window', lambda pcm, *_: (pcm, False)),
                      patch.object(api, 'voiced_segment', lambda pcm, n: pcm),
                      patch.object(api, 'matches', lambda r, v, threshold: v[0] >= threshold),
                      patch.object(api, 'voice_vector', lambda pcm: [clean if pcm.endswith(b'y') else raw])):
                    for end in (False, False, True):
                        self.assertFalse(await engine.feed(b'x' * 24576, end))
                self.assertEqual(engine.on_duck.await_count, expected)
                self.assertFalse(engine.started)
                self.assertTrue(engine.rejected)
                engine.decode.assert_not_awaited()
                await engine.close()

    async def test_raw_admission_runs_in_parallel_and_only_clean_audio_is_decoded(self):
        from threading import Event

        entered = Event()
        gated = Event()
        original, clean = b'\x01\x00' * 8000, b'\x02\x00' * 8000

        def separate(pcm, end):
            self.assertEqual(pcm, original)
            entered.set()
            self.assertTrue(gated.wait(1))
            return clean

        def detect(pcm, required):
            self.assertEqual(pcm, original)
            gated.set()
            self.assertTrue(entered.wait(1))
            return pcm

        engine = api.Nemotron()
        engine.reference = [1.]
        engine.isolator = separate
        engine.decode = AsyncMock(return_value="hello")
        with patch.object(api, 'voiced_segment', detect), patch.object(api, 'voice_vector',
                return_value=[1.]), patch.object(api, 'matches', return_value=True):
            self.assertEqual(await engine.feed(original, False), "hello")
        engine.decode.assert_awaited_once_with(clean, False)
        await engine.close()

    async def test_profile_storage_keeps_both_templates_or_neither(self):
        with tempfile.TemporaryDirectory() as root, patch.object(api, 'owner', return_value=Path(root)):
            api.save_voice([1.] + [0.] * 511, isolation=[.25] * 256)
            self.assertEqual(api.load_voice().isolation, [.25] * 256)
            self.assertEqual(api.voice_path().stat().st_mode & 0o777, 0o600)
            api.delete_voice(api.Profile(profile='default'))
            self.assertIsNone(api.load_voice())

    async def test_disable_keeps_cam_only_and_failed_enrollment_preserves_original(self):
        import base64
        with tempfile.TemporaryDirectory() as root, patch.object(api, 'owner', return_value=Path(root)):
            api.save_voice([1.] + [0.] * 511, isolation=[.25] * 256)
            before = api.voice_path().read_bytes()
            with patch.object(api, 'SPEAKER_MODEL', api.voice_path()), self.assertRaises(api.HTTPException):
                api.enroll_voice(api.Enrollment(profile='default', isolate=True,
                                 samples=[base64.b64encode(bytes(128)).decode()] * 4))
            self.assertEqual(before, api.voice_path().read_bytes())
            api.disable_isolation(api.Profile(profile='default'))
            self.assertIsNone(api.load_voice().isolation)
            self.assertEqual(api.load_voice()[0], 1.)

    async def test_missing_or_damaged_filter_never_decodes_raw(self):
        engine = api.Nemotron()
        with patch.object(api, 'load_voice', return_value=api.VoiceReference([1.], [.2] * 256)), \
                patch.object(api, 'SPEAKER_MODEL', Path(__file__)), \
                patch.object(api, 'nemotron_ready', return_value=True), \
                patch.object(api.isolation, 'Isolator', side_effect=OSError):
            with self.assertRaises(api.HTTPException) as exc:
                await engine.open()
            self.assertEqual(exc.exception.status_code, 503)

    async def test_mismatch_restarts_separation_from_verified_window_only(self):
        from unittest.mock import Mock
        engine = api.Nemotron()
        engine.reference = api.VoiceReference([1.], [.3] * 256)
        engine.isolator = lambda pcm, end: b'x' * len(pcm)
        engine.decode = AsyncMock(return_value='hello')
        fresh = Mock(return_value=b'clean')
        with patch.object(api, 'voiced_segment', side_effect=[b'wrong', b'right']), \
                patch.object(api, 'voice_vector', return_value=[1.]), \
                patch.object(api, 'matches', side_effect=[False, True]), \
                patch.object(api.isolation, 'Isolator', return_value=fresh):
            self.assertIsNone(await engine.feed(b'wrong!', False))
            engine.decode.assert_not_awaited()
            await engine.feed(b'right!', False)
            fresh.assert_called_once_with(b'right', False)
            engine.decode.assert_awaited_once_with(b'clean', False)
        await engine.close()
        self.assertFalse(engine.isolated_prefix)
        self.assertIsNone(engine.isolator)

    async def test_enrollment_checks_four_clips_before_deriving_only_three(self):
        import base64
        clips = [bytes([n, 0]) * 16000 for n in (1, 2, 3, 4)]
        req = api.Enrollment(profile='default', isolate=True,
                             samples=[base64.b64encode(x).decode() for x in clips])
        with tempfile.TemporaryDirectory() as folder, patch.object(api, 'owner', return_value=Path(folder)), \
                patch.object(api, 'SPEAKER_MODEL', Path(__file__)), \
                patch.object(api, 'voiced_segment', side_effect=lambda pcm, n: pcm), \
                patch.object(api, 'voice_vector', return_value=[1.] * 512), \
                patch.object(api, 'matches', return_value=True), \
                patch.object(api.isolation, 'enroll', return_value=[.1] * 256) as encode:
            self.assertTrue(api.enroll_voice(req)['isolated'])
            encode.assert_called_once_with(clips[:3])
            self.assertEqual(api.load_voice().isolation, [.1] * 256)
            with patch.object(api, 'matches', return_value=False), self.assertRaises(api.HTTPException):
                api.enroll_voice(req)
            encode.assert_called_once()

    async def test_cancelled_separation_cannot_publish(self):
        from threading import Event
        release = Event()
        engine = api.Nemotron()
        engine.reference = [1.]
        engine.started = True
        engine.isolator = lambda pcm, end: release.wait(1) and pcm
        engine.decode = AsyncMock()
        task = asyncio.create_task(engine.feed(bytes(2048), False))
        await asyncio.sleep(0)
        task.cancel()
        release.set()
        with self.assertRaises(asyncio.CancelledError):
            await task
        await engine.close()
        engine.decode.assert_not_awaited()


class PacketTests(unittest.TestCase):
    def test_odd_frame_boundaries_preserve_pcm_and_flush_once(self):
        import numpy as np

        class Delay:
            delay = hop = 160
            emb = np.zeros((1, 256))

            def __init__(self):
                self.pending = np.zeros(self.delay)

            def push(self, audio):
                self.pending = np.concatenate((self.pending, audio))
                take = (len(self.pending) - self.delay) // self.hop * self.hop
                out, self.pending = self.pending[:take], self.pending[take:]
                return out

        with patch.object(api.isolation, 'stream', Delay):
            isolate = api.isolation.Isolator([.1] * 256)
            samples = [np.arange(n, dtype='<i2').tobytes() for n in (1, 512, 2048, 19, 641, 33)]
            out = [isolate(s, False) for s in samples]
            self.assertEqual(list(map(len, out)), list(map(len, samples)))
            self.assertEqual(b''.join(out) + isolate(b'', True),
                             bytes(2 * isolate.delay) + b''.join(samples))

    def test_gateway_import_by_filename_does_not_depend_on_working_directory(self):
        from importlib.util import module_from_spec, spec_from_file_location

        spec = spec_from_file_location('hermes_dashboard_duplex', api.__file__)
        module = module_from_spec(spec)
        spec.loader.exec_module(module)
        self.assertEqual(module.isolation.FILES, api.isolation.FILES)

    def test_corrupt_onnx_and_invalid_embeddings_fail_before_start(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder / 'onnx_stream.py').write_text('raise AssertionError("must not execute")')
            with self.assertRaisesRegex(ValueError, 'Wrong Scicom revision'):
                api.isolation.runtime(folder)
        for value in ([], [0.] * 256, [float("nan")] * 256, [1.] * 255):
            with self.assertRaises(ValueError):
                api.isolation.validate(value)

    def test_only_clean_timing_can_use_the_original_signal(self):
        import numpy as np
        timing = api.isolation.PauseSignal(delay=2)
        original = np.arange(1000, 1500, dtype='<i2').tobytes()
        delayed = bytes(4) + original[:-4]
        self.assertEqual(timing.select(original, delayed), original)
        # A suppressed voice locks the detector to filtered audio for the rest of the turn.
        self.assertEqual(timing.select(original, bytes(len(original))), bytes(len(original)))
        self.assertEqual(timing.select(original, delayed), delayed)

    def test_validated_installer_is_idempotent_and_rejects_changed_content(self):
        import hashlib
        import io
        from unittest.mock import Mock

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / 'model'
            download = Mock(side_effect=lambda url, timeout: io.BytesIO(b'fixture'))
            with patch.object(api.isolation, 'ROOT', root), patch.object(api.isolation, 'FILES',
                    {'step.onnx': hashlib.sha256(b'fixture').hexdigest()}), \
                    patch('urllib.request.urlopen', download):
                api.isolation.install()
                api.isolation.install()
                download.assert_called_once()
                (root / 'step.onnx').write_bytes(b'corrupt')
                with self.assertRaises(ValueError):
                    api.isolation.install()


class PauseTests(unittest.IsolatedAsyncioTestCase):
    async def test_original_timing_never_substitutes_for_nemotron_audio(self):
        from unittest.mock import Mock
        engine = api.Nemotron()
        engine.started = True
        engine.reference = [1.]
        engine.isolator = lambda pcm, end: b'\x01\x00' * (len(pcm)//2)
        engine.pause_signal = Mock()
        raw = b'\x01\x20' * 800
        engine.pause_signal.select.return_value = raw
        engine.detector = Mock()
        engine.detector.feed.return_value = {'quiet': 10, 'complete': True}
        engine.detector.deadline.return_value = 10
        engine.detector.complete = True
        engine.decode = AsyncMock(return_value='an answer here')
        await engine.feed(raw, False)
        engine.decode.assert_awaited_once_with(b'\x01\x00' * 800, False)
        engine.detector.feed.assert_called_once_with(raw)
        self.assertEqual(engine.pause['target'], 14)
        await engine.close()
