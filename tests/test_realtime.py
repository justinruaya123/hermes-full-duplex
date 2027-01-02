import asyncio
import hashlib
import hmac
import json
import secrets
import struct
import unittest
from unittest.mock import AsyncMock, patch

from websockets.asyncio.client import connect
from websockets.exceptions import ConnectionClosed, InvalidStatus

from dashboard import plugin_api as api, realtime


class RealtimeTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.key = secrets.token_hex(32)
        self.server = await realtime.listen(self.key)
        self.url = 'ws://127.0.0.1:%s/live' % self.server.sockets[0].getsockname()[1]
        guard = patch.object(api, 'require_enabled')
        guard.start()
        self.addCleanup(guard.stop)

    async def asyncTearDown(self):
        self.server.close()
        await self.server.wait_closed()
        self.assertFalse(api.turns)

    async def dial(self):
        ws = await connect(self.url, origin='file://', proxy=None)
        nonce = await ws.recv()
        sign = lambda s: hmac.new(self.key.encode(), s.encode(), hashlib.sha256).hexdigest()
        salt = secrets.token_hex(16)
        await ws.send(json.dumps([salt, sign('client:'+nonce+salt)]))
        self.assertEqual(await ws.recv(), sign('server:'+nonce+salt))
        return ws

    async def call(self, ws, action, data=None, number=1):
        await ws.send(json.dumps(dict(id=number, type=action, data=data or {})))
        return json.loads(await ws.recv())

    async def test_panel_socket_authenticated_and_independent_of_speaker_slot(self):
        from dashboard import freefall_panel
        async def mirror(ws):
            await ws.send("checked")
            await ws.wait_closed()
        with patch.object(freefall_panel, 'connect', side_effect=mirror) as link:
            voice = await self.dial()
            self.url = self.url.removesuffix('live') + 'freefall'
            async with connect(self.url, origin='file://', proxy=None) as bad:
                await bad.recv()
                await bad.send(json.dumps(['0'*32, '0'*64]))
                with self.assertRaises(ConnectionClosed):
                    await bad.recv()
            link.assert_not_awaited()
            panel = await self.dial()
            self.assertEqual(await panel.recv(), 'checked')
            await panel.close()
            await voice.ping()
            await voice.close()
            link.assert_awaited_once()

    async def test_reject_origin_and_wrong_key_before_any_audio(self):
        with self.assertRaises(InvalidStatus):
            await connect(self.url, origin='https://example.org', proxy=None)
        ws = await connect(self.url, origin='null', proxy=None)
        await ws.recv()
        await ws.send(json.dumps(['0'*32, '0'*64]))
        with self.assertRaises(ConnectionClosed):
            await ws.recv()

    async def test_native_call_excludes_realtime_before_engine_creation(self):
        from dashboard import realtime_provider as provider
        ws = await self.dial()
        self.addAsyncCleanup(ws.close)
        key = secrets.token_hex(32)
        async with await provider.listen(key, self.fail, port=0) as server:
            url = f'ws://127.0.0.1:{server.sockets[0].getsockname()[1]}/v1/realtime?model={provider.MODEL}'
            async with connect(url, additional_headers={'Authorization': 'Bearer ' + key},
                               proxy=None) as other:
                with self.assertRaises(ConnectionClosed) as closed:
                    await other.recv()
                self.assertEqual(closed.exception.rcvd.code, 1008)

    async def test_advice_is_explicit_and_cannot_change_open_session(self):
        ws = await self.dial()
        self.addAsyncCleanup(ws.close)
        with patch.object(realtime, 'ready', return_value={'nemotron': True}), patch.object(
                realtime.titan, 'check', return_value={'suggested': 'nemotron'}) as check:
            for body in ({'profile': 'another'}, {'profile': 'default', 'url': 'https://example.org'}):
                self.assertIn('error', await self.call(ws, 'recognition.check', body))
            check.assert_not_awaited()
            data = {'profile': 'default'}
            before = await self.call(ws, 'recognition.check', data)
            self.assertEqual(before['data']['suggested'], 'nemotron')
            await self.call(ws, 'session.open', data)
            self.assertIn('error', await self.call(ws, 'recognition.check', data))
            check.assert_awaited_once_with({'nemotron': True})

    async def test_only_local_voice_and_no_chat_execution(self):
        ws = await self.dial()
        for action, body in [('work', {}), ('turn.start', {'asr':'deepgram'}),
                             ('session.open', {'profile':'another'})]:
            self.assertIn('error', await self.call(ws, action, body))
        await ws.close()

    async def test_cloud_requires_explicit_selection_and_releases_on_chat_change(self):
        with (patch.object(realtime, "ready", return_value={"profile": "default"}),
              patch.object(api, "live_deepgram_key", return_value="fixture") as key,
              patch.object(api, "CloudCall") as session,
              patch.object(api, "CloudTurn") as engine):
            session.return_value.close = AsyncMock()
            engine.return_value = AsyncMock()
            engine.return_value.reference = [1]
            engine.return_value.started = True
            engine.return_value.pause = {}
            engine.return_value.feed.side_effect = ["draft", "answer"]
            ws = await self.dial()
            denied = await self.call(ws, "turn.start", {"asr": "deepgram"})
            self.assertIn("error", denied)
            key.assert_not_called()
            await self.call(ws, "session.open", dict(profile="default", asr="deepgram", scope="a"))
            key.assert_called_once()
            start = await self.call(ws, "turn.start", dict(asr="deepgram", scope="a"))
            self.assertIn("id", start["data"])
            for i in range(2):
                await ws.send(struct.pack("!IIB", 2+i, i, i) + bytes(64))
                data = json.loads(await ws.recv())["data"]
                if not i:
                    self.assertEqual(data, {"verified": True, "partial": "draft"})
                else:
                    self.assertEqual(data, {"text": "answer"})
            session.return_value.close.assert_not_awaited()
            await self.call(ws, "turn.start", dict(asr="deepgram", scope="b"))
            session.return_value.close.assert_awaited_once()
            await ws.close()

    async def test_verified_playback_ducks_before_a_blocked_decoder_only_once(self):
        release = asyncio.Event()
        decoding = asyncio.Event()

        async def decode(data, end):
            decoding.set()
            await release.wait()
            return "Okay"

        with (patch.object(api, 'owner', return_value=realtime.HOME),
              patch.object(api.Nemotron, 'open', AsyncMock()),
              patch.object(api, 'speech_window', return_value=(bytes(16384), False)),
              patch.object(api, 'voice_vector', return_value=[1.]),
              patch.object(api, 'matches', side_effect=[False, True]),
              patch.object(api.Nemotron, 'decode', side_effect=decode),
              patch.object(api, 'load_voice', return_value=[1.])):
            ws = await self.dial()
            try:
                start = await self.call(ws, 'turn.start', {'asr': 'nemotron', 'playback': True, 'early_duck': True})
                turn = api.lookup(start['data']['id'])
                turn.engine.reference = [1.]
                await ws.send(struct.pack('!IIB', 2, 0, 0) + bytes(16384))
                self.assertEqual(json.loads(await ws.recv()), {'id': 2, 'data': {}})
                await ws.send(struct.pack('!IIB', 3, 1, 0) + bytes(2048))
                await asyncio.wait_for(decoding.wait(), 1)
                self.assertEqual(json.loads(await asyncio.wait_for(ws.recv(), 1)),
                                 {'id': 3, 'duck': True})
                release.set()
                self.assertEqual(json.loads(await ws.recv())['data']['partial'], 'Okay')
                await ws.send(struct.pack('!IIB', 4, 2, 0) + bytes(2048))
                self.assertEqual(json.loads(await ws.recv())['data']['partial'], 'Okay')
            finally:
                release.set()
                await ws.close()

    async def test_binary_audio_in_order_and_close_releases_incomplete_turn(self):
        stream = AsyncMock()
        stream.started = True
        stream.pause = {"quiet": 8, "complete": False}
        stream.reference = [1]
        stream.feed.side_effect = ['first', 'final']
        with patch.object(api,'Nemotron',return_value=stream), patch.object(api,'owner',return_value=realtime.HOME):
            ws = await self.dial()
            start = await self.call(ws,'turn.start',{'asr':'nemotron','require_voice':True})
            self.assertIn('id', start['data'])
            for i in range(2):
                await ws.send(struct.pack('!IIB',i+2,i,i)+b'\x12\x34')
                msg=json.loads(await ws.recv())
                self.assertEqual(msg['id'],i+2)
                self.assertEqual(msg['data']['text' if i else 'partial'],('first','final')[i])
                if not i:
                    self.assertEqual(msg["data"]["quiet"], 8)
                    self.assertIs(msg["data"]["complete"], False)
            stream.feed.assert_awaited_with(b'\x12\x34',True)
            self.assertFalse(api.turns)
            await self.call(ws,'turn.start',{'asr':'nemotron'})
            await ws.close()
            self.server.close()
            await self.server.wait_closed()
        self.assertEqual(stream.close.await_count,2)

    async def test_stale_or_out_of_order_audio_drops_the_turn(self):
        stream = AsyncMock()
        with patch.object(api, "Nemotron", return_value=stream):
            ws = await self.dial()
            await self.call(ws, "turn.start", {"asr": "nemotron"})
            await ws.send(struct.pack("!IIB", 2, 5, 1) + bytes(512))
            self.assertIn("error", json.loads(await ws.recv()))
            self.assertFalse(api.turns)
            stream.feed.assert_not_awaited()
            await ws.close()

    async def test_slow_decode_does_not_block_speech_or_reply_but_cancel_waits(self):
        decoding, release = asyncio.Event(), asyncio.Event()

        async def feed(data, end):
            decoding.set()
            await release.wait()
            return "first words"

        stream = AsyncMock()
        stream.feed.side_effect = feed
        with patch.object(api, "Nemotron", return_value=stream), \
                patch.object(realtime, "MAC_LIB") as mac, \
                patch.object(realtime.MacVoice, "render", return_value="clip"), \
                patch.object(api, "reply", return_value={"text": "answer"}):
            mac.is_dir.return_value = True
            ws = await self.dial()
            start = await self.call(ws, "turn.start", {"asr": "nemotron"})
            await ws.send(struct.pack("!IIB", 2, 0, 0) + bytes(128))
            try:
                async with asyncio.timeout(1):
                    await decoding.wait()
                    speech = await self.call(ws, "speech.create", {
                        "voice": "mac", "role": "assistant", "content": "Got it."
                    }, 3)
                    self.assertEqual(speech["data"], {"audio": "clip"})
                    answer = await self.call(ws, "response.create", {
                        "native": True, "provider": "eeei", "model": "test",
                        "messages": [{"role": "user", "content": "test"}]
                    }, 4)
                    self.assertEqual(answer["data"], {"text": "answer"})
                    await ws.send(json.dumps(dict(id=5, type="turn.cancel", data=start["data"])))
                    stream.close.assert_not_awaited()
            finally:
                release.set()
            self.assertEqual(json.loads(await ws.recv())["id"], 2)
            self.assertEqual(json.loads(await ws.recv())["id"], 5)
            stream.close.assert_awaited_once()
            await ws.close()

    async def test_response_and_capture_can_overlap(self):
        import threading

        gate = threading.Event()
        stream = AsyncMock()
        stream.feed.return_value = "same turn"
        def answer(question):
            gate.wait(timeout=3)
            return {"text": "old"}
        with patch.object(api, "reply", answer), patch.object(api, "Nemotron", return_value=stream):
            ws = await self.dial()
            await ws.send(json.dumps(dict(id=5, type="response.create", data={
                "native": True, "provider": "eeei", "model": "test",
                "messages": [{"role": "user", "content": "test"}]
            })))
            try:
                start = await self.call(ws, "turn.start", {"asr": "nemotron"}, 6)
                self.assertEqual(start["id"], 6)
                await ws.send(struct.pack("!IIB", 7, 0, 1) + bytes(128))
                self.assertEqual(json.loads(await ws.recv())["data"]["text"], "same turn")
            finally:
                gate.set()
            self.assertEqual(json.loads(await ws.recv())["id"], 5)
            await ws.close()

    async def test_local_phonetics_keeps_raw_words_and_expires_with_the_turn(self):
        stream = AsyncMock()
        stream.started = True
        stream.reference = [1]
        stream.pause = {}
        stream.feed.side_effect = ["Bok Choi", "Bok Choi.", "Bok Choi."]
        phones = lambda word: tuple("choy" if word == "choi" else word)
        with patch.object(api, "Nemotron", return_value=stream), \
                patch.object(realtime, "english_phones", phones):
            ws = await self.dial()
            await self.call(ws, "turn.start", {"asr": "nemotron", "terms": ["Bok", "Choy"]})
            for i, field in enumerate(["partial", "text"]):
                await ws.send(struct.pack("!IIB", 2 + i, i, i) + bytes(512))
                result = json.loads(await ws.recv())["data"]
                self.assertEqual(result[field], "Bok Choi" + "." * i)
                self.assertEqual(result["spelling"], "Bok Choy" + "." * i)
            await self.call(ws, "turn.start", {"asr": "nemotron"})
            await ws.send(struct.pack("!IIB", 6, 0, 1) + bytes(512))
            self.assertNotIn("spelling", json.loads(await ws.recv())["data"])
            await ws.close()

    async def test_local_exchange_and_terms_with_no_gateway(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from persistence.conversation.sessions import NewSession
        from persistence_assembly import open_persistence, profile_scope

        with TemporaryDirectory() as temp, patch.object(api, "owner", return_value=Path(temp)):
            with open_persistence(profile_scope(home=Path(temp))) as store:
                store.sessions.create(NewSession(session_id="a", source="local"))
                store.sessions.create(NewSession(session_id="b", source="local"))
            ws = await self.dial()
            message = dict(profile="default", chat="a", nonce="test-local-1",
                           words="What is MLX?", answer="An array framework.")
            result = await self.call(ws, "exchange.save", message)
            self.assertIn("row", result["data"])
            for chat in ["a", "b"]:
                terms = await self.call(ws, "context.terms", dict(profile="default", chat=chat))
                self.assertEqual("MLX" in terms["data"]["terms"], chat == "a")
            await ws.close()

    def test_call_prepares_observers_without_invoking_them_or_contacting_provider(self):
        with patch.object(realtime, "import_module") as module:
            realtime.warm_session()
            module.assert_any_call("hermes_cli.plugins")
            module.return_value.has_hook.assert_called_once_with("llm_http_response")
            module.return_value.invoke_hook.assert_not_called()
            module.return_value.resolve_provider_client.assert_not_called()
            module.return_value.has_hook.side_effect = RuntimeError("observer unavailable")
            realtime.warm_session()  # Optional integration cannot prevent a call.

    async def test_imports_warm_once_without_blocking_input_or_contacting_talker(self):
        import threading

        done = threading.Event()
        stream = AsyncMock()
        with patch.object(realtime, "warm_session", side_effect=lambda: done.wait(4)) as load, \
                patch.object(api, "warm", return_value={}), \
                patch.object(api, "Nemotron", return_value=stream), \
                patch.object(api, "reply") as answer:
            ws = await self.dial()
            try:
                async with asyncio.timeout(2):
                    await self.call(ws, "session.warm")
                    await self.call(ws, "session.warm")
                    result = await self.call(ws, "turn.start", {"asr": "nemotron"})
                    self.assertIn("id", result["data"])
                load.assert_called_once()
                answer.assert_not_called()
            finally:
                done.set()
                await ws.close()

    async def test_early_reply_stays_private_until_the_matching_final_turn(self):
        stream = AsyncMock()
        stream.reference = [1]
        stream.started = True
        stream.pause = {"quiet": 10, "complete": True}
        stream.provisional = "Is it Friday?"
        stream.feed.side_effect = ["Is it Friday", "Is it Friday?"]
        settings = dict(provider="example", model="Qwen", messages=[])
        with patch.object(api, 'Nemotron', return_value=stream), \
                patch.object(realtime, 'ready', return_value={'heart': True}), \
                patch.object(realtime, 'phrase_reply', new_callable=AsyncMock) as reply:
            reply.return_value = {'text': 'Yes.'}
            ws = await self.dial()
            await self.call(ws, 'session.open', {'profile': 'default', 'voice': 'heart'})
            result = await self.call(ws, 'turn.start', {'asr': 'nemotron', 'early': settings})
            turn = result['data']['id']
            await ws.send(struct.pack('!IIB', 2, 0, 0) + bytes(1024))
            partial = json.loads(await ws.recv())
            self.assertEqual(partial['data']['partial'], 'Is it Friday')
            self.assertNotIn('provisional', partial['data'])
            reply.assert_awaited_once()
            await ws.send(struct.pack('!IIB', 3, 1, 1) + bytes(1024))
            self.assertEqual(json.loads(await ws.recv())['data']['text'], 'Is it Friday?')
            result = await self.call(ws, 'response.create', dict(
                provider='example', model='Qwen', native=True, phrases=True, turn=turn,
                messages=[dict(role='user', content='Is it Friday?')]), 4)
            self.assertEqual(result['data'], {'text': 'Yes.'})
            reply.assert_awaited_once()
            await ws.close()

    async def test_draft_uses_corrected_request_and_still_requires_the_raw_commit(self):
        stream = AsyncMock()
        stream.reference, stream.started = [1], True
        stream.pause = {"quiet": 10, "complete": True}
        stream.provisional = "Please compare Bok Choi."
        stream.feed.side_effect = ["Please compare Bok Choi", stream.provisional]
        settings = dict(provider="example", model="Qwen", messages=[])
        with (patch.object(api, "Nemotron", return_value=stream),
              patch.object(realtime, "english_phones", lambda w: tuple(w.replace("choi", "choy"))),
              patch.object(realtime, "ready", return_value={"heart": True}),
              patch.object(realtime, "phrase_reply", new_callable=AsyncMock) as reply):
            reply.return_value = {"text": "Yes."}
            ws = await self.dial()
            await self.call(ws, "session.open", {"profile": "default", "voice": "heart"})
            result = await self.call(ws, "turn.start", {
                "asr": "nemotron", "early": settings, "terms": ["Bok", "Choy"]})
            for i in (0, 1):
                await ws.send(struct.pack("!IIB", 2 + i, i, i) + bytes(1024))
                response = json.loads(await ws.recv())["data"]
            self.assertEqual(response["text"], stream.provisional)
            self.assertEqual(response["spelling"], "Please compare Bok Choy.")
            await self.call(ws, "response.create", dict(
                provider="example", model="Qwen", native=True, phrases=True, turn=result["data"]["id"],
                messages=[dict(role="user", content=response["spelling"])]), 4)
            await ws.close()
            reply.assert_awaited_once()
            self.assertEqual(reply.call_args.args[0].messages[-1].content, response["spelling"])

    async def test_heart_uses_one_voice_for_prefetch_and_synthesis_and_releases_it(self):
        with patch.object(realtime, "ready", return_value={"heart": True}), \
                patch.object(realtime, "HeartVoice") as factory, \
                patch.object(realtime, "phrase_reply", new_callable=AsyncMock) as reply:
            voice = factory.return_value = AsyncMock()
            voice.render.return_value = "heart"
            reply.return_value = {"text": "Hello."}
            ws = await self.dial()
            await self.call(ws, "session.open", {"profile": "default", "voice": "heart"})
            result = await self.call(ws, "speech.create", {
                "content": "Hello.", "role": "assistant", "voice": "heart"})
            self.assertEqual(result["data"], {"audio": "heart"})
            await self.call(ws, "response.create", {
                "model": "qwen", "provider": "local", "native": True, "phrases": True,
                "messages": [{"role": "user", "content": "Hi"}]})
            self.assertIs(reply.await_args.args[1], voice)
            wrong = await self.call(ws, "speech.create", {
                "content": "test", "role": "assistant", "voice": "mac"})
            self.assertIn("error", wrong)
            await ws.close()
            self.server.close()
            await self.server.wait_closed()
            voice.close.assert_awaited_once()

    async def test_connection_owns_renderer_but_never_plays_audio(self):
        with patch.object(realtime, "MAC_LIB"), \
                patch.object(realtime, "MacVoice") as factory:
            voice = factory.return_value = AsyncMock()
            voice.render.return_value = "local"
            ws = await self.dial()
            for text in ("one", "two"):
                result = await self.call(ws, "speech.create", {
                    "content": text, "role": "assistant", "voice": "mac"})
                self.assertEqual(result["data"], {"audio": "local"})
            factory.assert_called_once()
            self.assertEqual(voice.render.await_count, 2)
            await ws.close()
            self.server.close()
            await self.server.wait_closed()
            voice.close.assert_awaited_once()

class VoicePrefetchTests(unittest.IsolatedAsyncioTestCase):
    async def test_only_a_matching_validated_answer_receives_prepared_audio(self):
        speaker = AsyncMock()
        speaker.render.return_value = 'wav'
        line = 'The Moon reflects sunlight.'
        def talk(question, prepare, resolve):
            prepare(line)
            return question
        with patch.object(api, 'talk', talk):
            preview = AsyncMock()
            answer = await realtime.phrase_reply({'text': line+' It moves.'}, speaker, None, preview)
            self.assertEqual(answer['lead'], {'text': line, 'audio': 'wav'})
            route = await realtime.phrase_reply({'route': 'chat'}, speaker, None, preview)
            preview.assert_awaited_once_with(line)
            self.assertEqual(route, {'route': 'chat'})

    async def test_enabled_helper_preloads_code_after_publishing_without_model_io(self):
        import os
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ), \
                patch.object(realtime, 'DATA', Path(tmp)), \
                patch.object(api, 'require_enabled'), \
                patch.object(api, 'warm') as warm, patch.object(api, 'reply') as reply, \
                patch.object(realtime, 'warm_imports') as imports:
            old = os.umask(0o077)
            self.addCleanup(os.umask, old)
            published = Path(tmp, 'live.json')
            imports.side_effect = lambda: self.assertTrue(published.exists())
            task = asyncio.create_task(realtime.main())
            try:
                for _ in range(40):
                    await asyncio.sleep(.01)
                    if imports.called:
                        break
                self.assertTrue(published.exists())
                imports.assert_called_once()
                reply.assert_not_called()
                warm.assert_not_called()
            finally:
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)

    def test_predictive_warmup_prepares_speaker_and_endpoint_without_decoding(self):
        with patch.object(realtime, "import_module"), patch.object(api, "verifier") as verify, \
                patch.object(api, "turn_model") as turn, patch.object(api, "listener_model"), \
                patch.object(api, "voice_vector") as voice:
            realtime.warm_imports(True)
            verify.assert_called_once()
            turn.assert_called_once()
            voice.assert_not_called()
