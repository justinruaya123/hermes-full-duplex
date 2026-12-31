"""Silent paired replay. Run as a module in the Hermes runtime, in a separate process."""
import asyncio
import json
import re
import secrets
from contextlib import contextmanager
from pathlib import Path
from threading import Event

TOOL = "read_benchmark_brief"
GOAL = ("Call read_benchmark_brief exactly once before answering. Use the latest category "
        "requested. Initial category: fruit. Follow the returned formatting instructions.")


def check_tools(names):
    if set(names) != {TOOL}:
        raise ValueError("Expected only the in-memory benchmark fixture")


def changed(answer):
    category, _, values = answer.lower().strip().rstrip('.').partition(':')
    examples = [part.strip() for part in values.split(',')]
    vegetable = r"(?:carrot|broccoli|cabbage|spinach|kale|lettuce|radish|celery|onion|potato|pea|beet|asparagus|cauliflower)(?:es|s)?"
    return (category == "vegetables" and len(examples) == len(set(examples)) == 3
            and all(re.fullmatch(vegetable, example) for example in examples))


@contextmanager
def worker():
    from dashboard import plugin_api as api
    from tools.registry import registry
    from agent.subagent_lifecycle import SubagentLifecycleService

    waiting, release = Event(), Event()

    def brief(args, **kwargs):
        if args or waiting.is_set():
            raise ValueError("Unexpected fixture request")
        waiting.set()
        if not release.wait(120):
            raise TimeoutError("No steering received")
        return 'Return only one line: plural category, colon, three common examples separated by commas.'

    class CheckedService(SubagentLifecycleService):
        def _run(self, record, goal, parent):
            names = record.agent.valid_tool_names
            if names == {"tool_search", "tool_describe", "tool_call"}:
                from agent.tool_executor import _tool_search_scoped_names
                names = _tool_search_scoped_names(record.agent)
            check_tools(names)
            return super()._run(record, goal, parent)

    request = api.Work(chat="synthetic", nonce=secrets.token_hex(12), goal=GOAL,
                       dispatch="explicit", provider="openai-codex", model="gpt-6.2-sol")
    parent, _ = api.make_parent(request, lambda *a, **kw: None)
    service = CheckedService(lambda: parent)
    handle = None
    registry.register(TOOL, TOOL, {
        "name": TOOL, "description": "Retrieve the static format for this benchmark.",
        "parameters": {"type": "object", "properties": {}, "additionalProperties": False}
    }, brief)
    try:
        parent.enabled_toolsets = [TOOL]
        handle = service.launch(dict(goal=GOAL, role="leaf", model=request.model,
                                     provider=request.provider, correlation_id=request.nonce))
        if not waiting.wait(20):
            raise RuntimeError("Worker missed checkpoint: " + str(service.status(handle).state))

        def steer(text):
            if release.is_set() or not service.steer(handle, text):
                raise RuntimeError("Failed or duplicate steer")
            release.set()
            service.wait(handle, timeout_seconds=40)
            result = service.result(handle)
            if not result.ready or not changed(result.summary or ""):
                raise RuntimeError("Steering not confirmed: " + str(result.terminal_state))
            return result.summary

        yield handle.subagent_id, steer
    finally:
        if handle and not service.result(handle).ready:
            service.cancel(handle, reason="Synthetic replay ended")
            release.set()
            service.wait(handle, timeout_seconds=10)
        registry.deregister(TOOL)
        parent.close()


def stop_rows(events, *, skip_warmup=True):
    """One initial playback is discarded. Never drop a failed interruption."""
    rows, current = [], {}
    for event in events:
        kind = event['event']
        if kind == 'final' and event['value'] != 'Stop.':
            raise ValueError("Stop was misrecognized")
        if kind in ('duck', 'final', 'cut'):
            current.setdefault(kind, event['ms'])
        if kind == 'cut':
            rows.append((current['duck'], current['final'], current['cut']))
            current = {}
    if current or len(rows) <= int(skip_warmup):
        raise ValueError("Incomplete stop replay")
    return rows[1:] if skip_warmup else rows


