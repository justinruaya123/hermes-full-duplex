"""Silent, paced spoken-context probe with optional real, muted answers."""
import argparse
import asyncio
from contextlib import nullcontext
import base64
import json
import os
import secrets
from pathlib import Path
from time import monotonic, time_ns
from unittest.mock import patch

from experiments.realtime_bench import native, to_wire

TALKER = (os.getenv('DUPLEX_TEST_PROVIDER', 'eeei'), 'Qwen/Qwen4-35B-A3B')
TERMS = ['Hermes', 'Freefall', 'Kokoro', 'Nemotron', 'Redis', 'Cache', 'Bok', 'Choy',
         'Deepgram', 'MLX', 'ASR', 'Beets']
PHRASES = ['Redis Cache', 'Bok Choy']
LINES = {
    'banana': 'What color is a ripe banana? Just the color.',
    'context': 'Compare Redis Cache and Bok Choy.',
    'letters': 'What does M L X stand for?',
    'topic': 'How do you use Redis cash?',
    'split': 'Compare Deep Gram with Free Fall.',
    'negative': 'Count the beats and check the cash price.',
    'pair': 'Compare Bok Choi with Redis cash.',
    'spoken': 'Compare M L X with A S R.',
    'longer': 'I was going to walk to the grocery store after lunch but then I realized it was raining outside and I had forgotten my umbrella so I stayed home and worked on the website and called my friend to talk about it.',
    'terms': 'Compare Kokoro with Nemotron and Hermes.',
    'name': 'Use Freefall with Hermes and Parakeet.',
    'code': 'Please check A S R and M L X.',
    'define': 'What does A S R stand for?',
    'othercase': 'The cash register is next to the book shelf.',
    'mixed': 'Use Free Fall with HERMES.',
    'edit': 'Change that to a vegetable.',
    'riddles': 'In the background, write three short riddles about fruit. Use no tools.',
    'weather': 'I was going to walk to the grocery store after lunch but then I realized it was raining outside and I had forgotten my umbrella so I stayed home.',
    'tech': 'I think the biggest thing we need to figure out before we can start working on the next version is how to keep the microphone working even when I switch between two different chat windows.',
    'walk': 'When I woke up this morning I looked outside and noticed that the people across the street had already started putting up their holiday decorations and the neighborhood looked pretty amazing.',
    'other': 'What is the capital of France?',
}


TAGLISH = {
    'mix0': 'Ano ang meaning ng offline?',
    'mix1': 'Paki-check ang latest changes sa project natin.',
    'mix2': 'Ilang minutes ang one hour?',
    'mix3': 'In the background, gumawa ng report sa expenses.',
    'mix4': 'Paki-review ang last commit ko.',
    'mix5': 'What is the English word for salamat?',
    'mix6': 'Review my code changes tapos sabihin mo ang issues.',
    'mix7': 'Paano mo i-explain ang gravity in simple words?',
    'mix8': 'What is the price ng ticket ngayon?',
    'mix9': 'Wait, yung price lang muna.',
    'mix10': 'Can you check kung ready na yung report?',
    'mix11': 'Hindi ko sinabi na i-delete ang file.',
    'mix12': 'The young runner sang a long song.',
    'mix13': 'Check the cash price in the store.',
    'mix14': 'I know the meaning of offline.',
    'mix15': 'Do not delete the file.',
    'mix16': 'Ano ang difference between speed and distance?',
    'mix17': 'Ilang seconds ang five minutes?',
    'mix18': 'Paki-send ang notes sa akin.',
    'mix19': 'Paki-open ang folder ko.',
    'mix20': 'I work at Smith and Company.',
    'mix21': 'Do not cancel my order.',
    'mix22': 'Keep the spelling of Yang.',
    'mix23': 'The meeting is at seven.',
    'mix24': 'Paki-check kung may changes sa branch.',
    'mix25': 'Ano ang status ng build natin?',
    'mix26': 'Please send the link sa akin.',
    'mix27': 'Ilang tasks ang pending today?',
    'mix28': 'Hindi pa ready ang report.',
    'mix29': 'Anong update sa meeting bukas?',
    'mix30': 'Pwede ba natin i-review the draft later?',
    'mix31': 'Can you explain bakit delayed ang order?',
    'mix32': 'Keep the word young in the title.',
    'mix33': 'Do not send my report to anyone.',
    'mix34': 'Please tell me about Hong Kong.',
    'mix35': 'The total is thirty five dollars.',
}


