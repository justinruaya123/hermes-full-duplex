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
    set_project = provider.Speech.set_project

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

    async def test_real_session_prepares_response_hooks_off_the_socket_loop(self):
        from threading import Event
        from unittest.mock import patch

        started, release = Event(), Event()
        self.engine = provider.Speech("test", "model")

        def prepare(*args):
            started.set()
            release.wait(3)

        with patch.object(provider.live, "warm_session", side_effect=prepare) as warm:
            try:
                await self.start()
                self.assertTrue(await asyncio.to_thread(started.wait, 1))
                await self.send("input_audio_buffer.clear")
                await self.until("input_audio_buffer.cleared")
                warm.assert_called_once()
            finally:
                release.set()

    async def test_slow_decoder_drains_burst_in_order_before_commit(self):
        await self.start()
        started, resume = asyncio.Event(), asyncio.Event()
        frames = []

        async def delayed(pcm, end, playback):
            started.set()
            await resume.wait()
            frames.append((bytes(pcm), end))
            return await Fixture.feed(self.engine, pcm, end, playback)

        self.engine.feed = delayed
        for i in range(48):
            block = bytes([i, 0]) * 960
            await self.send('input_audio_buffer.append', audio=base64.b64encode(block).decode())
        await self.send('input_audio_buffer.commit')
        await asyncio.wait_for(started.wait(), 1)
        await asyncio.sleep(.06)
        resume.set()
        await self.until('conversation.item.input_audio_transcription.completed')
        self.assertEqual([p[100] for p, end in frames if not end], list(range(0, 48, 4)))
        self.assertTrue(frames[-1][1])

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

    async def test_prepared_whole_answer_never_renders_an_empty_tail(self):
        from unittest.mock import AsyncMock

        await self.start()
        line = 'Seven days.'
        wav = await self.engine.render(line)
        self.engine.answer = AsyncMock(return_value={'text': line, 'lead': {'text': line, 'audio': wav}})
        self.engine.render = AsyncMock(side_effect=AssertionError('duplicate render'))
        await self.send('input_audio_buffer.append', audio=sample(320))
        await self.send('input_audio_buffer.commit')
        await self.until('conversation.item.input_audio_transcription.completed')
        await self.send('response.create')
        events = await self.until('response.done')
        self.engine.render.assert_not_awaited()
        self.assertEqual(events[-1]['response']['status'], 'completed')
        self.assertEqual([e['delta'] for e in events if e['type'] == 'response.output_audio_transcript.delta'],
                         [line])

    async def test_prepared_opening_keeps_every_word_and_renders_only_the_tail(self):
        from unittest.mock import AsyncMock

        await self.start()
        lead = 'Clouds look white from the ground'
        rest = 'because the droplets scatter light.'
        line = lead + ' ' + rest
        wav = await self.engine.render(lead)
        self.engine.answer = AsyncMock(return_value={'text': line, 'lead': {'text': lead, 'audio': wav}})
        self.engine.render = AsyncMock(return_value=wav)
        await self.send('input_audio_buffer.append', audio=sample(320))
        await self.send('input_audio_buffer.commit')
        await self.until('conversation.item.input_audio_transcription.completed')
        await self.send('response.create')
        events = await self.until('response.done')
        self.engine.render.assert_awaited_once_with(rest)
        self.assertEqual(events[-1]['response']['status'], 'completed')
        self.assertEqual(''.join(e['delta'] for e in events
                                 if e['type'] == 'response.output_audio_transcript.delta'), line)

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

    async def test_auto_turn_discards_a_changed_speaker_then_accepts_the_next_owner(self):
        await self.start(auto=True)
        started = False

        async def mismatch(pcm, end, playback):
            nonlocal started
            if started:
                return {'rejected': True, 'text': 'Stop task.'}
            started = True
            return {'verified': True, 'partial': 'Can you'}

        self.engine.feed = mismatch
        await self.send('input_audio_buffer.append', audio=sample(320))
        await self.until('conversation.item.input_audio_transcription.failed')
        self.assertFalse(self.engine.answers)
        self.engine.feed = Fixture.feed.__get__(self.engine)
        self.engine.pause = True
        await self.send('input_audio_buffer.append', audio=sample())
        await self.until('response.done')
        self.assertEqual(self.engine.answers, [self.engine.final])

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
    async def test_truncated_stop_cannot_publish_even_an_already_rendered_answer(self):
        from types import SimpleNamespace as NS
        from threading import Event
        from unittest.mock import AsyncMock, patch

        rendered = Event()
        preview = AsyncMock()
        voice = AsyncMock()

        async def render(text):
            rendered.set()
            return 'private audio'

        voice.render.side_effect = render

        def tokens():
            yield NS(choices=[NS(delta=NS(content='{"say":"Seven days."}'), finish_reason=None)])
            self.assertTrue(rendered.wait(1))
            yield NS(choices=[NS(delta=NS(content=None), finish_reason="length")])

        def talk(question, prepare, resolve):
            return {'text': provider.api.stream_spoken(tokens(), "", prepare)}

        with patch.object(provider.api, 'talk', talk), self.assertRaises(ValueError):
            await provider.live.phrase_reply(None, voice, None, preview)
        preview.assert_not_awaited()

    async def test_prepared_audio_requires_validated_exact_text(self):
        from unittest.mock import AsyncMock, patch

        for answer in ('Yellow.', 'Yellowish.', '[[CHAT]]'):
            voice = AsyncMock()
            voice.render.return_value = 'audio'

            def talk(question, prepare, resolve):
                prepare('Yellow.')
                return {'route': 'chat'} if answer == '[[CHAT]]' else {'text': answer}

            with patch.object(provider.api, 'talk', talk):
                reply = await provider.live.phrase_reply(None, voice, None)
            self.assertEqual('lead' in reply, answer == 'Yellow.')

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


