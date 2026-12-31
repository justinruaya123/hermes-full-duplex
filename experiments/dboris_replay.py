"""Isolated dboris 0.2.0 comparison. Pass the generated PCM folder and a local snapshot."""
import csv
import sys
from pathlib import Path
from time import perf_counter

from experiments.acoustic_bias import score
from experiments.nemotron_modes import CLIPS, REFS, scan


class PushStream:
    def __init__(self, session):
        self.session = session

    def feed(self, samples):
        self.event = self.session.push(samples)

    def finalize(self):
        self.event = self.session.flush()

    def result(self):
        return self.event


def main(folder, checkpoint, settings):
    import mlx.core as mx
    import numpy as np
    from nemotron_asr_mlx import from_pretrained

    model = from_pretrained(str(checkpoint.resolve(strict=True)))

    def run(pcm, packet):
        if packet:
            stream = PushStream(model.create_stream(chunk_ms=packet))
            return scan(stream, mx.array(pcm), packet)
        start = perf_counter()
        text = model.transcribe(pcm).text.strip()
        elapsed = (perf_counter() - start) * 1000
        return dict(first_input_ms=None, flush_ms=None, rtf=round(elapsed / (len(pcm) / 16), 4),
                    audio_ms=len(pcm) / 16, initial_ms=round(elapsed, 2),
                    last_ms=None, transcript=text)

    writer = None
    for i, name in enumerate(['banana'] + CLIPS):
        pcm = np.fromfile(folder / (name + '.pcm'), dtype='<i2').astype(np.float32) / 32768
        offset = i % len(settings)
        for packet in settings[offset:] + settings[:offset]:
            data = run(pcm, packet)
            errors, words = score(REFS[name], data['transcript'], [])[:2]
            row = dict(clip=name, warmup=int(i == 0), packet_ms=packet or 'batch',
                       reference=REFS[name], errors=errors, words=words, **data)
            if writer is None:
                writer = csv.DictWriter(sys.stdout, fieldnames=row, lineterminator='\n')
                writer.writeheader()
            writer.writerow(row)
            sys.stdout.flush()


if __name__ == '__main__':
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument('folder', type=Path)
    parser.add_argument('checkpoint', type=Path)
    parser.add_argument('--packets', type=int, choices=[0, 80, 160, 560, 1120],
                        nargs='+', default=[0, 160, 560, 1120], help='Packet ms, 0 for batch')
    args = parser.parse_args()
    main(args.folder, args.checkpoint, args.packets)
