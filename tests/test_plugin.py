import base64
import io
import json
import unittest
import wave
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import AsyncMock, patch
from urllib.parse import parse_qs, urlparse

from fastapi import HTTPException

from dashboard import plugin_api as api


class SpeechTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        # Provider selection must not depend on the developer's enrolled profile.
        home = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch.object(api, "owner", return_value=home))

    async def test_existing_voice_id_refuses_other_recognizers(self):
        api.voice_path().touch()
        with self.assertRaises(HTTPException) as error:
            await api.start(api.Start(asr="hermes"))
        self.assertEqual(error.exception.status_code, 409)
        self.assertFalse(api.turns)

    def test_terms_are_separate_and_multilingual(self):
        url = api.deepgram_url(["Hermes", "Live voice"])
        args = parse_qs(urlparse(url).query)
        self.assertEqual(args["keyterm"], ["Hermes", "Live voice"])
        self.assertEqual(args["language_hint"], ["en", "tl"])
        self.assertEqual(args["language"], ["multi"])
        self.assertNotIn("keyterm", api.deepgram_url([]))

    def test_partial_is_never_committed(self):
        stream = api.Deepgram([])
        for text, final in [("noise", False), ("Hello", True), ("you", False)]:
            stream.accept(
                {
                    "type": "Results",
                    "is_final": final,
                    "channel": {"alternatives": [{"transcript": text}]},
                }
            )
        self.assertEqual(stream.text, "Hello")

    def test_pcm_format(self):
        url = api.wav_url(bytes(640))
        with wave.open(io.BytesIO(base64.b64decode(url.split(",")[1]))) as audio:
            self.assertEqual(audio.getparams()[:4], (1, 2, 16000, 320))

    async def test_missing_local_never_opens_network(self):
        with (
            patch.object(api, "local_ready", return_value=False),
            patch.object(api.Deepgram, "open") as cloud,
        ):
            with self.assertRaises(HTTPException):
                await api.start(api.Start(asr="parakeet"))
            cloud.assert_not_called()

    async def test_reordered_or_cross_profile_packets_fail(self):
        turn = await api.start(api.Start(asr="hermes"))
        packet = api.Packet(id=turn["id"], sequence=1, audio="AAA=")
        with patch.object(api, "owner", return_value="other"):
            with self.assertRaises(HTTPException):
                await api.chunk(packet)
        with self.assertRaises(HTTPException):
            await api.chunk(packet)
        self.assertFalse(api.turns)

    async def test_only_accepted_final_reaches_ui(self):
        turn = await api.start(api.Start(asr="hermes"))
        transcribe = AsyncMock(return_value={"transcript": "hello"})
        with patch("hermes_cli.web_routers.audio.transcribe_audio_upload", transcribe):
            packet = api.Packet(id=turn["id"], sequence=0, audio="AAA=")
            self.assertEqual(await api.chunk(packet), {})
            transcribe.assert_not_called()
            packet.sequence = 1
            packet.end = True
            self.assertEqual(await api.chunk(packet), {"text": "hello"})
            self.assertFalse(api.turns)
            with self.assertRaises(HTTPException):
                await api.chunk(packet)
            transcribe.assert_awaited_once()

    async def test_no_key(self):
        with patch.object(api, "deepgram_key", return_value=""):
            with self.assertRaises(HTTPException):
                await api.start(api.Start(asr="deepgram"))
        self.assertFalse(api.turns)

    async def test_streaming_transport(self):
        from websockets.asyncio.server import serve

        received = []

        async def deepgram(socket):
            received.append(socket.request.headers["Authorization"])
            received.append(await socket.recv())
            for text, final in [("wrong", False), ("one", True), ("two", True)]:
                await socket.send(
                    json.dumps(
                        {
                            "type": "Results",
                            "is_final": final,
                            "channel": {"alternatives": [{"transcript": text}]},
                        }
                    )
                )
            received.append(await socket.recv())
            await socket.send(json.dumps({"type": "Metadata"}))

        async with serve(deepgram, "127.0.0.1", 0) as server:
            port = server.sockets[0].getsockname()[1]
            with (
                patch.object(api, "deepgram_key", return_value="fixture"),
                patch.object(api, "deepgram_url", return_value=f"ws://127.0.0.1:{port}"),
            ):
                turn = await api.start(api.Start(asr="deepgram"))
                packet = api.Packet(id=turn["id"], sequence=0, audio="AAA=", end=True)
                self.assertEqual(await api.chunk(packet), {"text": "one two"})
        self.assertEqual(received[:2], ["Token fixture", bytes(2)])
        self.assertEqual(json.loads(received[2]), {"type": "CloseStream"})
        self.assertFalse(api.turns)

    async def test_cancel_discards_turn(self):
        turn = await api.start(api.Start(asr="hermes"))
        packet = api.Packet(id=turn["id"], sequence=0, audio="")
        await api.cancel(packet)
        with self.assertRaises(HTTPException):
            await api.chunk(packet)
        self.assertFalse(api.turns)

    def test_disabled_plugin_cannot_use_provider(self):
        with patch(
            "hermes_cli.config.load_config_readonly", return_value={"plugins": {"enabled": []}}
        ):
            with self.assertRaises(HTTPException):
                api.require_enabled()

    async def test_offline_recognition_stays_local(self):
        with (
            patch.object(api, "cached_model", return_value=None),
            patch.object(api.Deepgram, "open") as cloud,
        ):
            with self.assertRaises(HTTPException):
                await api.start(api.Start(asr="whisper"))
            cloud.assert_not_called()
        self.assertFalse(api.turns)

    async def test_selected_system_voice_cannot_fall_through(self):
        with patch.object(
            api, "system_speech", return_value="data:audio/wav;base64,test"
        ) as speech:
            result = await api.speak(api.Speech(role="assistant", content="Hello", voice="mac"))
            speech.assert_called_once_with("Hello")
            self.assertEqual(result["audio"], "data:audio/wav;base64,test")