class HandoffTests(unittest.IsolatedAsyncioTestCase):
    asyncSetUp = ProviderTests.asyncSetUp
    start = ProviderTests.start
    send = ProviderTests.send
    read = ProviderTests.read
    until = ProviderTests.until

    async def request(self):
        await self.start(auto=True)
        self.engine.pause = True
        self.engine.final = 'Update the task. Use vegetables instead of fruit.'
        await self.send('session.update', session={'tools': [provider.HANDOFF]})
        self.assertEqual((await self.read())['session']['tools'], [provider.HANDOFF])
        await self.send('input_audio_buffer.append', audio=sample())
        events = await self.until('response.done')
        call, = events[-1]['response']['output']
        self.assertEqual(call['type'], 'function_call')
        self.assertEqual(json.loads(call['arguments']), {'text': self.engine.final})
        self.assertFalse(self.engine.answers)
        self.assertEqual(events[-2]['item'], call)
        return call['call_id']

    async def report(self, cid, state='completed', text='Three vegetables are ready.'):
        await self.send('conversation.item.create', item={
            'type': 'function_call_output', 'call_id': cid,
            'output': json.dumps({'state': state, 'text': text})})

    async def test_exactly_one_result_and_one_spoken_update(self):
        cid = await self.request()
        spoken = []

        async def update(state, text):
            spoken.append((state, text))
            return {'text': 'The vegetables are ready.'}

        self.engine.update = update
        await self.report('call_other')
        self.assertEqual((await self.read())['type'], 'error')
        await self.report(cid)
        await self.until('conversation.item.done')
        await self.report(cid)
        self.assertEqual((await self.read())['type'], 'error')
        await self.send('response.create')
        events = await self.until('response.done')
        self.assertEqual(len(spoken), 1)
        self.assertEqual(events[-1]['response']['status'], 'completed')
        self.assertIn('response.output_audio.delta', {e['type'] for e in events})
        await self.report(cid)
        self.assertEqual((await self.read())['type'], 'error')

    async def test_approval_cannot_execute_and_scope_ends_with_socket(self):
        cid = await self.request()
        for state in ('approved', 'running', 'execute'):
            await self.report(cid, state)
            self.assertEqual((await self.read())['type'], 'error')
        await self.report(cid, 'approval_required', 'Check the project first.')
        await self.until('conversation.item.done')
        await self.ws.close()
        await self.start()
        await self.report(cid)
        self.assertEqual((await self.read())['type'], 'error')
        await self.send('response.create')
        self.assertEqual((await self.read())['type'], 'error')

    async def test_speech_stop_does_not_cancel_job(self):
        cid = await self.request()
        self.engine.final = 'Stop.'
        await self.send('input_audio_buffer.append', audio=sample())
        await self.until('conversation.item.input_audio_transcription.completed')
        await self.report(cid, 'cancelled', '')
        await self.until('conversation.item.done')
        await self.send('response.create')
        self.assertEqual((await self.read())['type'], 'error')

    async def test_voice_only_does_not_offer_actions(self):
        await self.start(auto=True)
        self.engine.pause = True

        async def route(*args):
            return {'route': 'chat'}

        self.engine.answer = route
        await self.send('input_audio_buffer.append', audio=sample())
        while (event := await self.read())['type'] != 'error':
            self.assertNotIn('function_call', str(event))
        self.assertEqual(event['error']['code'], 'agent_delegation_required')

    async def test_stop_does_not_resume_a_draft_on_the_next_question(self):
        await self.start(auto=True)
        self.engine.pause = True
        await self.send('input_audio_buffer.append', audio=sample())
        await self.until('response.output_audio.delta')
        self.engine.final = 'Stop.'
        await self.send('input_audio_buffer.append', audio=sample())
        await self.until('conversation.item.input_audio_transcription.completed')
        self.engine.final = 'What color?'
        await self.send('input_audio_buffer.append', audio=sample())
        await self.until('response.output_audio.delta')
        self.assertIsNone(self.engine.interrupted)
        self.assertEqual(len(self.engine.history), 1)

    async def test_public_short_answer_does_not_need_another_model_call(self):
        speech = provider.Speech("test", "qwen")
        from unittest.mock import patch
        with patch.object(provider.api, 'require_enabled'), patch.object(
                provider.live, 'phrase_reply', return_value={'text': 'brief'}) as brief:
            self.assertEqual(await speech.update('completed', 'Your guide is ready.'),
                             {'text': 'Your guide is ready.'})
            brief.assert_not_called()
            self.assertEqual(await speech.update('completed', 'ERROR: file.py'), {'text': 'brief'})
            brief.assert_awaited_once()

    async def test_update_waits_behind_a_quick_reply(self):
        from unittest.mock import AsyncMock
        cid = await self.request()
        self.engine.update = AsyncMock(return_value={'text': 'Three vegetables.'})
        self.engine.final = 'How many days?'
        await self.send('input_audio_buffer.append', audio=sample())
        await self.until('response.output_audio.delta')
        await self.report(cid)
        await self.until('conversation.item.done')
        await self.send('response.create')
        first = (await self.until('response.done'))[-1]['response']
        second = (await self.until('response.done'))[-1]['response']
        self.assertNotEqual(first['id'], second['id'])
        self.assertEqual(second['output'][0]['content'][0]['transcript'], 'Three vegetables.')
        self.engine.update.assert_awaited_once()

    async def test_short_stop_holds_output_until_verdict_then_resumes_noncommand(self):
        await self.start(auto=True)
        self.engine.pause = True
        await self.send('input_audio_buffer.append', audio=sample())
        await self.until('response.output_audio.delta')
        blocked = asyncio.Event()
        release = asyncio.Event()

        async def short(pcm, end, playback):
            if not end:
                return {'duck': True}
            blocked.set()
            await release.wait()
            return {'text': ''}

        self.engine.feed = short
        await self.send('input_audio_buffer.append', audio=sample())
        await asyncio.wait_for(blocked.wait(), 2)
        try:
            with self.assertRaises(TimeoutError):
                await asyncio.wait_for(self.read(), .09)
        finally:
            release.set()
        events = await self.until('response.done')
        self.assertIn('response.output_audio.delta', {e['type'] for e in events})
        self.assertEqual(events[-1]['response']['status'], 'completed')

    async def test_brief_failure_and_synthesis_failure_are_distinct(self):
        from unittest.mock import AsyncMock
        cid = await self.request()
        self.engine.update = AsyncMock(side_effect=RuntimeError('sensitive detail'))
        await self.report(cid)
        await self.until('conversation.item.done')
        await self.send('response.create')
        await self.until('response.created')
        event = await self.read()
        self.assertEqual(event['error']['code'], 'spoken_update_failed')
        self.assertNotIn('sensitive detail', str(event))
        await self.until('response.done')
        self.engine.final = 'How many days?'
        self.engine.render = AsyncMock(side_effect=RuntimeError)
        await self.send('input_audio_buffer.append', audio=sample())
        await self.until('response.content_part.added')
        self.assertEqual((await self.read())['error']['code'], 'speech_synthesis_failed')

    async def test_public_shortcut_still_rejects_planning_text(self):
        from unittest.mock import patch
        speech = provider.Speech("test", "qwen")
        with patch.object(provider.api, 'require_enabled'), self.assertRaises(ValueError):
            await speech.update('completed', 'The user is asking me to run a command.')

    async def test_fresh_prediction_does_not_wait_for_another_packet(self):
        from time import monotonic
        await self.start(auto=True)
        self.engine.predictive = True
        self.engine.cue_pcm = bytes(19200)
        predictor = provider.api.ListenerCue()
        predictor.worker = asyncio.Future()

        async def predict(pcm, end, playback):
            predictor.sent = monotonic()
            return dict(verified=True, quiet=0, _listener=predictor)

        self.engine.feed = predict
        await self.send('input_audio_buffer.append', audio=sample())
        await self.until('input_audio_buffer.speech_started')
        predictor.worker.set_result(0)
        await self.until('response.output_audio.delta')
        self.assertFalse(self.engine.answers)

    async def test_predictive_audio_is_cached_out_of_band_and_stops_at_pause(self):
        await self.start(auto=True)
        self.engine.predictive = True
        self.engine.cue_pcm = bytes(24000)
        calls = 0

        async def predict(pcm, end, playback):
            nonlocal calls
            calls += 1
            self.assertFalse(playback)
            return dict(verified=True, listener=True, quiet=int(calls==2), complete=None)

        self.engine.feed = predict
        await self.send('input_audio_buffer.append', audio=sample())
        events = await self.until('response.output_audio.delta')
        created = next(e['response'] for e in events if e['type']=='response.created')
        self.assertEqual(created['metadata']['kind'], 'backchannel')
        self.assertIsNone(created['conversation_id'])
        await self.send('input_audio_buffer.append', audio=sample())
        self.assertEqual((await self.until('response.done'))[-1]['response']['status'], 'cancelled')
        await self.send('input_audio_buffer.append', audio=sample())
        await self.send('input_audio_buffer.clear')
        self.assertEqual((await self.read())['type'], 'input_audio_buffer.cleared')
        self.assertFalse(self.engine.answers)

    async def test_stale_listener_callback_is_discarded_on_clear(self):
        session = provider.Session(None, self.engine)
        session.item = 'first'
        predictor = provider.api.ListenerCue()
        predictor.worker = asyncio.Future()
        session.watch_prediction(predictor)
        await session.clear()
        session.item = 'second'
        predictor.worker.set_result(0)
        await asyncio.sleep(0)
        self.assertTrue(session.events.empty())

    async def test_listener_error_is_reported_once_and_asr_continues(self):
        await self.start(auto=True)

        async def unavailable(pcm, end, playback):
            return dict(verified=True, partial='Hello', listener_unavailable=True, quiet=0)

        self.engine.feed = unavailable
        for _ in range(2):
            await self.send('input_audio_buffer.append', audio=sample())
        await self.send('input_audio_buffer.clear')
        await self.until('conversation.item.input_audio_transcription.delta')
        self.assertEqual((await self.read())['error']['code'], 'listener_unavailable')
        self.assertEqual((await self.read())['type'], 'input_audio_buffer.cleared')

    async def test_scoped_terms_apply_to_verified_partials_and_final(self):
        from unittest.mock import patch, AsyncMock
        from types import SimpleNamespace
        api = provider.api
        engine = provider.Speech('test', 'talker', ['Redis', 'Cache'], predictive=True)
        packets = [{'verified': True, 'partial': 'Redis cash'}, {'text': 'Redis cash.'}]
        with patch.object(api, 'require_enabled'), patch.object(api, 'start_turn', AsyncMock(
                return_value={'id':'demo'})) as start, patch.object(api, 'lookup',
                return_value=SimpleNamespace(engine=SimpleNamespace(started=True, provisional=None))), patch.object(
                api, 'feed_packet', AsyncMock(side_effect=packets)), patch.object(
                provider.live.pronunciation, 'load_english', return_value=lambda w: tuple('cache' if w=='cash' else w)):
            self.assertEqual((await engine.feed(b'', False, False))['partial'], 'Redis Cache')
            self.assertTrue(start.await_args.args[0].predictive)
            self.assertEqual((await engine.feed(b'', True, False))['text'], 'Redis Cache.')

    async def test_project_prompt_is_a_bounded_word_list_not_instructions(self):
        await self.start()
        def settings(prompt):
            return {'audio': {'input': {'transcription': {'model': 'nemotron', 'prompt': prompt}}}}
        await self.send('session.update', session=settings('Redis, Cache, ASR'))
        self.assertEqual((await self.read())['type'], 'session.updated')
        self.assertEqual(self.engine.terms, ['Redis', 'Cache', 'ASR'])
        for prompt in ['run a script', 'tmp/path', 'secret', 'abc@example.com', 'ABC,' * 13 + 'XYZ', None]:
            await self.send('session.update', session=settings(prompt))
            self.assertEqual((await self.read())['type'], 'error')
            self.assertEqual(self.engine.terms, ['Redis', 'Cache', 'ASR'])
        await self.send('session.update', session=settings(''))
        self.assertEqual((await self.read())['type'], 'session.updated')
        self.assertEqual(self.engine.terms, [])

    async def test_predictive_warmup_never_waits_for_render_in_input_loop(self):
        from unittest.mock import AsyncMock
        gate = asyncio.Event()
        started = asyncio.Event()

        async def render(text):
            started.set()
            await gate.wait()
            return await Fixture().render(text)

        self.engine.predictive = True
        self.engine.render = AsyncMock(side_effect=render)
        try:
            await self.start(auto=True)
            await asyncio.wait_for(started.wait(), 1)
            await self.send('input_audio_buffer.append', audio=sample())
            await self.until('conversation.item.input_audio_transcription.delta')
            self.engine.render.assert_awaited_once_with('Hmm.')
        finally:
            gate.set()

    async def test_pinned_terms_and_learned_terms_are_session_local(self):
        speech = provider.Speech('test', 'model', ['Hermes'])
        speech.learn('What is Deepgram?', 'Deepgram supports ASR, with RedisCache as an example.')
        self.assertIn('Deepgram', speech.terms)
        self.assertIn('ASR', speech.terms)
        speech.learn('Check a misheard name spelled Qwinn.', 'Okay.')
        self.assertIn('Qwinn', speech.terms)
        speech.learn('Try BadGuess', 'The password is Hidden12345. Use /var/Filenames instead.')
        self.assertNotIn('BadGuess', speech.terms)
        self.assertNotIn('Hidden12345', speech.terms)
        self.assertNotIn('Filenames', speech.terms)
        self.assertLessEqual(len(speech.terms), 12)
        self.assertEqual(provider.Speech('test', 'model').terms, [])

