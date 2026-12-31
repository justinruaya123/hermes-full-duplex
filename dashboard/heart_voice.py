"""Local Kokoro Heart renderer. The desktop owns device selection and playback."""

import io
import json
import struct
import sys
import wave
from pathlib import Path

CACHE_LIMIT = 512 * 1024**2


def render(model, text):
    import numpy as np

    cue = text == "Hmm."
    result = model.generate(text, voice="af_heart", sample_rate=24000,
                            speed=1.18 if cue else 1.0)
    samples = np.asarray(result.audio).reshape(-1)
    if not samples.size or not np.isfinite(samples).all():
        raise ValueError("Invalid Heart output")
    # Keep the attack, release and all punctuation pauses inside the utterance.
    active = np.flatnonzero(np.abs(samples) > 0.001)
    if not active.size:
        raise ValueError("Silent Heart output")
    rate = result.sample_rate
    samples = samples[max(0, active[0] - rate // 25):active[-1] + rate // 12]
    pcm = (np.clip(samples, -1, 1) * 32767).astype("<i2")
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wav:
        wav.setparams((1, 2, rate, 0, "NONE", "not compressed"))
        wav.writeframes(pcm.tobytes())
    return buf.getvalue()


def main():
    import mlx.core as mx
    from kokoro_mlx import KokoroTTS

    # Variable-length utterances otherwise retain gigabytes of unused Metal
    # buffers. This bounds reuse in this worker, never model weights or audio.
    mx.set_cache_limit(CACHE_LIMIT)

    model = KokoroTTS.from_pretrained(Path(sys.prefix) / "../model")
    for line in sys.stdin.buffer:
        audio = render(model, json.loads(line))
        sys.stdout.buffer.write(struct.pack(">I", len(audio)) + audio)
        sys.stdout.buffer.flush()


if __name__ == "__main__":
    main()
