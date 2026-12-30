import asyncio
import base64
import struct
import unittest
from unittest.mock import AsyncMock, Mock, patch

from dashboard import plugin_api as api
from dashboard import realtime


def worker():
    proc = Mock(returncode=None)
    proc.wait = AsyncMock()
    proc.stdin.drain = AsyncMock()
    proc.stdout = asyncio.StreamReader()
    return proc


class LatencyTests(unittest.IsolatedAsyncioTestCase):
    async def test_speech_reuses_one_process_without_caching_text(self):
        voice = realtime.MacVoice()
        proc = worker()
        for pcm in [b"one", b"two"]:
            proc.stdout.feed_data(struct.pack(">I", len(pcm)) + pcm)
        with patch.object(asyncio, "create_subprocess_exec", return_value=proc) as spawn:
            data = await asyncio.gather(voice.render("hello"), voice.render("hello"))
            self.assertEqual([base64.b64decode(x.split(",")[1]) for x in data],
                             [b"one", b"two"])
            spawn.assert_awaited_once()
            self.assertEqual(proc.stdin.write.call_count, 2)
            await voice.close()
            proc.wait.assert_awaited_once()

    async def test_broken_speech_stream_fails_and_discards_process(self):
        for size in [0, 2**31, 300]:
            voice = realtime.MacVoice()
            proc = worker()
            proc.stdout.feed_data(struct.pack(">I", size))
            proc.stdout.feed_eof()
            with patch.object(asyncio, "create_subprocess_exec", return_value=proc):
                with self.assertRaises(api.HTTPException):
                    await voice.render("test")
            proc.wait.assert_awaited_once()
            self.assertIsNone(voice.process)

    async def test_cancelled_render_cannot_leak_into_next_utterance(self):
        voice = realtime.MacVoice()
        proc = worker()
        with patch.object(asyncio, "create_subprocess_exec", return_value=proc):
            task = asyncio.create_task(voice.render("discard"))
            await asyncio.sleep(0)
            task.cancel()
            with self.assertRaises(asyncio.CancelledError):
                await task
        proc.wait.assert_awaited_once()
        self.assertIsNone(voice.process)

    async def test_decoder_passes_raw_pcm_then_finalizes_without_audio(self):
        engine = api.Nemotron()
        proc = worker()
        proc.stdout.feed_data(b'"Hello"\n"Hello there"\n')
        engine.process = proc
        with patch.object(api.Nemotron, "idle", None):
            self.assertEqual(await engine.decode(b"\r\n\x00\xff", False), "Hello")
            self.assertEqual(await engine.decode(b"", True), "Hello there")
            self.assertIs(api.Nemotron.idle, proc)
            self.assertEqual([c.args[0] for c in proc.stdin.write.call_args_list],
                             [struct.pack(">I?", 4, False) + b"\r\n\x00\xff",
                              struct.pack(">I?", 0, True)])