class PersonalVocabularyTests(unittest.TestCase):
    def test_user_correction_is_local_and_reset_replaces_learned_evidence(self):
        speech = provider.Speech('test', 'test', ['Hermes'])
        speech.learn('I meant Parakeet, not Paragate.', 'Okay.')
        self.assertEqual(speech.corrections, [('Paragate', 'Parakeet')])
        self.assertEqual(speech.terms[:2], ['Hermes', 'Parakeet'])
        self.assertFalse(provider.Speech('test', 'test').corrections)
        speech.set_project(['Freefall'], [])
        speech.learn('Test', 'Okay.')
        self.assertNotIn('Parakeet', speech.terms)
        self.assertFalse(speech.corrections)

    def test_bounded_learning_does_not_store_credentials_or_crowd_out_pinned_terms(self):
        speech = provider.Speech('test', 'test', ['Hermes'])
        speech.learn('My password is spelled HiddenWord.', 'The password is HiddenWord.')
        self.assertNotIn('HiddenWord', str(speech.evidence))
        for i in range(18):
            speech.learn(f'Is it Version{i}?', f'Version{i} supports MLX and ASR.')
        self.assertEqual(len(speech.evidence), 24)
        self.assertEqual(speech.terms[0], 'Hermes')
        self.assertEqual(len(speech.terms), 12)
        self.assertNotIn('Version0', speech.terms)


