"""Session-local AVFoundation renderer. No microphone, playback or disk audio."""

import io
import json
from pathlib import Path
import struct
import sys
import threading
import time
import wave


def render(synth, text):
    import av
    import numpy as np
    from AVFoundation import AVSpeechUtterance
    from Foundation import NSDate, NSRunLoop

    done = threading.Event()
    chunks = []
    rate = None
    errors = []

    def receive(buffer):
        nonlocal rate
        try:
            frames = buffer.frameLength()
            if not frames:
                done.set()
                return
            fmt = buffer.format()
            if fmt.channelCount() != 1 or not buffer.floatChannelData():
                raise ValueError("Expected mono float output")
            rate = int(fmt.sampleRate())
            # PyObjC counts floats here. Own the samples before returning to AV.
            chunks.append(bytes(buffer.floatChannelData()[0].as_buffer(frames)))
        except Exception as exc:
            errors.append(exc)
            done.set()

    utterance = AVSpeechUtterance.speechUtteranceWithString_(text)
    synth.writeUtterance_toBufferCallback_(utterance, receive)
    deadline = time.monotonic() + 18
    loop = NSRunLoop.currentRunLoop()
    while not done.is_set() and time.monotonic() < deadline:
        loop.runUntilDate_(NSDate.dateWithTimeIntervalSinceNow_(0.005))
    if errors or not chunks or not done.is_set():
        raise RuntimeError("macOS synthesis failed")

    samples = np.frombuffer(b"".join(chunks), dtype="float32").reshape(1, -1)
    frame = av.AudioFrame.from_ndarray(samples, format="flt", layout="mono")
    frame.sample_rate = rate
    resampler = av.AudioResampler(format="s16", layout="mono", rate=16000)
    out = io.BytesIO()
    with wave.open(out, "wb") as wav:
        wav.setparams((1, 2, 16000, 0, "NONE", "not compressed"))
        for block in resampler.resample(frame) + resampler.resample(None):
            wav.writeframesraw(block.to_ndarray().tobytes())
    return out.getvalue()


def main():
    sys.path.append(str(Path.home() / ".hermes/voice/mac-speech/lib"))
    import objc
    from AVFoundation import AVSpeechSynthesizer

    synth = AVSpeechSynthesizer.new()
    for line in sys.stdin.buffer:
        with objc.autorelease_pool():
            audio = render(synth, json.loads(line))
            sys.stdout.buffer.write(struct.pack(">I", len(audio)) + audio)
            sys.stdout.buffer.flush()
            del audio


if __name__ == "__main__":
    main()