ANSWERS = {
    'week': 'How many days are in a week? Answer in two words.',
    'ocean': 'What is the largest ocean on Earth? Just its name.',
    'math': 'What is seven plus five? Just the number.',
    'sky': 'Why is the sky blue? Answer in one short sentence.',
    'preference': 'Please use metric units when we talk.',
    'boil': 'At sea level, what temperature does water boil at?',
    'change': 'Actually, say that in Fahrenheit.',
    'ice': 'Why does ice float? Give two short sentences.',
    'shorten': 'Make that shorter.',
    'season': 'Which season comes after spring?',
}

# Gap in milliseconds between the last and first active 10 ms frames.
PAUSES = {
    'pause0': ('I wanted to ask you about the', 'weather in Tokyo.', 640),
    'pause1': ('Can you look up the weather in', 'New York tomorrow?', 640),
    'pause2': ('I would like to change the color because', 'it looks too dark.', 720),
    'pause3': ('Before we get started, I just want to', 'check the dates.', 640),
    'pause4': ('Can you tell me, um,', 'how much time we have?', 560),
    'pause5': ('If the weather is good tomorrow, then', 'we can walk to school.', 640),
    'pause6': ('Please compare the two options and', 'tell me which costs less.', 560),
    'pause7': ('What time is it', 'in Tokyo right now?', 320),
    'pause8': ('How much does it cost? Please include the', 'tax and shipping.', 640),
    'pause9': ('What is the capital of France? Answer in', 'one word please.', 560),
    'pause10': ('Where should we meet? Compare the park and', 'the indoor market.', 640),
    'pause11': ('How far is it? Give the distance in miles', 'and in kilometers.', 320),
    'pause12': ('Can you check kung', 'the update is ready?', 640),
    'pause13': ('Paki review ang', 'last two files.', 560),
    'pause14': ('I need to finish this kasi', 'the meeting starts soon.', 480),
    'pause15': ('I want to compare yung', 'two different prices.', 640),
}


def pause_audio(first, second, gap):
    from experiments.score_history import speech_bounds
    end = speech_bounds(first)[1]
    start = speech_bounds(second)[0]
    # Preserve 50 ms on both sides, including quiet consonants.
    return first[:(end+50)*32] + bytes((gap-100)*32) + second[(start-50)*32:]


PROJECT_TERMS = ['Parakeet' if word == 'Deepgram' else word for word in TERMS]
PROJECT_LINES = {
    'colleague': 'Can we use Parakeet with Hermes?',
    'project': 'Compare Hermes and Parakeet.',
    'money': 'Check the cash price in the store.',
    'garden': 'The parakeet flew out the window.',
}


# The same completed public exchanges precede every trial, including controls.
# Older distractors exercise the budget. No reference answers enter the history.
HISTORY = [
    ('Review the older services.', 'The SDK uses HTTP, JSON, HTML, TLS, DNS and CSS.'),
    ('Any more details?', 'The CLI uses YAML, TCP, USB, SSH, PDF, HTML and JSON.'),
    ('How does Hermes handle Freefall?', 'Hermes connects to Freefall through an adapter.'),
    ('Does the model use Kokoro and Nemotron?', 'Nemotron handles ASR and Kokoro uses MLX.'),
    ('Review Redis Cache and Bok Choy.', 'We indexed Bok Choy with Redis Cache.'),
    ('I meant Parakeet, not Paragate.', 'Thanks for clarifying.'),
]


