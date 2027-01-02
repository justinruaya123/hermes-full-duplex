import base64
import unittest
from unittest.mock import AsyncMock, patch

from fastapi import HTTPException
from dashboard import plugin_api as api


class StreamingTests(unittest.IsolatedAsyncioTestCase):
    async def test_no_worker_no_other_recognizer(self):
        with patch.object(api, "nemotron_ready", return_value=False):
            with self.assertRaises(HTTPException) as error:
                await api.start(api.Start(asr="nemotron"))
            self.assertEqual(error.exception.status_code, 409)
            self.assertFalse(api.turns)

    async def test_intermediate_words_are_separate_from_final_text(self):
        stream = AsyncMock()
        stream.feed.side_effect = ['in the back', 'in the background, compare']
        with patch.object(api, 'Nemotron', return_value=stream):
            key = (await api.start(api.Start(asr='nemotron')))['id']
            packet = api.Packet(id=key, sequence=0, audio=base64.b64encode(bytes(1024)).decode())
            self.assertEqual(await api.chunk(packet), {'partial':'in the back'})
            packet.end = True
            packet.sequence = 1
            self.assertEqual(await api.chunk(packet), {'text':'in the background, compare'})
            stream.close.assert_awaited_once()
            self.assertFalse(api.turns)

    async def test_noise_does_not_reach_decoder(self):
        stream = api.Nemotron()
        with patch.object(api, 'speech_present', return_value=False), patch.object(
                stream, 'decode', new_callable=AsyncMock) as decode:
            self.assertFalse(await stream.feed(bytes(16000),False))
            self.assertFalse(await stream.feed(bytes(16000),True))
            decode.assert_not_called()
            await stream.close()

    async def test_cancel_discards_unfinished_decoder_and_its_audio(self):
        stream = api.Nemotron()
        process = unittest.mock.Mock(returncode=None, wait=AsyncMock())
        stream.process = process
        stream.pending.extend(b"pcm")
        await stream.close()
        process.kill.assert_called_once()
        process.wait.assert_awaited_once()
        self.assertIsNone(stream.process)
        self.assertFalse(stream.pending)
        self.assertIsNot(api.Nemotron.idle, process)

    async def test_prewarm_loads_one_idle_worker_without_audio_or_an_open_turn(self):
        import asyncio

        proc = unittest.mock.Mock(returncode=None)
        with patch.object(api.Nemotron, "idle", None), patch.object(
            api, "nemotron_ready", return_value=True
        ), patch.object(api.asyncio, "create_subprocess_exec", return_value=proc) as spawn:
            await asyncio.gather(api.warm(), api.warm())
            spawn.assert_awaited_once()
            proc.stdin.write.assert_not_called()
            self.assertFalse(api.turns)
            self.assertIs(api.Nemotron.idle, proc)
            proc.stdout.readline = AsyncMock(return_value=b'"shorter"\n')
            proc.stdin.drain = AsyncMock()
            self.assertEqual(await api.Nemotron().decode(bytes(1024), True), "shorter")
            spawn.assert_awaited_once()

    async def test_idle_timer_only_counts_time_between_packets(self):
        stream = AsyncMock()

        async def slow_decode(data, end):
            self.assertTrue(turn.timer.cancelled(), "in-flight audio is not idle")
            return "hello"

        stream.feed.side_effect = slow_decode
        with patch.object(api, "Nemotron", return_value=stream):
            key = (await api.start(api.Start(asr="nemotron")))["id"]
            turn = api.lookup(key)
            packet = api.Packet(id=key, sequence=0, audio="AAA=")
            self.assertEqual(await api.chunk(packet), {"partial": "hello"})
            self.assertFalse(turn.timer.cancelled())
            await api.cancel(packet)
            self.assertTrue(turn.timer.cancelled())
            stream.close.assert_awaited_once()

    async def test_cancel_reuses_only_a_confirmed_empty_decoder(self):
        import struct

        proc = unittest.mock.Mock(returncode=None, wait=AsyncMock())
        proc.stdin.drain = AsyncMock()
        proc.stdout.readline = AsyncMock(side_effect=[b'"old"\n', b'null\n', b'"new"\n'])
        with patch.object(api.Nemotron, 'idle', proc):
            first = api.Nemotron()
            self.assertEqual(await first.decode(bytes(128), False), 'old')
            await first.close()
            self.assertIs(api.Nemotron.idle, proc)
            proc.stdin.write.assert_called_with(struct.pack('>I?', 0, False))
            self.assertEqual(await api.Nemotron().decode(bytes(128), True), 'new')
            proc.kill.assert_not_called()

    async def test_bad_reset_ack_disposes_worker(self):
        proc = unittest.mock.Mock(returncode=None, wait=AsyncMock())
        proc.stdin.drain = AsyncMock()
        proc.stdout.readline = AsyncMock(side_effect=[b'"unfinished"\n', b'"stale text"\n'])
        with patch.object(api.Nemotron, 'idle', proc):
            stream = api.Nemotron()
            await stream.decode(bytes(128), False)
            await stream.close()
            self.assertIsNone(api.Nemotron.idle)
            proc.kill.assert_called_once()

    async def test_decoder_time_excludes_queue_and_only_accompanies_final_text(self):
        proc = unittest.mock.Mock(returncode=None, wait=AsyncMock())
        proc.stdin.drain = AsyncMock()
        proc.stdout.readline = AsyncMock(side_effect=[b'"hello"\n', b'"hello there"\n'])
        with patch.object(api.Nemotron, 'idle', proc), patch.object(api.Nemotron,'open',AsyncMock()):
            key = (await api.start(api.Start(asr='nemotron')))['id']
            api.lookup(key).engine.started = True
            first = api.Packet(id=key, sequence=0, audio='')
            self.assertEqual(await api.feed_packet(first, bytes(512)), {'partial':'hello'})
            last = api.Packet(id=key, sequence=1, audio='', end=True)
            result = await api.feed_packet(last, bytes(512))
            self.assertEqual(result['text'], 'hello there')
            self.assertGreaterEqual(result['decode_ms'], 0)

    async def test_warmup_and_first_packet_share_one_load_and_retry_failures(self):
        import asyncio
        import threading

        entered, release = threading.Event(), threading.Event()
        calls = []

        @api.load_once
        def model():
            calls.append(None)
            if len(calls) == 1:
                raise ValueError("not ready")
            entered.set()
            release.wait(2)
            return object()

        with self.assertRaises(ValueError):
            model()
        warm = asyncio.create_task(asyncio.to_thread(model))
        self.assertTrue(await asyncio.to_thread(entered.wait, 1))
        stream = asyncio.create_task(asyncio.to_thread(model))
        await asyncio.sleep(0)
        release.set()
        self.assertIs(await warm, await stream)
        self.assertEqual(len(calls), 2)

    def test_decode_window_adapts_only_to_measured_processing_time(self):
        from dashboard.nemotron_worker import next_context

        self.assertEqual(next_context(3, 16000, 0.62), 3)
        self.assertEqual(next_context(3, 3200, 0.50), 3)
        self.assertEqual(next_context(3, 32000, 2.2), 13)
        self.assertEqual(next_context(13, 32000, 1.2), 13)
        self.assertEqual(next_context(13, 32000, 0.35), 3)

    async def test_overdue_packet_skips_private_flush_but_resumption_retracts(self):
        from types import SimpleNamespace
        from unittest.mock import Mock

        proc = SimpleNamespace(stdin=Mock(drain=AsyncMock()),
                               stdout=Mock(readline=AsyncMock(return_value=b'"Can you hear me?"')))
        engine = SimpleNamespace(pause={"quiet": 4}, detector=SimpleNamespace(resuming=False),
                                 provisional=None, snapshots=0, process=proc, decode_ms=850)
        await api.Nemotron.snapshot(engine, bytes(5120), "Can you")
        proc.stdin.write.assert_not_called()
        engine.decode_ms = 50
        await api.Nemotron.snapshot(engine, bytes(5120), "Can you")
        self.assertEqual(engine.provisional, "Can you hear me?")
        engine.decode_ms = 850
        engine.detector.resuming = True
        await api.Nemotron.snapshot(engine, bytes(5120), "Can you")
        self.assertIsNone(engine.provisional)
        self.assertEqual(engine.snapshots, 1)

    def test_one_stalled_packet_keeps_the_short_window(self):
        self.check_decode_windows([0, 1.8, 2, 2.03], [3, 3, 3])

    def test_slow_turn_changes_only_the_next_stream_and_preserves_all_samples(self):
        self.check_decode_windows([0, .85, 1, 1.9], [3, 13, 3])

    def check_decode_windows(self, first, expected):
        import numpy  # Load the extension before temporarily patching sys.modules.
        import io
        import struct
        import sys
        from types import SimpleNamespace
        from dashboard import nemotron_worker as worker

        windows, sizes = [], []

        def stream(language, att_context_size):
            windows.append(att_context_size)
            sizes.append([])
            def feed(pcm):
                self.assertEqual(pcm.dtype, numpy.float32)
                sizes[-1].append(len(pcm))

            return SimpleNamespace(feed=feed,
                                   finalize=lambda: None,
                                   result=lambda: SimpleNamespace(text="ok"))

        runtime = SimpleNamespace(stream_session=stream)
        speech = SimpleNamespace(asr=SimpleNamespace(load=lambda _: runtime))

        def packet(end):
            return struct.pack(">I?", 16384, end) + bytes(16384)

        pcm = io.BytesIO((packet(False) + packet(True)) * 3)
        from unittest.mock import Mock
        mlx = Mock()
        with patch.dict(sys.modules, {"mlx_speech": speech, "mlx": mlx, "mlx.core": mlx.core}), \
                patch.object(sys, "argv", ["worker", __file__]), \
                patch.object(sys, "stdin", SimpleNamespace(buffer=pcm)), \
                patch.object(sys, "stdout", io.StringIO()), \
                patch.object(worker.select, "select", return_value=([pcm], [], [])), \
                patch.object(worker, "monotonic", side_effect=[
                    *first, 3, 3.05, 4, 4.06, 5, 5.1, 6, 6.1
                ]):
            worker.main()
        mlx.core.set_cache_limit.assert_called_once_with(96 * 1024**2)
        self.assertEqual(windows, [(56, n) for n in expected])
        self.assertEqual(sizes, [[8192, 8192]] * 3)
