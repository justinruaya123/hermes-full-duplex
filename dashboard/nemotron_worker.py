"""Single, offline MLX session per turn. The host owns this process's pipes."""

import json
import select
import struct
import sys
from pathlib import Path
from time import monotonic


def next_context(current, samples, elapsed):
    """Use a larger trained chunk only when decoding is slower than speech."""
    if samples < 10240:
        return current
    ratio = elapsed * 16000 / samples
    if ratio >= 1:
        return 13
    # A 14-frame pass needs ample headroom before returning to 4-frame passes.
    return 3 if ratio < 0.25 else current


def main():
    import mlx_speech
    import numpy as np

    model = mlx_speech.asr.load(str(Path(sys.argv[1]).resolve(strict=True)))

    context = 3

    def stream():
        return model.stream_session(language="en-US", att_context_size=(56, context))

    if "--warm" in sys.argv and not select.select([sys.stdin.buffer], [], [], 0)[0]:
        # Exercise the lazy MLX encoder without reusing its state for speech.
        start = monotonic()
        warm = stream()
        warm.feed(np.zeros(10240, dtype=np.float32))
        warm.finalize()
        context = next_context(context, 10240, monotonic() - start)
        del warm

    session = None
    while select.select([sys.stdin.buffer], [], [], 120)[0]:
        header = sys.stdin.buffer.read(5)
        if not header:
            break
        size, end = struct.unpack(">I?", header)
        if size > 65536 or size % 2:
            raise ValueError("Invalid PCM length")
        pcm = sys.stdin.buffer.read(size)
        if len(pcm) != size:
            break
        # Empty non-final packets are reserved for a private reset, never audio.
        if not size and not end:
            session = None
            print("null", flush=True)
            continue
        # Time only this worker's processing. Never include waiting for PCM.
        start = monotonic()
        if session is None:
            elapsed = samples = 0
            session = stream()
        if pcm:
            session.feed(np.frombuffer(pcm, dtype="<i2").astype(np.float32) / 32768)
        if end:
            session.finalize()
        text = session.result().text.strip()
        elapsed += monotonic() - start
        samples += size // 2
        if end:
            context = next_context(context, samples, elapsed)
            session = None
        print(json.dumps(text), flush=True)
        del pcm


if __name__ == "__main__":
    main()
