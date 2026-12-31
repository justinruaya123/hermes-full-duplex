import asyncio
import unittest
from unittest.mock import patch

from dashboard import plugin_api as api


class ContextStreamTests(unittest.TestCase):
    def test_same_clean_release_across_frame_offsets(self):
        from dashboard.plugin_api import turn_window
        voice = b'\x00\x10' * 2000
        for offset in range(0, 512, 32):
            data = voice + bytes(2*(5*512 + offset))
            window = turn_window(data, 5)
            self.assertEqual(window, voice + bytes(4096))

    def test_no_clean_release_keeps_acoustic_endpoint(self):
        from dashboard.plugin_api import turn_window
        for data in [bytes(8192), b'\x00\x10' * 4096]:
            self.assertEqual(turn_window(data, 5), data[:-2048])

    def test_only_explicit_pairs_of_current_terms_enter_decoder(self):
        self.assertEqual(api.acoustic_phrases(['River', 'Bend', 'Stop', 'Scroll'],
            ['River Bend', 'River Bank', 'Stop Scroll', 'River Bend', 'River /Bend']), ['River Bend'])

    def test_remote_endpoint_trust_boundary(self):
        from dashboard.titan import endpoint
        self.assertEqual(endpoint('ws://127.0.0.1:19160/stream'), 'ws://127.0.0.1:19160/stream')
        for unsafe in ['ws://10.0.0.1/a', 'ws://127.0.0.1@evil.com/', 'https://test/',
                       'wss://user:pass@host/path', 'wss://host/?key=foo']:
            with self.assertRaises(ValueError):
                endpoint(unsafe)


class TitanTests(unittest.IsolatedAsyncioTestCase):
    async def test_rest_cannot_start_a_remote_call(self):
        with self.assertRaises(api.HTTPException) as error:
            await api.start_turn(api.Start(asr='titan-eou'))
        self.assertEqual(error.exception.status_code, 409)

    async def test_speaker_mismatch_never_sends_audio(self):
        from unittest.mock import AsyncMock
        client = AsyncMock()
        turn = api.TitanTurn(client)
        turn.reference = [1]
        with patch.object(api, 'voiced_segment', return_value=b'pcm'), patch.object(
                api, 'voice_vector', return_value=[0]), patch.object(api, 'matches', return_value=False):
            self.assertEqual(await turn.feed(bytes(32000), True), '')
        client.feed.assert_not_called()

    async def test_partial_replacement_only_final_commits_and_connection_reuses(self):
        import json
        from websockets.asyncio.server import serve
        from dashboard.titan import Client, MODELS

        packets = []
        connections = []

        async def service(ws):
            connections.append(ws)
            await ws.send(json.dumps(dict(type='ready', version=1, model=MODELS['titan-eou'][0],
                                          sample_rate=16000)))
            async for packet in ws:
                if isinstance(packet, bytes):
                    packets.append(len(packet))
                    await ws.send(json.dumps(dict(type='partial', revision=1, id=uid, text='draft')))
                else:
                    control = json.loads(packet)
                    uid = control['id']
                    if control['type'] == 'end':
                        await ws.send(json.dumps(dict(type='final', revision=2, id=uid, text='revised')))

        async with await serve(service, '127.0.0.1', 0) as ws:
            port = ws.sockets[0].getsockname()[1]
            client = Client('titan-eou', f'ws://127.0.0.1:{port}/test', 'fixture')
            try:
                for _ in range(2):
                    await client.feed(bytes(8000), False)
                    await asyncio.wait_for(client.first.wait(), 1)
                    self.assertEqual(client.partial, 'draft')
                    self.assertEqual(await client.feed(b'', True), 'revised')
            finally:
                await client.close()
        self.assertEqual(len(connections), 1)
        self.assertEqual(packets, [5120, 2880] * 2)

    async def test_stale_or_unsolicited_final_fails(self):
        import json
        from unittest.mock import AsyncMock
        from dashboard.titan import Client
        c = Client('titan-eou', 'ws://127.0.0.1/test', 'fixture')
        c.ws = AsyncMock()
        c.uid, c.ending = 'active', False
        for uid in ('previous', 'active'):
            c.ws.recv.return_value = json.dumps(dict(type='final', revision=1, id=uid, text='bad'))
            with self.assertRaises(ValueError):
                await c.receive()

    async def test_prompt_pairs_preserve_word_budget_and_protect_commands(self):
        from dashboard.realtime_provider import project_terms
        self.assertEqual(project_terms('Bok Choy, MLX'), (['Bok', 'Choy', 'MLX'], ['Bok Choy']))
        for value in ('Stop Task', 'Open File', 'Bok Choy Redis', 'Bok Choy, Two More, Alpha Beta'):
            with self.assertRaises(ValueError):
                project_terms(value)


class BorderlineTests(unittest.TestCase):
    def test_only_borderline_clean_releases_recheck_shorter_context(self):
        from unittest.mock import Mock
        pcm = bytes(3100) + b'\x00\x10' + bytes(4096)
        for confidence in (0.1, 0.8):
            score = Mock(return_value=confidence)
            self.assertEqual(api.complete_pause(pcm, score), confidence > .5)
            score.assert_called_once_with(pcm)
        score = Mock(side_effect=[.45, .82])
        self.assertTrue(api.complete_pause(pcm, score))
        self.assertEqual(score.call_args.args[0], pcm[:-1024])
        self.assertFalse(api.complete_pause(pcm, Mock(side_effect=[.45, .55])))
        score = Mock(return_value=.45)
        self.assertFalse(api.complete_pause(b'\x00\x10' * 4500, score))
        score.assert_called_once()