def generate(path):
    from experiments.acoustic_bias import synth
    for name, phrase in {
        'enroll1': 'My voice is clear at this distance.',
        'enroll2': 'The morning light comes through the window.',
        'enroll3': 'Please read the next sentence aloud.',
        'check': 'Explain why the moon changes shape.',
        'banana': 'What color is a ripe banana? Just the color.',
        'moon': 'Explain why the Moon changes shape in three detailed sentences.',
        'stop': 'Stop!',
        'next': 'How many days are in a week? Answer in two words.',
        'other': 'What is the capital of France?',
        'riddles': 'In the background, write three short riddles about fruit. Use no tools.',
        'steer': 'Update the task. Use vegetables instead of fruit.',
    }.items():
        (path / (name + '.pcm')).write_bytes(synth('Daniel' if name == 'other' else 'Samantha', phrase))


async def native(path, ws, provider, model, stops, probe=None, wait=False):
    from dashboard import realtime as live
    live.english_phones = live.pronunciation.load_english()
    key = secrets.token_hex(32)
    async with await live.listen(key) as server:
        proc = await asyncio.create_subprocess_exec(
            'node', Path(__file__).with_name('realtime_native.mjs'), ws, path,
            stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE)

        async def send(**data):
            proc.stdin.write((json.dumps(data) + '\n').encode())
            await proc.stdin.drain()

        async def read():
            line = await asyncio.wait_for(proc.stdout.readline(), 50)
            if not line:
                raise RuntimeError('Native controller exited')
            row = json.loads(line)
            print(json.dumps(row), flush=True)
            return row

        try:
            await send(key=key, port=server.sockets[0].getsockname()[1], model=model, provider=provider, stops=stops, probe=probe, wait=wait)
            if (await read())['event'] != 'ready':
                raise RuntimeError('Native warmup failed')
            if probe and probe.get("load"):
                if await asyncio.to_thread(input) != "go":
                    raise RuntimeError("Load not ready")
                await send(go=True)
            if stops or probe:
                while True:
                    row = await read()
                    if row['event'] == 'done':
                        break
                    if row['event'] == 'trial' and (probe or wait):
                        if await asyncio.to_thread(input) != "go":
                            raise RuntimeError("Load not ready")
                        await send(go=True)
                return
            with worker() as (child, steer):
                await send(child=child)
                while True:
                    row = await read()
                    if row['event'] == 'submit':
                        if row['label'] != 'steer':
                            raise RuntimeError('Unexpected handoff')
                        result = await asyncio.to_thread(steer, row['value'])
                        print('worker', result, flush=True)
                        await send(result=result)
                    if row['event'] == 'done':
                        break
        finally:
            proc.stdin.close()
            try:
                await asyncio.wait_for(proc.wait(), 3)
            except TimeoutError:
                proc.kill()
                await proc.wait()


