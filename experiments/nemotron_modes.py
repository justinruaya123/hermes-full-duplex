"""Offline cache-aware window comparison. Run in the installed MLX worker environment."""
import csv
import json
import sys
from pathlib import Path
from time import perf_counter

from experiments.acoustic_bias import MODEL, score
from experiments.context_replay import LINES


CLIPS = ('context pair negative spoken topic edit letters split banana terms stop weather '
         'code othercase name define').split()
REFS = LINES | {'stop': 'Stop!'}


def contexts(config):
    return sorted({n for left, n in config['encoder']['att_context_size']
                   if left == 56 and n >= 0})


def scan(session, pcm, packet_ms, repeats=1):
    first = None
    blocks = []
    start = perf_counter()
    step = packet_ms * 16
    for block in range(repeats):
        before = perf_counter()
        for offset in range(0, len(pcm), step):
            piece = pcm[offset:offset + step]
            session.feed(piece)
            if session.result().text.strip() and first is None:
                first = (block * len(pcm) + offset + len(piece)) / 16
        blocks.append((perf_counter() - before) * 1000)
    before = perf_counter()
    session.finalize()
    text = session.result().text.strip()
    end = perf_counter()
    duration = repeats * len(pcm) / 16
    return dict(first_input_ms=first, flush_ms=round((end - before) * 1000, 2),
                rtf=round((end - start) * 1000 / duration, 4), audio_ms=duration,
                initial_ms=round(blocks[0], 2), last_ms=round(blocks[-1], 2), transcript=text)


def main(folder):
    import mlx_speech
    import numpy as np

    settings = [(n, 160) for n in contexts(json.loads((MODEL / 'config.json').read_text()))]
    if (3, 160) in settings:
        settings.append((3, 80))
    model = mlx_speech.asr.load(str(MODEL))

    def run(pcm, right, packet, repeats=1):
        session = model.stream_session(language='en-US', att_context_size=(56, right))
        samples = np.frombuffer(pcm, dtype='<i2').astype(np.float32) / 32768
        encoder = session.encoder
        initial = sum(buf.nbytes for buf in encoder.cache_buffers)
        row = scan(session, samples, packet, repeats)
        row.update(cache_start=initial, cache_end=sum(buf.nbytes for buf in encoder.cache_buffers),
                   layers=len(encoder.layers), emitted=encoder.emitted_encoder_frames,
                   block_frames=encoder.block_frame_evaluations)
        return row

    for setting in settings:
        run((folder / 'banana.pcm').read_bytes(), *setting)
    writer = None
    for i, clip in enumerate(CLIPS + ['continuous']):
        continuous = clip == 'continuous'
        name = 'banana' if continuous else clip
        pcm = (folder / (name + '.pcm')).read_bytes()
        repeats = 6 if continuous else 1
        if continuous:
            # Align identical blocks to every encoder window and packet size.
            pcm += bytes(-len(pcm) % (2240 * 32))
        offset = i % len(settings)
        for right, packet in settings[offset:] + settings[:offset]:
            result = run(pcm, right, packet, repeats)
            ref = ' '.join([REFS[name]] * repeats)
            errors, words = score(ref, result['transcript'], [])[:2]
            row = dict(clip=clip, window_ms=(right + 1) * 80, packet_ms=packet,
                       reference=ref, errors=errors, words=words, **result)
            if writer is None:
                writer = csv.DictWriter(sys.stdout, fieldnames=row, lineterminator='\n')
                writer.writeheader()
            writer.writerow(row)
            sys.stdout.flush()


if __name__ == '__main__':
    main(Path(sys.argv[1]))