def stored_terms(api):
    from tempfile import TemporaryDirectory
    from persistence.conversation.sessions import NewSession
    from persistence.conversation.messages import NewMessage
    from persistence_assembly import open_persistence, profile_scope

    with TemporaryDirectory() as folder, patch.object(api, 'owner', return_value=Path(folder)):
        with open_persistence(profile_scope(home=Path(folder))) as store:
            store.sessions.create(NewSession(session_id='probe', source='local'))
            for exchange in HISTORY:
                for role, text in zip(('user', 'assistant'), exchange):
                    store.messages.append('probe', NewMessage(role=role, content=text))
        return api.chat_terms(api.TermRequest(profile='default', chat='probe'))


def feed_timing(frames):
    """All clocks in milliseconds from clip start. Keep timing off the event socket."""
    feeds = [f for f in frames if not f[4]]
    partial = next((f for f in feeds if f[3]), None)
    return dict(first_feed=feeds[0][0] if feeds else None,
                verified=next((f[1] for f in feeds if f[2]), None),
                partial_feed=partial[0] if partial else None,
                partial_work=partial[1]-partial[0] if partial else None,
                last_feed=feeds[-1][0] if feeds else None,
                flush=next((f[1]-f[0] for f in frames if f[4]), None),
                longest=max((f[1]-f[0] for f in feeds), default=None))


