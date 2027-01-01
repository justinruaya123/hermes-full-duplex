"""Offline 16 kHz extraction replay. No profile, microphone, provider or chat access."""
import argparse
import asyncio
import json
import sys
from pathlib import Path
from time import perf_counter

from experiments.acoustic_bias import score as edits, synth

PACKET = 2560  # 160 ms of mono 16 kHz speech
MODELS = {'small': '10m/int8', 'agent-small': 'agent-10m/int8',
          'regular': 'int8', 'agent': 'agent/int8', 'agent-new': 'official/agent/int8'}
VOICES = ('Daniel', 'Moira', 'Karen')
BACKGROUND = ('Today we have a discussion about music, mountains and photography. '
              'This is a different person talking in the background. Stop the task.')
ENROLL = ('My voice is clear at this distance.', 'The morning light comes through the window.',
          'Please read the next sentence aloud.', 'Explain why the moon changes shape.')


def score(reference, text):
    return edits(reference, text, ())[:2]


def mix(target, other, db):
    """Set speech-to-interferer ratio over active target samples, same gain on both paths."""
    import numpy as np

    active = np.abs(target) >= np.max(np.abs(target)) * .01
    gain = np.linalg.norm(target[active]) / np.linalg.norm(other[active]) * 10 ** (-db / 20)
    y = target + gain * other
    return y / max(1, np.max(np.abs(y)) / .97)


def process(fn, samples):
    import numpy as np

    audio = fn(samples)
    if audio.shape != samples.shape or not np.isfinite(audio).all():
        raise ValueError('Extractor must preserve packet size and return finite PCM')
    return np.rint(np.clip(audio * 32768, -32768, 32767)).astype('<i2').tobytes()


def floats(raw):
    import numpy as np
    return np.frombuffer(raw, dtype='<i2').astype(np.float32) / 32768


def extractor(name, root, reference):
    if name == 'raw':
        return lambda: None, lambda x: x
    if name == 'lite':
        import numpy as np
        from voicefilter_lite import StreamingVoiceFilter

        model = StreamingVoiceFilter()
        model.set_enrollment(reference)

        def step(x):
            return np.concatenate([model.step(h) for h in x.reshape(-1, model.hop_length)])
        return model.reset_state, step

    from onnx_stream import OnnxStream

    model = OnnxStream(root / MODELS[name], live_enroll=False, max_frames=16)
    model.set_enrollment(reference)
    vector = model.emb.copy()

    def reset():
        model.reset()
        model.emb = vector.copy()

    return reset, model.push


