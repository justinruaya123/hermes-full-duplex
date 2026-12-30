import asyncio
import json
import unittest
from unittest.mock import AsyncMock, patch

from websockets.asyncio.server import serve

from dashboard import plugin_api as api


def message(text, final=False, flush=False):
    return dict(type="Results", is_final=final, from_finalize=flush,
                channel={"alternatives": [{"transcript": text}]})


class LiveProviders(unittest.IsolatedAsyncioTestCase):
    def test_only_distinctive_or_explicit_terms_bias_the_joint(self):
        self.assertEqual(api.acoustic_names(
            ["Beets", "Cache", "Kokoro", "Redis", "FreeFall", "Stop", "Run"], ["Stop"]),
            ["Kokoro", "Redis", "FreeFall"])
        self.assertEqual(api.acoustic_names(["Marisol"], ["Marisol", "Other"]), ["Marisol"])
        self.assertFalse(api.acoustic_names([], ["Kokoro"]))

    def test_revisable_suffix_never_becomes_final(self):
        stream = api.Deepgram([])
        stream.accept(message("Use", True))
        stream.accept(message("co"))
        self.assertEqual(stream.preview(), "Use co")
        stream.accept(message("cocoa"))
        self.assertEqual(stream.preview(), "Use cocoa")
        self.assertEqual(stream.text, "Use")
        stream.accept(message("Kokoro", True))
        self.assertEqual(stream.preview(), "Use Kokoro")

    async def test_two_verified_turns_one_socket_and_no_replay(self):
        seen = []
        sockets = []

        async def server(ws):
            sockets.append(ws)
            async for chunk in ws:
                if isinstance(chunk, bytes):
                    seen.append(chunk)
                    await ws.send(json.dumps(message("provisional")))
                elif json.loads(chunk)["type"] == "Finalize":
                    ack = message("answer " + str(len(seen)), True, True)
                    ack.update(start=(len(seen)-1)*0.008, duration=0.008)
                    await ws.send(json.dumps(ack))

        async with serve(server, "127.0.0.1", 0) as local:
            port = local.sockets[0].getsockname()[1]
            with patch.object(api, "deepgram_url", return_value=f"ws://127.0.0.1:{port}"):
                call = api.CloudCall("test")
                try:
                    call.prepare([])
                    for i in range(2):
                        turn = api.CloudTurn(call, [])
                        turn.reference = [1]
                        with (patch.object(api, "voiced_segment", return_value=b"voice"),
                              patch.object(api, "voice_vector", return_value=[1]),
                              patch.object(api, "matches", return_value=True)):
                            await turn.feed(bytes(256), False)
                        self.assertEqual(await turn.feed(b"", True), f"answer {i+1}")
                        await turn.close()
                    self.assertEqual(len(sockets), 1)
                    self.assertEqual(seen, [bytes(256)] * 2)
                finally:
                    await call.close()

    async def test_wrong_voice_never_sends_audio(self):
        turn = api.CloudTurn(AsyncMock(), [])
        turn.reference = [1]
        with (patch.object(api, "voiced_segment", return_value=b"voice"),
              patch.object(api, "voice_vector", return_value=[0]),
              patch.object(api, "matches", return_value=False)):
            self.assertEqual(await turn.feed(bytes(512), True), "")
            turn.call.acquire.assert_not_called()

    async def test_empty_finalize_cannot_release_a_socket_with_pending_speech(self):
        async def server(ws):
            await ws.recv()
            cmd = json.loads(await ws.recv())["type"]
            if cmd == "Finalize":
                await ws.send(json.dumps(message("", True, True)))
                cmd = json.loads(await ws.recv())["type"]
            if cmd == "CloseStream":
                await ws.send(json.dumps(message("Stop.", True)))
                await ws.send(json.dumps({"type": "Metadata"}))

        async with serve(server, "127.0.0.1", 0) as local:
            port = local.sockets[0].getsockname()[1]
            with patch.object(api, "deepgram_url", return_value=f"ws://127.0.0.1:{port}"):
                call = api.CloudCall("test")
                turn = api.CloudTurn(call, [])
                try:
                    self.assertEqual(await turn.decode(bytes(320), True), "Stop.")
                    self.assertIsNone(call.idle)
                finally:
                    await turn.close()
                    await call.close()

    async def test_early_finalize_waits_for_pending_audio_before_next_turn(self):
        async def server(ws):
            await ws.recv()
            await ws.recv()
            early = message("try", True, True)
            early.update(start=0, duration=0.12)
            await ws.send(json.dumps(early))
            await ws.recv()
            await ws.send(json.dumps(message("again", True)))
            await ws.send(json.dumps({"type": "Metadata"}))

        async with serve(server, "127.0.0.1", 0) as local:
            port = local.sockets[0].getsockname()[1]
            with patch.object(api, "deepgram_url", return_value=f"ws://127.0.0.1:{port}"):
                call = api.CloudCall("test")
                turn = api.CloudTurn(call, [])
                try:
                    await turn.decode(bytes(10240), False)
                    self.assertEqual(await turn.decode(b"", True), "try again")
                    self.assertIsNone(call.idle)
                finally:
                    await turn.close()
                    await call.close()

    async def test_missing_flush_marker_discards_uncommitted_suffix_and_socket(self):
        async def server(ws):
            await ws.recv()
            await ws.send(json.dumps(message("draft")))
            await ws.recv()
            await ws.recv()
            await ws.send(json.dumps(message("settled", True)))
            await ws.send(json.dumps({"type": "Metadata"}))

        async with serve(server, "127.0.0.1", 0) as local:
            port = local.sockets[0].getsockname()[1]
            with patch.object(api, "deepgram_url", return_value=f"ws://127.0.0.1:{port}"):
                call = api.CloudCall("test")
                turn = api.CloudTurn(call, [])
                try:
                    await turn.decode(bytes(320), False)
                    self.assertEqual(await turn.decode(b"", True), "settled")
                    self.assertIsNone(call.idle)
                finally:
                    await turn.close()
                    await call.close()

    async def test_cancel_closes_cloud_audio_and_next_turn_drops_draft(self):
        connections = []

        async def server(ws):
            connections.append(ws)
            await ws.recv()
            await ws.send(json.dumps(message("stale")))
            await ws.wait_closed()

        async with serve(server, "127.0.0.1", 0) as local:
            port = local.sockets[0].getsockname()[1]
            with patch.object(api, "deepgram_url", return_value=f"ws://127.0.0.1:{port}"):
                call = api.CloudCall("test")
                for _ in range(2):
                    turn = api.CloudTurn(call, [])
                    try:
                        self.assertFalse(await turn.decode(bytes(64), False))
                    finally:
                        await turn.close()
                await call.close()
                self.assertEqual(len(connections), 2)
                self.assertIsNone(call.idle)

    def test_other_profiles_cannot_access_login_keychain(self):
        from pathlib import Path
        with patch.object(api, "owner", return_value=Path("/other")), patch("subprocess.run") as run:
            self.assertFalse(api.live_deepgram_key())
            run.assert_not_called()
