"""Paired long-stream profile with exact partial and final checks. No playback."""
import csv
import sys
from pathlib import Path
from time import perf_counter_ns

from dashboard.nemotron_worker import advance
from experiments.acoustic_bias import MODEL


class Measured:
    def __init__(self, session):
        self.session = session
        self.feed = session.feed
        self.finalize = session.finalize
        self.calls = self.render_ns = 0

    def result(self):
        start = perf_counter_ns()
        value = self.session.result()
        self.calls += 1
        self.render_ns += perf_counter_ns() - start
        return value


def compare(factory, pcm, blocks=6):
    import numpy as np

    sessions = {key: Measured(factory()) for key in ('always', 'on_change')}
    texts = dict.fromkeys(sessions, '')
    for block in range(blocks):
        outputs = {}
        rows = []
        for key in list(sessions)[::1 if block % 2 == 0 else -1]:
            engine = sessions[key]
            engine.calls = engine.render_ns = 0
            outputs[key] = []
            start = perf_counter_ns()
            for pos in range(0, len(pcm), 5120):
                packet = pcm[pos:pos + 5120]
                if key == 'always':
                    engine.feed(np.frombuffer(packet, dtype='<i2').astype(np.float32) / 32768)
                    texts[key] = engine.result().text.strip()
                else:
                    texts[key] = advance(engine, packet, False, texts[key])
                outputs[key].append(texts[key])
            rows.append(dict(block=block + 1, mode=key, packets=len(outputs[key]),
                             renders=engine.calls, render_ms=round(engine.render_ns / 1e6, 3),
                             compute_ms=round((perf_counter_ns() - start) / 1e6, 3)))
        if outputs['always'] != outputs['on_change']:
            raise ValueError('Mismatched partial text')
        yield from rows
    finals = [advance(engine, b'', True, texts[key]) for key, engine in sessions.items()]
    if not finals[0] or finals[0] != finals[1]:
        raise ValueError('Empty or mismatched final transcript')


if __name__ == '__main__':
    import mlx_speech

    model = mlx_speech.asr.load(str(MODEL))

    def stream():
        return model.stream_session(language='en-US', att_context_size=(56, 3))

    data = (Path(sys.argv[1]) / 'banana.pcm').read_bytes()
    data += bytes(-len(data) % (2240 * 32))
    list(compare(stream, data, blocks=1))
    results = list(compare(stream, data))
    writer = csv.DictWriter(sys.stdout, fieldnames=results[0], lineterminator='\n')
    writer.writeheader()
    writer.writerows(results)
