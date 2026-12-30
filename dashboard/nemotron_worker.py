"""Single, offline MLX session per turn. The host owns this process's pipes."""

import json
import select
import struct
import sys
from pathlib import Path

import mlx_speech
import numpy as np


def main():
    model = mlx_speech.asr.load(str(Path(sys.argv[1]).resolve(strict=True)))

    def stream():
        return model.stream_session(language="en-US", att_context_size=(56, 3))

    if "--warm" in sys.argv:
        # Exercise the lazy MLX encoder without reusing its state for speech.
        warm = stream()
        warm.feed(np.zeros(10240, dtype=np.float32))
        warm.finalize()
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
        if session is None:
            session = stream()
        if pcm:
            session.feed(np.frombuffer(pcm, dtype="<i2").astype(np.float32) / 32768)
        if end:
            session.finalize()
        print(json.dumps(session.result().text.strip()), flush=True)
        if end:
            session = None
        del pcm


if __name__ == "__main__":
    main()
