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