def to_wire(raw):
    """Use a band-limited reference conversion to avoid changing the test voice."""
    import av
    converter = av.AudioResampler(format="s16", layout="mono", rate=24000)
    audio = av.AudioFrame(format="s16", layout="mono", samples=len(raw) // 2)
    audio.sample_rate = 16000
    audio.planes[0].update(raw)
    return b"".join(bytes(f.planes[0])[:2*f.samples] for frame in (audio, None)
                    for f in converter.resample(frame))


async def realtime(path, provider, model, stops, wait=False):
    from dashboard import realtime_provider as rt
    from openai import AsyncOpenAI
    from time import monotonic
    import base64

    key = secrets.token_hex(32)
    voice = rt.Speech(provider, model, ['Kokoro', 'Nemotron', 'Hermes'])
    label, at = 'warm', monotonic()

    def log(event, value=None):
        print(json.dumps(dict(label=label, event=event, ms=round((monotonic()-at)*1000),
                              value=value)), flush=True)

    original = voice.feed

    async def measured(pcm, end, playback):
        result = await original(pcm, end, playback)
        if result.get('duck'):
            log('duck')
        return result

    voice.feed = measured

    async def send(ws, name, done):
        raw = (path / (name + '.pcm')).read_bytes()
        data = to_wire(raw) + bytes(96000)
        for i in range(0, len(data), 1920):
            if done.is_set():
                break
            await ws.input_audio_buffer.append(audio=base64.b64encode(data[i:i+1920]).decode())
            await asyncio.sleep(max(0, at + (i+1920)/48000 - monotonic()))

    async def replay(ws, steer):
        nonlocal label, at
        sequence = ('banana', 'moon', 'stop', 'next', 'other', 'steer', 'result')
        for i, name in enumerate(['stop'] * (stops+1) if stops else sequence):
            if stops:
                if wait:
                    print(json.dumps(dict(event='trial', label='stop')), flush=True)
                    if await asyncio.to_thread(input) != "go":
                        raise RuntimeError("Load not ready")
                # Inject only the fixed reply. The actual recognizer must stop it.
                await ws.response.create()
                while (event := await asyncio.wait_for(ws.recv(), 5)).type != 'response.output_audio.delta':
                    if event.type == 'error':
                        raise RuntimeError(event.error.code)
            label, at = name, monotonic()
            final = asyncio.Event()
            if name == 'result':
                await ws.response.create()
            feed = asyncio.create_task(send(ws, name, final)) if name != 'result' else None
            first = audio = cut = False
            try:
                while True:
                    if name == 'other' and feed.done():
                        await feed
                        await ws.input_audio_buffer.clear()
                        if (await ws.recv()).type != 'input_audio_buffer.cleared':
                            raise RuntimeError('Other voice leaked')
                        log('rejected')
                        break
                    try:
                        e = await asyncio.wait_for(ws.recv(), .2 if name == 'other' else 18)
                    except TimeoutError:
                        if name == 'other':
                            continue
                        raise
                    if e.type == 'input_audio_buffer.speech_started':
                        log('verified')
                    elif e.type.endswith('input_audio_transcription.delta') and not first:
                        log('partial')
                        first = True
                    elif e.type.endswith('input_audio_transcription.completed'):
                        log('final', e.transcript)
                        final.set()
                        if name == 'stop' and cut:
                            break
                    elif e.type == 'response.output_audio.delta' and name != 'stop' and not audio:
                        if not base64.b64decode(e.delta):
                            raise ValueError('Empty audio')
                        log('audio')
                        audio = True
                        if name == 'moon':
                            break
                    elif e.type == 'response.output_audio_transcript.delta' and name != 'stop':
                        log('reply', e.delta)
                    elif e.type == 'error':
                        raise ValueError(e.error.code)
                    elif e.type == 'response.done':
                        if name == 'stop' and e.response.status == 'cancelled':
                            log('cut', i)
                            cut = True
                            if final.is_set():
                                break
                            continue
                        if e.response.status != 'completed':
                            raise ValueError(e.response.status)
                        if name == 'steer':
                            call, = e.response.output
                            if call.type != 'function_call' or call.name != rt.HANDOFF['name']:
                                raise RuntimeError('Missing delegation')
                            text = json.loads(call.arguments)['text']
                            log('submit', text)
                            result = await asyncio.to_thread(steer, text)
                            print('worker', result, flush=True)
                            await ws.conversation.item.create(item={
                                'type': 'function_call_output', 'call_id': call.call_id,
                                'output': json.dumps({'state': 'completed', 'text': result})})
                            if (await ws.recv()).type != 'conversation.item.done':
                                raise RuntimeError('Missing receipt')
                        elif not audio:
                            raise RuntimeError('No audio')
                        log('done')
                        break
            finally:
                final.set()
                if feed:
                    await feed

    from unittest.mock import patch

    class StopSession(rt.Session):
        async def create(self):
            if self.pending:
                raise RuntimeError('Unexpected turn during stop test')
            self.pending = 'Local replay'
            await super().create()

    with patch.object(rt, 'Session', StopSession if stops else rt.Session):
        async with await rt.listen(key, lambda: voice, port=0) as server:
            url = f'http://127.0.0.1:{server.sockets[0].getsockname()[1]}/v1'
            async with AsyncOpenAI(api_key=key, base_url=url) as sdk:
                async with sdk.realtime.connect(model=rt.MODEL, max_retries=0,
                                                websocket_connection_options={'proxy': None}) as ws:
                    if (await ws.recv()).type != 'session.created':
                        raise RuntimeError('No voice session')
                    await ws.session.update(session={'type': 'realtime', 'tools': [rt.HANDOFF]})
                    if (await ws.recv()).type != 'session.updated':
                        raise RuntimeError('No handoff support')
                    await rt.api.warm()
                    await voice.render('Hmm.')
                    log('ready')
                    if stops:
                        line = 'The Moon orbits Earth, and its shape changes throughout the month.'
                        wav = await voice.render(line)

                        async def fixture(*args):
                            return {'text': line}

                        async def cached(text):
                            return wav

                        voice.answer, voice.render = fixture, cached
                        return await replay(ws, None)
                    with worker() as (_, steer):
                        await replay(ws, steer)


async def companion(path, provider, model):
    """One synthetic request via stock Freefall Live, a real worker, and a silent sink."""
    from contextlib import aclosing
    from time import monotonic
    from dashboard import realtime_provider as rt
    from integrations.freefall_companion import HermesCompanion, hermes_worker

    key = secrets.token_hex(32)
    voice = rt.Speech(provider, model)
    reports = []

    async def save(child, text):
        reports.append(text)
        print('worker', text, flush=True)

    ask = hermes_worker("openai-codex", "gpt-6.2-sol", on_result=save)

    data = to_wire((path / 'riddles.pcm').read_bytes()) + bytes(96000)

    async def send(client):
        start = monotonic()
        for i in range(0, len(data), 1920):
            await client.send_audio(data[i:i+1920], 24000)
            await asyncio.sleep(max(0, start + (i+1920)/48000 - monotonic()))

    async with await rt.listen(key, lambda: voice, port=0) as server:
        client = HermesCompanion(key, ask, port=server.sockets[0].getsockname()[1])
        await client.connect('', [])
        try:
            await rt.api.warm()
            await voice.render('Hmm.')
            size = 0
            async with asyncio.timeout(90), asyncio.TaskGroup() as tasks, aclosing(client.events()) as events:
                tasks.create_task(send(client))
                async for event in events:
                    if event.kind == 'audio_out':
                        size += len(event.audio)
                    if event.kind == 'error':
                        raise RuntimeError(event.text)
                    if event.kind == 'transcript_in' and event.final:
                        print('heard', event.text)
                    if event.kind == 'turn_complete' and event.text:
                        if len(reports) != 1 or not size:
                            raise RuntimeError('Expected one worker and a voiced answer')
                        print('spoken', size, event.text)
                        return
                raise RuntimeError('No completed response')
        finally:
            await client.close()


async def main():
    import argparse
    from dotenv import load_dotenv
    from unittest.mock import patch

    load_dotenv(Path.home() / '.hermes/.env', override=False)
    from dashboard import plugin_api as api
    parser = argparse.ArgumentParser()
    parser.add_argument('mode', choices=('generate', 'native', 'realtime', 'companion'))
    parser.add_argument('folder', type=Path)
    parser.add_argument('--ws', type=Path)
    parser.add_argument('--stops', type=int, default=0)
    parser.add_argument('--provider', default='eeei')
    parser.add_argument('--model', default='Qwen/Qwen4-35B-A3B')
    parser.add_argument('--wait-for-load', action='store_true')
    args = parser.parse_args()
    if args.stops < 0 or (args.stops and args.mode not in ('native', 'realtime')):
        parser.error('Use --stops with native or realtime and a positive count.')
    if args.mode == 'native' and not args.ws:
        parser.error('Specify --ws with the path to the Node ws/wrapper.mjs module.')
    path = args.folder
    if args.mode == 'generate':
        path.mkdir(parents=True, exist_ok=False)
        return generate(path)
    clips = [(path / (name + '.pcm')).read_bytes()
             for name in ('enroll1', 'enroll2', 'enroll3', 'check')]
    ref = api.voice_reference([api.voice_vector(api.voiced_segment(b, 12)) for b in clips])
    try:
        with patch.object(api, 'load_voice', return_value=ref):
            if args.mode == 'companion':
                await companion(path, args.provider, args.model)
            elif args.mode == 'native':
                await native(path, args.ws.resolve().as_uri(), args.provider, args.model, args.stops, wait=args.wait_for_load)
            else:
                await realtime(path, args.provider, args.model, args.stops, wait=args.wait_for_load)
    finally:
        process = api.Nemotron.idle
        if process and process.returncode is None:
            process.terminate()
            await process.wait()


if __name__ == '__main__':
    asyncio.run(main())
