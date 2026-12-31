import asyncio
import json
import unittest
from types import SimpleNamespace

from dashboard import titan
from integrations import titan_asr as host


class Decoder:
    def __init__(self):
        self.received = []

    def new_state(self, hints=()):
        self.received.append(hints)
        return SimpleNamespace(length=0)

    def feed(self, state, data, final=False):
        state.length += len(data)
        return ('done' if final else 'prefix') + str(state.length)


class HostTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.model = Decoder()
        self.token = 'test-only' * 5
        server = await host.listen(self.model, 'eou', self.token, 0)
        self.addAsyncCleanup(server.wait_closed)
        self.addCleanup(server.close)
        self.url = f'ws://127.0.0.1:{server.sockets[0].getsockname()[1]}/v1/asr/stream'
        self.client = titan.Client('titan-eou', self.url, self.token)
        self.addAsyncCleanup(self.client.close)

    async def test_rejects_bad_credentials_and_mismatched_model(self):
        from websockets.exceptions import InvalidStatus
        with self.assertRaises(InvalidStatus):
            await titan.Client('titan-eou', self.url, 'wrong').connect()
        with self.assertRaises(ValueError):
            await titan.Client('titan-nemotron', self.url, self.token).connect()
        self.assertFalse(self.model.received)

    async def test_auth_rejects_browser_origin_and_second_session(self):
        from websockets.asyncio.client import connect
        from websockets.exceptions import InvalidStatus
        with self.assertRaises(InvalidStatus) as denied:
            async with connect(self.url, origin="https://example.org", proxy=None,
                               additional_headers={"Authorization": "Bearer " + self.token}):
                self.fail("Browser connection must not open")
        self.assertEqual(denied.exception.response.status_code, 401)
        await self.client.connect()
        with self.assertRaises(InvalidStatus) as busy:
            await titan.Client("titan-eou", self.url, self.token).connect()
        self.assertEqual(busy.exception.response.status_code, 409)
        self.assertEqual(await self.client.feed(bytes(200), True), "done200")

    async def test_requires_consent_and_hints_are_scoped_to_one_turn(self):
        for consent in (False, True):
            self.client.share_hints = consent
            await self.client.feed(bytes(5120), False, hints=['Bok Choy', 'Redis'])
            await asyncio.wait_for(self.client.first.wait(), 1)
            self.assertEqual(await self.client.feed(b'', True), 'done5120')
        self.assertEqual(await self.client.feed(bytes(100), True), 'done100')
        self.assertEqual(self.model.received, [(), ('Bok Choy', 'Redis'), ()])

    async def test_hints_rejected_on_unsupported_worker(self):
        await self.client.connect()
        self.client.boosting = False
        self.client.share_hints = True
        with self.assertRaisesRegex(ValueError, "does not support"):
            await self.client.feed(bytes(100), True, hints=['Hermes'])
        self.assertFalse(self.model.received)

    async def test_invalid_hints_never_reach_decoder(self):
        await self.client.connect()
        for invalid in [['Stop Task'], ['Password'], ['A/B'], ['first name'], ['Hello'] * 9, 'bad']:
            await self.client.ws.send(json.dumps(dict(type='start', id='x', hints=invalid)))
            result = json.loads(await self.client.ws.recv())
            self.assertEqual(result['type'], 'error')
        self.assertFalse(self.model.received)

    async def test_unannounced_disconnect_does_not_replay(self):
        await self.client.feed(bytes(5120), False)
        await asyncio.wait_for(self.client.first.wait(), 1)
        await self.client.ws.close()
        with self.assertRaises(Exception):
            await self.client.feed(bytes(5120), True)
        self.assertEqual(len(self.model.received), 1)


class HintTests(unittest.TestCase):
    def test_scoped_terms_are_filtered_before_leaving_mac(self):
        from dashboard import plugin_api as api
        request = api.Start(asr="titan-eou", terms=["Redis", "Cache", "Stop", "Task",
            "ApiKey", "Token", "Hermes", "Bok", "Choy", "SecretName"],
            phrases=["Redis Cache", "Bok Choy"])
        self.assertEqual(api.titan_hints(request), ["Redis Cache", "Bok Choy", "Redis", "Hermes"])

    def test_realtime_hints_require_operator_opt_in(self):
        from unittest.mock import patch
        from dashboard.realtime_provider import Speech
        for choice, enabled in (("0", False), ("1", True)):
            with patch.dict("os.environ", DUPLEX_TITAN_HINTS=choice), patch.object(
                    titan, "configured", return_value=SimpleNamespace()):
                self.assertEqual(Speech("test", "model", asr="titan-eou").remote.share_hints, enabled)
                self.assertFalse(Speech("test", "model", asr="titan-whisper").remote.share_hints)


class RecoveryTest(unittest.IsolatedAsyncioTestCase):
    async def test_abort_and_reconnect_does_not_send_old_samples(self):
        from experiments.titan_replay import recovery
        decoder = Decoder()
        token = 'test-only' * 5
        async with await host.listen(decoder, 'eou', token, 0) as server:
            url = f'ws://127.0.0.1:{server.sockets[0].getsockname()[1]}/v1/asr/stream'
            client = titan.Client('titan-eou', url, token)
            try:
                async with asyncio.timeout(3):
                    record = await recovery(client, bytes(400), bytes(640))
                self.assertEqual(record['transcript'], 'done640')
                self.assertEqual(len(decoder.received), 2)
            finally:
                await client.close()