def clips(path, keys):
    import numpy as np
    from experiments.context_replay import LINES, TAGLISH

    def read(key, speaker, line):
        file = path / (key + '.pcm')
        if not file.exists():
            file.write_bytes(synth(speaker, line))
        return file.read_bytes()

    refs = [read(k, 'Samantha', line) for k, line in
            zip(('enroll1', 'enroll2', 'enroll3', 'check'), ENROLL, strict=True)]
    noise = {v: floats(read('room-' + v, v, BACKGROUND))[5120:-10000] for v in VOICES}
    cases = []
    for index, key in enumerate(keys):
        line = (LINES | TAGLISH)[key]
        target = floats(read(key, 'Samantha', line))
        active = np.flatnonzero(np.abs(target) > np.max(np.abs(target)) * .01)
        first, last = int(active[0]), int(active[-1]) + 1
        length = ((last + 25600 + PACKET - 1) // PACKET) * PACKET
        target = np.pad(target[:length], (0, max(0, length - len(target))))
        cases.append((key, 'clean', '-', target, first, last, line))
        for v, samples in noise.items():
            # Shift the interference across prompts and keep it going after the question.
            other = np.resize(np.roll(samples, -index * 12000), length)
            for db in (6, 0):
                cases.append((key, str(db), v, mix(target, other, db), first, last, line))
    cases.extend(('absent', 'alone', v, x[:25 * PACKET], 0, 25 * PACKET, '') for v, x in noise.items())
    return refs, cases


def levels(quiet):
    return (12, 18) if quiet else (6, 0)


def readers(archive, quiet=False):
    """Fixed Mini LibriSpeech dev-clean-2 IDs. No output files or saved embeddings."""
    import io
    import tarfile

    import numpy as np
    import soundfile as sf

    ids = {
        '1272-135031': (8, 11, 13, 16, 18, 19),
        '1462-170142': (3, 7, 11, 14, 15, 17),
    }
    background = ('1988-147956-0004', '2035-147960-0000')
    wanted = {f'{book}-{n:04}' for book, ns in ids.items() for n in ns} | set(background)
    pcm, lines = {}, {}
    with tarfile.open(archive, 'r|gz') as tar:
        for item in tar:
            key = Path(item.name).stem
            if not item.isfile():
                continue
            if item.name.endswith('.flac') and key in wanted:
                data, rate = sf.read(io.BytesIO(tar.extractfile(item).read()), dtype='int16')
                if rate != 16000 or data.ndim != 1:
                    raise ValueError('Expected mono 16 kHz LibriSpeech')
                pcm[key] = floats(data.astype('<i2').tobytes())
            elif item.name.endswith('.trans.txt'):
                for line in tar.extractfile(item).read().decode().splitlines():
                    name, words = line.split(' ', 1)
                    if name in wanted:
                        lines[name] = words

    for book, ns in ids.items():
        keys = [f'{book}-{n:04}' for n in ns]
        refs = [process(lambda x: x, pcm[k]) for k in keys[:4]]
        cases = []
        for key, other in zip(keys[4:], background, strict=True):
            target = pcm[key]
            active = np.flatnonzero(np.abs(target) > np.max(np.abs(target)) * .01)
            first, last = int(active[0]), int(active[-1]) + 1
            length = ((last + 25600 + PACKET - 1) // PACKET) * PACKET
            target = np.pad(target, (0, length - len(target)))
            cases.append((key, 'clean', '-', target, first, last, lines[key]))
            for db in levels(quiet):
                y = mix(target, pcm[other][:length], db)
                cases.append((key, str(db), other, y, first, last, lines[key]))
        for other in background:
            cases.append((book, 'alone', other, pcm[other][:25 * PACKET], 0, 25 * PACKET, ''))
        yield refs, [case for case in cases if case[1].isdigit()] if quiet else cases


def parts(packet, split):
    # Desktop produces 32 ms frames. At 128 ms we can isolate twelve whole
    # 10 ms hops and leave four for the usual 160 ms recognition boundary.
    if split:
        yield 128, packet[:1920]
        packet = packet[1920:]
    yield 160, packet


async def trial(api, model, ref, case, paced, split=False):
    key, db, speaker, audio, first, last, line = case
    engine = api.Nemotron()
    engine.reference = ref
    engine.detector = api.TurnDetector(api.turn_model())
    reset, step = model
    reset()
    costs, tails = [], []
    start = perf_counter()
    ready = 0
    caption = verified = caption_audio_ms = None
    reason = 'cap'
    text = ''
    try:
        for i in range(PACKET, len(audio) + 1, PACKET):
            available = i / 16000
            chunks = []
            total = 0
            for at, block in parts(audio[i - PACKET:i], split):
                if paced:
                    release = start + available - (160 - at) / 1000
                    await asyncio.sleep(max(0, release - perf_counter()))
                tick = perf_counter()
                chunks.append(process(step, block))
                elapsed = (perf_counter() - tick) * 1000
                total += elapsed
            costs.append(round(total, 3))
            tails.append(round(elapsed, 3))
            pcm = b''.join(chunks)
            partial = await engine.feed(pcm, False)
            now = perf_counter()
            ready = now - start if paced else max(ready, available) + (now - tick)
            if engine.started and verified is None:
                verified = round(1000 * ready - first / 16)
            if engine.started and engine.rejected:
                reason = 'change'
                break
            if partial and caption is None:
                caption_audio_ms = (i - first) / 16
                caption = round(1000 * ready - first / 16)
            pause = engine.pause
            if pause.get('complete') is not None:
                deadline = pause.get('target') or (14 if pause['complete'] else 40)
                if pause['quiet'] >= deadline:
                    reason = 'endpoint'
                    break
        before = perf_counter()
        if reason != 'change':
            text = await engine.feed(b'', True) or ''
        ready += perf_counter() - before
        if engine.rejected or not text:
            text = ''
        errors, count = score(line, text)
        return dict(key=key, db=db, speaker=speaker, words=count, errors=errors,
                    caption_audio_ms=caption_audio_ms, text=text, verified=verified, caption=caption, end=round(ready * 1000 - last / 16),
                    reason=reason, early=i < last, costs=costs, tails=tails)
    finally:
        await engine.close()


async def main(args):
    from dashboard import plugin_api as api

    if args.readers:
        groups = readers(args.audio, args.quieter)
    else:
        args.audio.mkdir(exist_ok=True, parents=True)
        groups = [clips(args.audio, args.keys)]
    try:
        for refs, cases in groups:
            await run_group(api, args, refs, cases)
    finally:
        if api.Nemotron.idle:
            api.Nemotron.idle.terminate()
            await api.Nemotron.idle.wait()


async def run_group(api, args, refs, cases):
    import numpy as np

    ref = api.voice_reference([api.voice_vector(api.voiced_segment(x, 12)) for x in refs])
    enrollment = np.concatenate([floats(x) if args.readers else floats(x)[5120:-7168] for x in refs[:3]])
    models = {k: extractor(k, args.models, enrollment) for k in args.paths}
    for path, model in models.items():
        await trial(api, model, ref, cases[0], False)
        print('warmed', path, file=sys.stderr, flush=True)
    for n, case in enumerate(cases):
        order = args.paths[n % len(models):] + args.paths[:n % len(models)]
        for path in order:
            split = (args.paced or args.readers) and path != 'raw'
            row = await trial(api, models[path], ref, case, args.paced, split)
            print(json.dumps(dict(path=path, paced=args.paced, **row)), flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('audio', type=Path, help='PCM cache folder or Mini LibriSpeech archive')
    parser.add_argument('models', type=Path, help='Scicom CPU model root')
    parser.add_argument('--readers', action='store_true', help='audio is the Mini LibriSpeech dev-clean-2 archive')
    parser.add_argument('--quieter', action='store_true', help='only +12 and +18 dB human mixtures')
    parser.add_argument('--paced', action='store_true')
    parser.add_argument('--paths', nargs='+', choices=['raw', 'lite', *MODELS], default=['raw', *MODELS, 'lite'])
    parser.add_argument('--keys', nargs='+', default=['banana', 'edit', 'mix1', 'mix5'])
    options = parser.parse_args()
    if options.quieter and not options.readers:
        parser.error('--quieter requires --readers')
    asyncio.run(main(options))
