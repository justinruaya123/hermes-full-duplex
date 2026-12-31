"""Loopback contract tests. Model outputs are fixtures, never a live score."""
import asyncio
import base64
import io
import json
import unittest
import wave

from websockets.asyncio.client import connect
from websockets.exceptions import InvalidStatus

from dashboard import realtime_provider as provider


def sample(ms=160):
    return base64.b64encode(bytes(48 * ms)).decode()


class Fixture:
    def __init__(self):
        self.final = 'How many days?'
        self.pause = False
        self.closed = False
        self.answers = []
        self.history = []

    async def feed(self, pcm, end, playback):
        if end:
            return {'text': self.final}
        return {'verified': bool(self.final), 'partial': 'How' if self.final else '',
                'quiet': 15 if self.pause else 0, 'complete': self.pause}

    async def reset(self):
        pass

    async def answer(self, messages, interrupted):
        self.interrupted = interrupted
        self.history = messages
        self.answers.append(messages[-1]['content'])
        return {'text': 'Seven days.'}

    async def render(self, text):
        out = io.BytesIO()
        with wave.open(out, 'wb') as f:
            f.setparams((1, 2, 24000, 0, 'NONE', ''))
            f.writeframes(bytes(9600))
        return 'data:audio/wav;base64,' + base64.b64encode(out.getvalue()).decode()

    async def close(self):
        self.closed = True


class ProviderTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.engine = Fixture()
        self.key = 'test-only-' * 4
        self.server = await provider.listen(self.key, lambda: self.engine, port=0)
        self.addAsyncCleanup(self.server.wait_closed)
        self.addCleanup(self.server.close)
        port = self.server.sockets[0].getsockname()[1]
        self.url = f'ws://127.0.0.1:{port}/v1/realtime?model=hermes-duplex'
        self.headers = {'Authorization': 'Bearer ' + self.key}

    async def start(self, auto=False):
        self.ws = await connect(self.url, additional_headers=self.headers, proxy=None)
        self.addAsyncCleanup(self.ws.close)
        self.assertEqual((await self.read())['type'], 'session.created')
        await self.send('session.update', session={'type': 'realtime', 'audio': {'input': {
            'turn_detection': {'type': 'server_vad'} if auto else None}}})
        self.assertEqual((await self.read())['type'], 'session.updated')

    async def read(self):
        return json.loads(await asyncio.wait_for(self.ws.recv(), 2))

    async def until(self, kind):
        events = []
        while len(events) < 100:
            events.append(await self.read())
            self.assertNotEqual(events[-1]['type'], 'error', events[-1])
            if events[-1]['type'] == kind:
                return events
        self.fail('missing ' + kind)

    async def send(self, kind, **kw):
        await self.ws.send(json.dumps({'type': kind, **kw}))

    async def test_auth_origin_model_and_single_owner(self):
        for url, headers, origin in [(self.url, {}, None), (self.url, self.headers, 'https://example.org'),
                                     (self.url + 'other', self.headers, None)]:
            with self.assertRaises(InvalidStatus):
                async with connect(url, additional_headers=headers, proxy=None, origin=origin):
                    self.fail('admitted invalid client')
        await self.start()
        with self.assertRaises(InvalidStatus):
            async with connect(self.url, additional_headers=self.headers, proxy=None):
                self.fail('second speaker')

    async def test_manual_requires_final_then_create_and_has_one_caption(self):
        await self.start()
        await self.send('input_audio_buffer.append', audio=sample(320))
        await self.send('input_audio_buffer.commit')
        events = await self.until('conversation.item.input_audio_transcription.completed')
        self.assertEqual(events[-1]['transcript'], self.engine.final)
        self.assertEqual(self.engine.answers, [])
        await self.send('response.create')
        events = await self.until('response.done')
        self.assertEqual(self.engine.answers, [self.engine.final])
        response = events[-1]['response']
        self.assertEqual(response['status'], 'completed')
        chunks = [e for e in events if e['type'] == 'response.output_audio.delta']
        self.assertGreater(len(chunks), 1)
        self.assertEqual(sum(len(base64.b64decode(e['delta'])) for e in chunks), 9600)
        self.assertEqual({e['response_id'] for e in chunks}, {response['id']})
        self.assertEqual(response['output'][0]['content'][0]['transcript'], 'Seven days.')
        await self.send('response.create')
        self.assertEqual((await self.read())['type'], 'error')

    async def test_cancel_while_speaking_no_stale_chunks(self):
        await self.start(auto=True)
        self.engine.pause = True
        await self.send('input_audio_buffer.append', audio=sample(200))
        events = await self.until('response.output_audio.delta')
        self.assertIn('input_audio_buffer.speech_started', [e['type'] for e in events])
        await self.send('response.cancel', response_id=events[-1]['response_id'])
        self.assertEqual((await self.until('response.done'))[-1]['response']['status'], 'cancelled')
        await self.send('input_audio_buffer.clear')
        self.assertEqual((await self.read())['type'], 'input_audio_buffer.cleared')

    async def test_invalid_settings_tools_images_and_samples_are_rejected(self):
        await self.start()
        for kind, data in [('session.update', {'session': {'tools': [{'name': 'act'}]}}),
                           ('session.update', {'session': {'audio': {'input': {'format': {'rate': 8000}}}}}),
                           ('conversation.item.create', {'item': {'type': 'input_image'}}),
                           ('input_audio_buffer.append', {'audio': '???'}),
                           ('input_audio_buffer.append', {'audio': 'YQ=='})]:
            await self.send(kind, **data)
            self.assertEqual((await self.read())['type'], 'error')
        self.assertFalse(self.engine.answers)

    async def test_rejected_audio_never_dispatches(self):
        await self.start()
        self.engine.final = ''
        await self.send('input_audio_buffer.append', audio=sample(250))
        await self.send('input_audio_buffer.commit')
        self.assertEqual((await self.read())['type'], 'error')
        self.assertFalse(self.engine.answers)

    async def test_stop_and_backchannel_never_trigger_reply(self):
        await self.start(auto=True)
        self.engine.pause = True
        for word in ('Mm-hmm.', 'Stop.'):
            self.engine.final = word
            await self.send('input_audio_buffer.append', audio=sample(200))
            await self.until('conversation.item.input_audio_transcription.completed')
            await self.send('input_audio_buffer.clear')
            self.assertEqual((await self.read())['type'], 'input_audio_buffer.cleared')
        self.assertFalse(self.engine.answers)

    async def test_stale_cancel_does_not_replace_current_response(self):
        await self.start(auto=True)
        self.engine.pause = True
        await self.send('input_audio_buffer.append', audio=sample(200))
        events = await self.until('response.created')
        await self.send('response.cancel', response_id='resp_expired')
        result = []
        while not result or result[-1]['type'] != 'response.done':
            result.append(await self.read())
        self.assertIn('error', [e['type'] for e in result])
        self.assertEqual(result[-1]['response']['status'], 'completed')
        self.assertEqual(result[-1]['response']['id'], events[-1]['response']['id'])

    async def test_interruption_keeps_the_question_for_followup(self):
        await self.start(auto=True)
        self.engine.pause = True
        await self.send('input_audio_buffer.append', audio=sample(200))
        await self.until('response.output_audio.delta')
        self.engine.final = 'Wait, make it shorter.'
        await self.send('input_audio_buffer.append', audio=sample(200))
        cancelled = await self.until('response.done')
        self.assertEqual(cancelled[-1]['response']['status'], 'cancelled')
        await self.until('response.done')
        self.assertEqual(self.engine.history[0]['content'], 'How many days?')
        self.assertEqual(self.engine.interrupted, 'Seven days.')

    async def test_disconnect_during_inference_releases_owner(self):
        block = asyncio.Event()
        async def wait(messages, interrupted):
            await block.wait()
        self.engine.answer = wait
        await self.start(auto=True)
        self.engine.pause = True
        await self.send('input_audio_buffer.append', audio=sample(200))
        await self.until('response.created')
        await self.ws.close()
        async with asyncio.timeout(1):
            while not self.engine.closed:
                await asyncio.sleep(0)
        await self.start()

    async def test_openai_sdk_manual_audio_turn(self):
        from openai import AsyncOpenAI
        base = self.url.split('/realtime?')[0].replace('ws://', 'http://')
        async with AsyncOpenAI(base_url=base, api_key=self.key) as sdk:
            async with sdk.realtime.connect(model=provider.MODEL, max_retries=0,
                                            websocket_connection_options={'proxy': None}) as c:
                self.assertEqual((await c.recv()).type, 'session.created')
                await c.session.update(session={'type': 'realtime', 'audio': {'input': {'turn_detection': None}}})
                self.assertEqual((await c.recv()).type, 'session.updated')
                await c.input_audio_buffer.append(audio=sample(320))
                await c.input_audio_buffer.commit()
                await c.response.create()
                async with asyncio.timeout(3):
                    while True:
                        event = await c.recv()
                        self.assertNotEqual(event.type, 'error')
                        if event.type == 'response.done':
                            self.assertEqual(event.response.status, 'completed')
                            self.assertEqual(event.response.output[0].content[0].transcript, 'Seven days.')
                            break

    async def test_cancel_can_pass_a_blocked_decode(self):
        await self.start(auto=True)
        self.engine.pause = True
        await self.send('input_audio_buffer.append', audio=sample(200))
        events = await self.until('response.output_audio.delta')
        block = asyncio.Event()

        async def slow(pcm, end, playback):
            await block.wait()
            return {}

        self.engine.feed = slow
        try:
            await self.send('input_audio_buffer.append', audio=sample(200))
            await self.send('response.cancel', response_id=events[-1]['response_id'])
            done = (await self.until('response.done'))[-1]
            self.assertEqual(done['response']['status'], 'cancelled')
        finally:
            block.set()

    async def test_freefall_voice_client(self):
        from importlib.util import find_spec
        if not find_spec('freefall'):
            self.skipTest('Set PYTHONPATH to a Freefall src checkout for this integration.')
        from integrations.freefall_voice import HermesVoice
        from freefall.providers.base import ProviderError
        self.engine.pause = True
        port = self.server.sockets[0].getsockname()[1]
        backend = HermesVoice(self.key, port)
        with self.assertRaises(ProviderError):
            await backend.connect('desktop', [object()])
        await backend.connect('', [])
        self.addAsyncCleanup(backend.close)
        self.assertFalse(await backend.send_frame(None))
        await backend.send_audio(bytes(9600), 24000)
        events = []
        async with asyncio.timeout(3):
            async for event in backend.events():
                events.append(event)
                if event.kind == 'turn_complete':
                    break
        self.assertEqual(events[-1].text, 'Seven days.')
        self.assertEqual(sum(len(e.audio) for e in events), 9600)
        self.assertEqual([e.text for e in events if e.kind == 'transcript_in' and e.final],
                         ['How many days?'])

    async def test_work_is_reported_to_caller_without_running_it(self):
        async def handoff(messages, interrupted):
            return {'route': 'chat'}
        self.engine.answer = handoff
        await self.start(auto=True)
        self.engine.pause = True
        await self.send('input_audio_buffer.append', audio=sample(200))
        await self.until('response.created')
        failure = await self.read()
        self.assertEqual(failure['type'], 'error')
        self.assertEqual(failure['error']['code'], 'agent_delegation_required')
        done = await self.read()
        self.assertEqual(done['response']['status'], 'failed')
        self.assertEqual(done['response']['output'], [])

    async def test_reject_speaker_mismatch_even_when_words_are_present(self):
        async def mismatch(pcm, end, playback):
            return {'text':'untrusted', 'rejected':True} if end else {}
        self.engine.feed = mismatch
        await self.start()
        await self.send('input_audio_buffer.append', audio=sample(200))
        await self.send('input_audio_buffer.commit')
        self.assertEqual((await self.read())['type'], 'error')
        await self.send('response.create')
        self.assertEqual((await self.read())['type'], 'error')
        self.assertFalse(self.engine.answers)


class RenderingTests(unittest.IsolatedAsyncioTestCase):
    async def test_cancelled_talker_cannot_start_a_late_renderer(self):
        from threading import Event
        from unittest.mock import AsyncMock, patch

        release = Event()
        started = Event()
        ended = Event()
        voice = AsyncMock()

        def delayed(question, prepare, resolver):
            started.set()
            release.wait(2)
            prepare("This must never be spoken.")
            ended.set()
            return {"text": "This must never be spoken. More."}

        with patch.object(provider.api, "talk", delayed):
            job = asyncio.create_task(provider.live.phrase_reply(None, voice, None))
            self.assertTrue(await asyncio.to_thread(started.wait, 1))
            job.cancel()
            with self.assertRaises(asyncio.CancelledError):
                await job
            release.set()
            self.assertTrue(await asyncio.to_thread(ended.wait, 1))
            await asyncio.sleep(0)
            voice.render.assert_not_called()