class CadenceTests(unittest.IsolatedAsyncioTestCase):

    async def test_isolated_caption_can_use_next_wire_frame_without_splitting_backlog(self):
        from unittest.mock import AsyncMock
        for queued in (False, True):
            engine = Fixture()
            session = provider.Session(None, engine)
            session.emit = AsyncMock()
            session.convert = lambda b: b
            engine.feed = AsyncMock(side_effect=[
                dict(verified=True, quiet=0, _isolating=True),
                dict(verified=True, quiet=0, partial="Hi"),
                dict(verified=True, quiet=0, partial="Hi"),
            ])
            audio = bytes(range(256)) * 60
            await session.append(audio[:7680])
            if queued:
                session.events.put_nowait({"type": "input_audio_buffer.append"})
            await session.append(audio[7680:9600])
            self.assertEqual(session.preview, "" if queued else "Hi")
            await session.append(audio[9600:])
            chunks = [call.args[0] for call in engine.feed.await_args_list]
            self.assertEqual(list(map(len, chunks)), [7680, 7680] if queued else [7680, 1920, 5760])
            self.assertEqual(b"".join(chunks), audio)
            self.assertEqual(session.clock, len(audio)//2)
            await session.clear()
            await session.append(bytes(1920))
            self.assertFalse(session.preview)

    async def test_isolation_skips_only_backlogged_packet_then_probes_before_next_boundary(self):
        from unittest.mock import AsyncMock
        session = provider.Session(None, Fixture())
        session.emit = AsyncMock()
        session.convert = lambda b: b
        session.engine.feed = AsyncMock(return_value=dict(verified=True, quiet=0, _isolating=True))
        await session.append(bytes(7680))
        await session.append(bytes(7680))
        for _ in range(12):
            await session.append(bytes(1920))
        sizes = [len(call.args[0]) for call in session.engine.feed.await_args_list]
        self.assertEqual(sizes, [7680, 7680, 1920, 3840, 3840, 5760, 7680])
        self.assertEqual(session.clock, 19200)
        self.assertFalse(session.buffer)

    async def test_verified_first_caption_uses_half_feed_then_rejoins_clock(self):
        from unittest.mock import AsyncMock
        engine = Fixture()
        session = provider.Session(None, engine)
        session.emit = AsyncMock()
        session.convert = lambda b: b
        chunks = []

        async def feed(pcm, end, playback):
            chunks.append(pcm)
            return dict(verified=True, quiet=0, partial="Hi" if len(chunks) >= 2 else "")

        engine.feed = feed
        audio = bytes(range(256)) * 90
        for i in range(0, len(audio), 1920):
            await session.append(audio[i:i+1920])
        self.assertEqual([len(b) for b in chunks], [7680, 3840, 3840, 7680])
        self.assertEqual(b''.join(chunks), audio)
        self.assertEqual(session.clock, len(audio)//2)
        self.assertEqual(session.preview, 'Hi')
        await session.clear()
        await session.append(bytes(3840))
        self.assertEqual(len(chunks), 4)

    async def test_no_split_for_manual_remote_backlogged_and_unverified_input(self):
        from unittest.mock import AsyncMock
        for case in ('manual', 'remote', 'backlog', 'unverified', 'quiet'):
            engine = Fixture()
            engine.asr = 'titan-eou' if case == 'remote' else 'nemotron'
            session = provider.Session(None, engine)
            session.auto = case != 'manual'
            session.emit = AsyncMock()
            engine.feed = AsyncMock(return_value=dict(verified=case != 'unverified',
                                                       quiet=int(case == 'quiet')))
            await session.append(bytes(7680))
            if case == 'backlog':
                await session.append(bytes(7680))
            else:
                await session.append(bytes(3840))
                self.assertEqual(engine.feed.await_count, 1)
                await session.append(bytes(3840))
            self.assertEqual(engine.feed.await_count, 2)

    async def test_empty_partials_cannot_keep_requesting_small_feeds(self):
        from unittest.mock import AsyncMock
        engine = Fixture()
        engine.feed = AsyncMock(return_value=dict(verified=True, quiet=0))
        session = provider.Session(None, engine)
        session.emit = AsyncMock()
        session.convert = lambda b: b
        for _ in range(10):
            await session.append(bytes(3840))
        self.assertEqual([len(args[0][0]) for args in engine.feed.await_args_list],
                         [7680, 3840, 3840, 3840, 3840, 3840, 3840, 7680])
        self.assertEqual(session.clock, 19200)
        self.assertFalse(session.buffer)

    async def test_semantic_deadline_uses_fresh_audio_and_honors_holds(self):
        from unittest.mock import AsyncMock
        for resumed, target in [(False, 10), (True, 10), (False, 40)]:
            session = provider.Session(None, Fixture())
            session.emit = AsyncMock()
            session.convert = lambda b: b
            session.commit = AsyncMock()
            session.engine.feed = AsyncMock(side_effect=[
                dict(verified=True, quiet=9, complete=True, target=target, partial="The answer is five"),
                dict(verified=True, quiet=0 if resumed else 10, complete=None if resumed else True, target=target),
            ])
            await session.append(bytes(7680))
            await session.append(bytes(1920))
            self.assertEqual(session.commit.await_count, int(not resumed and target == 10))

    async def test_known_pause_rechecks_only_remaining_frames_and_allows_resumption(self):
        from unittest.mock import AsyncMock
        for resumed in (True, False):
            session = provider.Session(None, Fixture())
            session.emit = AsyncMock()
            session.convert = lambda b: b
            session.commit = AsyncMock()
            session.engine.feed = AsyncMock(side_effect=[
                dict(verified=True, quiet=12, complete=True, partial='Hi'),
                dict(verified=True, quiet=0 if resumed else 14, complete=None if resumed else True),
            ])
            await session.append(bytes(7680))
            await session.append(bytes(3840))
            self.assertEqual(session.engine.feed.await_count, 2)
            self.assertEqual(session.commit.await_count, int(not resumed))
            self.assertEqual(session.clock, 3840 + 1920)

    async def test_half_feeds_preserve_continuous_resampling_across_uneven_appends(self):
        from unittest.mock import AsyncMock
        engine = Fixture()
        engine.feed = AsyncMock(return_value=dict(verified=True, quiet=0))
        session = provider.Session(None, engine)
        session.emit = AsyncMock()
        audio = bytes(range(256)) * 120
        for offset in range(0, len(audio), 1060):
            await session.append(audio[offset:offset+1060])
        actual = b''.join(call.args[0] for call in engine.feed.await_args_list)
        reference = provider.Session(None, Fixture())
        self.assertEqual(actual + session.convert(None),
                         reference.convert(audio) + reference.convert(None))
        self.assertFalse(session.buffer)

    async def test_pause_probe_requires_verified_verdict_and_keeps_long_pause_limit(self):
        from unittest.mock import AsyncMock
        for verified, complete, quiet, expected in [
            (True, None, 38, False), (False, True, 12, False),
            (True, False, 12, False), (True, False, 38, True),
        ]:
            session = provider.Session(None, Fixture())
            session.emit = AsyncMock()
            session.commit = AsyncMock()
            session.engine.feed = AsyncMock(side_effect=[
                dict(verified=True, quiet=0, partial='Hi'),
                dict(verified=verified, quiet=quiet, complete=complete),
                dict(verified=True, quiet=40, complete=False),
            ])
            await session.append(bytes(15360))
            await session.append(bytes(3840))
            self.assertEqual(session.engine.feed.await_count, 2 + expected)
            self.assertEqual(session.commit.await_count, int(expected))

    async def test_scored_pause_uses_next_client_boundary_without_early_commit(self):
        from unittest.mock import AsyncMock
        for remaining in (1, 2, 3, 4):
            for resumed in (False, True):
                session = provider.Session(None, Fixture())
                session.convert = lambda b: b
                session.emit = AsyncMock()
                session.commit = AsyncMock()
                session.engine.feed = AsyncMock(side_effect=[
                    dict(verified=True, quiet=14-remaining, complete=True, partial='Hi'),
                    dict(verified=True, quiet=0 if resumed else 14, complete=None if resumed else True),
                ])
                await session.append(bytes(7680))
                await session.append(bytes(1920 * remaining - 2))
                self.assertEqual(session.engine.feed.await_count, 1)
                await session.append(bytes(2))
                self.assertEqual(session.engine.feed.await_count, 2)
                self.assertEqual(session.commit.await_count, int(not resumed))
                self.assertEqual(session.clock, 3840 + 960 * remaining)
                self.assertFalse(session.buffer)

    async def test_cleared_pause_cannot_shorten_next_turn_or_split_backlog(self):
        from unittest.mock import AsyncMock
        for clear in (False, True):
            session = provider.Session(None, Fixture())
            session.convert = lambda b: b
            session.emit = AsyncMock()
            session.engine.feed = AsyncMock(return_value=dict(verified=True, quiet=13, complete=True))
            await session.append(bytes(7680))
            if clear:
                await session.clear()
                await session.append(bytes(1920))
                self.assertEqual(session.engine.feed.await_count, 1)
                await session.append(bytes(5760))
            else:
                await session.append(bytes(7680))
            self.assertEqual(len(session.engine.feed.await_args.args[0]), 7680)