async def external(path, names, asr, hints, wait, series, terms, history=False, answers=False):
    from dashboard import realtime_provider as rt
    from websockets.asyncio.client import connect

    key = secrets.token_hex(32)
    voice = rt.Speech(*TALKER, terms, asr=asr)
    voice.predictive = True
    if history:
        for exchange in HISTORY:
            voice.learn(*exchange)
    else:
        voice.phrases = PHRASES if terms else []

    async def no_reply(*args):
        await asyncio.Event().wait()

    frames = []
    feed = voice.feed

    async def measured(pcm, end, playback):
        entered = round((monotonic()-start)*1000)
        result = await feed(pcm, end, playback)
        frames.append((entered, round((monotonic()-start)*1000),
                       bool(result.get('verified')), bool(result.get('partial')), end))
        return result

    voice.feed = measured
    if not answers:
        voice.answer = no_reply
    if voice.remote:
        voice.remote.share_hints = hints
        await voice.remote.connect()
    else:
        await rt.api.warm()
    async with await rt.listen(key, lambda: voice, port=0) as server:
        port = server.sockets[0].getsockname()[1]
        async with connect(f'ws://127.0.0.1:{port}/v1/realtime?model={rt.MODEL}',
                           additional_headers={'Authorization': 'Bearer '+key}, proxy=None) as ws:
            await ws.recv()
            if hasattr(voice, 'cue_pcm'):
                async with asyncio.timeout(30):
                    while not voice.cue_pcm:
                        await asyncio.sleep(.01)
            else:  # Pre-P5.2d provider, same warm render.
                await voice.render('Hmm.')
            if wait:
                print(json.dumps(dict(event="ready")), flush=True)
                if await asyncio.to_thread(input) != "go":
                    raise RuntimeError("Load not ready")
            for name in names:
                if series:
                    print(json.dumps(dict(event="trial", label=name)), flush=True)
                    if await asyncio.to_thread(input) != "go":
                        raise RuntimeError("Load not ready")
                def log(event, value=None):
                    print(json.dumps(dict(label=name, event=event, ms=round((monotonic()-start)*1000),
                                          value=value)), flush=True)

                b = to_wire((path / (name+'.pcm')).read_bytes()) + bytes(96000)
                frames.clear()
                start = monotonic()
                if answers:
                    log('clock', time_ns() // 1_000_000)

                clear_sent = cleared = False

                async def play():
                    nonlocal clear_sent
                    for i in range(0, len(b), 1920):
                        await ws.send(json.dumps(dict(type='input_audio_buffer.append',
                                                      audio=base64.b64encode(b[i:i+1920]).decode())))
                        await asyncio.sleep(max(0, start+(i+1920)/48000-monotonic()))
                    # A slow recognizer can be processing earlier packets.
                    # Send a barrier only after the entire silence allowance.
                    clear_sent = True
                    await ws.send('{"type":"input_audio_buffer.clear"}')

                feeder = asyncio.create_task(play())
                first = cued = final = played = False
                reply = None
                try:
                    async with asyncio.timeout(50 if answers else 25):
                        while True:
                            event = json.loads(await ws.recv())
                            kind = event['type']
                            if kind == 'error':
                                raise RuntimeError(event['error']['code'])
                            if kind.endswith('transcription.delta') and not first:
                                log('partial')
                                first = True
                            if kind == 'input_audio_buffer.cleared':
                                cleared = True
                                if not final:
                                    log('rejected')
                                    break
                                continue
                            if answers and final:
                                if kind == 'response.output_audio.delta' and not played:
                                    pcm = base64.b64decode(event['delta'], validate=True)
                                    if not pcm or len(pcm) % 2:
                                        raise RuntimeError('Invalid answer audio')
                                    log('audio')
                                    played = True
                                if kind == 'response.output_audio_transcript.done':
                                    reply = event['transcript']
                                if kind == 'response.done':
                                    if not played or not reply or event['response']['status'] != 'completed':
                                        raise RuntimeError('Missing spoken answer')
                                    log('finished', reply)
                                    break
                                continue
                            if kind == 'response.output_audio.delta' and not cued:
                                log('notice')
                                cued = True
                            if kind.endswith('transcription.completed'):
                                log('final' if answers else 'committed', event['transcript'])
                                feeder.cancel()
                                final = True
                            if kind == 'response.created' and final:
                                await ws.send(json.dumps(dict(type='response.cancel',
                                                              response_id=event['response']['id'])))
                            if kind == 'response.done' and final:
                                break
                finally:
                    feeder.cancel()
                    await asyncio.gather(feeder, return_exceptions=True)
                log("timing", feed_timing(frames))
                if not cleared:
                    await clear_audio(ws, clear_sent)


async def clear_audio(ws, sent=False):
    """Fence a replay clip after timing, including any queued trailing silence."""
    async with asyncio.timeout(25):
        if not sent:
            await ws.send('{"type":"input_audio_buffer.clear"}')
        while True:
            event = json.loads(await ws.recv())
            if event['type'] == 'input_audio_buffer.cleared':
                return
            if event['type'] == 'error':
                raise RuntimeError(event['error']['code'])
            if event['type'] != 'input_audio_buffer.speech_started':
                raise RuntimeError('Unexpected event between clips: ' + event['type'])


async def main():
    from dashboard import plugin_api as api
    parser = argparse.ArgumentParser()
    parser.add_argument('mode', choices=['generate', 'native', 'realtime'])
    parser.add_argument('folder', type=Path)
    from dashboard.titan import MODELS
    parser.add_argument('--asr', choices=['nemotron', *MODELS], default='nemotron')
    parser.add_argument('--ws', type=Path)
    parser.add_argument('--isolate', action='store_true',
                        help='Use Scicom with synthetic enrollment on local Nemotron clips')
    parser.add_argument('--room', choices=['baseline', 'isolated'])
    parser.add_argument('--whisper-prefix', action='store_true',
                        help='Compare local bilingual MLX prefixes on short synthetic speech only')
    group = parser.add_mutually_exclusive_group()
    group.add_argument('--history', action='store_true', help='Use only completed synthetic exchanges')
    group.add_argument('--no-vocabulary', action='store_true',
                       help='Remove project hints from paired ASR tests')
    group.add_argument('--project', action='store_true', help='Swap Deepgram for Parakeet in the project vocabulary')
    parser.add_argument('--cases', choices=LINES | PROJECT_LINES | TAGLISH | ANSWERS | PAUSES, nargs='+', default=list(LINES))
    parser.add_argument('--hints', action='store_true')
    parser.add_argument('--wait-for-load', action='store_true')
    parser.add_argument('--series', action='store_true')
    parser.add_argument('--answers', action='store_true',
                        help='Run the real Qwen talker and muted Heart answers on synthetic inputs')
    args = parser.parse_args()
    if args.isolate and (args.room or args.mode == 'generate' or args.asr != 'nemotron' or args.whisper_prefix):
        parser.error('Use --isolate only with standalone local Nemotron clips')
    worker = nullcontext()
    if args.whisper_prefix:
        from experiments.whisper_prefix import replay_worker
        if (args.mode == 'generate' or args.asr != 'nemotron' or args.history or args.project
                or args.hints or args.answers or os.getenv('DUPLEX_EARLY_REPLY') == '1'
                or os.getenv('DUPLEX_TAGLISH_CHECK') == '1'):
            parser.error('Whisper prefix requires plain local ASR trials without drafts or sidecar')
        worker = replay_worker(api)
    measurement = nullcontext()
    if args.answers:
        from experiments.response_replay import instrument
        measurement = instrument()
    if args.answers or os.getenv('DUPLEX_EARLY_REPLY') == '1':
        from dotenv import load_dotenv
        from dashboard.realtime import HOME
        load_dotenv(HOME / ".env", override=False)
    terms = [] if args.history or args.whisper_prefix or args.no_vocabulary else PROJECT_TERMS if args.project else TERMS
    path = args.folder
    if args.room:
        if args.mode == 'generate' or args.asr != 'nemotron' or args.answers:
            parser.error('Room tests require local Nemotron recognition replay')
        cases = json.loads((path / 'cases.json').read_text())
        if list(cases) != ['room' + str(i) for i in range(12)]:
            parser.error('Unexpected room replay cases')
        args.cases = ['room0', *cases]
    if args.mode == 'generate':
        from experiments.acoustic_bias import synth
        from experiments.realtime_bench import generate
        path.mkdir(parents=True, exist_ok=False)
        generate(path)
        for name, (left, right, gap) in PAUSES.items():
            clip = pause_audio(synth('Samantha', left), synth('Samantha', right), gap)
            (path / (name+'.pcm')).write_bytes(clip)
        for label, words in (LINES | PROJECT_LINES | TAGLISH | ANSWERS).items():
            if not (path / (label+'.pcm')).exists():
                (path / (label+'.pcm')).write_bytes(synth('Samantha', words))
        return
    ref = api.voice_reference([api.voice_vector(api.voiced_segment((path/(n+'.pcm')).read_bytes(), 12))
                               for n in ('enroll1', 'enroll2', 'enroll3', 'check')])
    if args.room == 'isolated' or args.isolate:
        from dashboard import isolation
        isolation.ROOT = Path(os.getenv('DUPLEX_TEST_SCICOM', isolation.ROOT))
        vector = isolation.enroll([api.voiced_segment((path / (name + '.pcm')).read_bytes(), 28) for name in
                                   ('enroll1', 'enroll2', 'enroll3')])
        ref = api.VoiceReference(ref, vector)
    try:
        with patch.object(api, 'load_voice', return_value=ref), measurement, worker:
            if args.mode == 'native':
                context = stored_terms(api) if args.history else dict(confirmed=terms, phrases=PHRASES if terms else [])
                await native(path, args.ws.resolve().as_uri(), *TALKER, 0,
                             dict(room=bool(args.room), terms=context['confirmed'], phrases=context['phrases'],
                                  corrections=context.get('corrections', []), spelled=context.get('spelled', []),
                                  names=args.cases, asr=args.asr, answers=args.answers,
                                  hints=args.hints, load=args.wait_for_load, series=args.series))
            else:
                await external(path, args.cases, args.asr, args.hints, args.wait_for_load, args.series, terms, args.history, args.answers)
    finally:
        proc = api.Nemotron.idle
        if proc and proc.returncode is None:
            proc.terminate()
            await proc.wait()


if __name__ == '__main__':
    asyncio.run(main())
