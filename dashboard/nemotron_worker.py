"""Single, offline MLX session per turn. The host owns this process's pipes."""

import base64
import json
import select
import sys
from pathlib import Path

import mlx_speech
import numpy as np


def main():
    model = mlx_speech.asr.load(str(Path(sys.argv[1]).resolve(strict=True)))
    session = None
    while select.select([sys.stdin.buffer], [], [], 120)[0]:
        line = sys.stdin.buffer.readline(131072)
        if not line:
            break
        packet = json.loads(line)
        if session is None:
            session = model.stream_session(language="en-US", att_context_size=(56, 13))
        pcm = base64.b64decode(packet["audio"], validate=True)
        if pcm:
            session.feed(np.frombuffer(pcm, dtype="<i2").astype(np.float32) / 32768)
        if packet["end"]:
            session.finalize()
        print(json.dumps(session.result().text.strip()), flush=True)
        if packet["end"]:
            session = None
        del packet, line, pcm


if __name__ == "__main__":
    main()
