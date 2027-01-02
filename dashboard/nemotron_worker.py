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


def align_onset(pcm):
    """Handle surplus digital silence or align a quiet onset, once at decoder start."""
    import numpy as np

    # Native and resampled streams can start at different packet offsets.
    # Normalize long digital silence on their common 8 ms grid. The small
    # rounding allowance absorbs resampler ringing without cutting any sound.
    if len(pcm) >= 7168 and not any(pcm[:4096]):
        nonzero = np.flatnonzero(np.frombuffer(pcm, dtype="<i2"))
        if nonzero.size:
            onset = (int(nonzero[0]) + 64) // 128 * 128
            if onset >= 2560:
                # Put the first 960 ms of features within reach of the
                # early packet. The Voice ID and VAD inputs stay untouched.
                # Short pre-roll uses the 32 ms capture grid. A full
                # 320 ms prefix can carry additional 40 ms wire packets.
                lead_ms = 260 if onset >= 5120 else 263
                shift = (onset - lead_ms * 16) * 2
                return pcm[shift:] if shift >= 0 else bytes(-shift) + pcm
    # Keep all acoustic evidence. A noisy room or ambiguous onset gets no edit.
    count = min(12, len(pcm) // 1024)
    if count < 7:
        return pcm
    frames = np.frombuffer(pcm, dtype="<i2", count=count * 512).reshape(count, 512)
    power = np.mean(frames.astype(np.float32) ** 2, axis=1)
    active = np.flatnonzero(power >= 64 ** 2)
    if len(active) < 2 or active[1] != active[0] + 1:
        return pcm
    start = int(active[0])
    if not 5 <= start <= 10 or start == 8 or np.max(power[:start]) > 16 ** 2:
        return pcm
    if start < 8:
        return bytes((8 - start) * 1024) + pcm
    trim = (start - 8) * 1024
    return pcm[trim:] if not any(pcm[:trim]) else pcm


def advance(session, pcm, end, previous):
    """The MLX stream appends tokens. Render a new hypothesis only on change."""
    import numpy as np

    emitted = session.feed(np.frombuffer(pcm, dtype="<i2").astype(np.float32) / 32768) if pcm else ()
    if end:
        session.finalize()
    if not emitted and not end:
        return previous
    return session.result().text.strip()


def preview(session):
    """Flush a private MLX snapshot. Only the ring buffers are written in place."""
    from copy import copy

    def cache(source):
        dest = copy(source)
        dest.buffer = copy(source.buffer)
        return dest

    branch = copy(session)
    branch.tokens = session.tokens.copy()
    branch.frame_indices = session.frame_indices.copy()
    branch.mel = copy(session.mel)
    branch.encoder = copy(session.encoder)
    branch.encoder.mel_history = cache(session.encoder.mel_history)
    branch.encoder.layers = [type(s)(attention=cache(s.attention), convolution=cache(s.convolution))
                             for s in session.encoder.layers]
    if getattr(session.model, "tokens", None) is session.tokens:
        # The acoustic prefix proxy also owns a token cursor.
        branch.model = copy(session.model)
        branch.model.tokens = branch.tokens
    # Flush one 40 ms wire frame of silence into the copy only. This
    # lets the recognizer resolve trailing sounds and punctuation without
    # waiting for more microphone packets or advancing the real endpoint.
    import numpy as np
    branch.feed(np.zeros(640, dtype=np.float32))
    branch.finalize()
    return branch.result().text.strip()


def main():
    import mlx.core as mx
    import mlx_speech
    import numpy as np

    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from bias import BiasedJoint, PrefixBias, compile_bias

    # Bound reusable buffers independently of weights, stream state and PCM.
    mx.set_cache_limit(96 * 1024**2)
    model = mlx_speech.asr.load(str(Path(sys.argv[1]).resolve(strict=True)))

    context = 3

    def stream():
        return model.stream_session(language="en-US", att_context_size=(56, context))

    if "--warm" in sys.argv and not select.select([sys.stdin.buffer], [], [], 0)[0]:
        # Exercise the lazy MLX encoder without reusing its state for speech.
        # Lazy compilation is not a measure of steady-state throughput.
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
        if size == 0x40000000 and not end and session is not None:
            print(json.dumps(preview(session)), flush=True)
            continue
        # A bounded prefix on the first packet carries only tokenizer IDs.
        # No extra pipe round trip, no hints on subsequent turns by default.
        bias = None
        if size & 0x80000000:
            size &= 0x7fffffff
            length, = struct.unpack(">H", sys.stdin.buffer.read(2))
            if session is not None or not size or not 0 < length <= 4096:
                raise ValueError("Invalid hint header")
            boundary, paths = json.loads(sys.stdin.buffer.read(length))
            if not 0 < len(paths) <= 16 or any(not 0 < len(path) <= 32 for path in paths):
                raise ValueError("Invalid hint paths")
            bias = PrefixBias(paths, boundary)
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
            elapsed = samples = overruns = 0
            text = ""
            if not end:
                pcm = align_onset(pcm)
            session = stream()
            if bias:
                runtime = session.model
                vectors = compile_bias(runtime, bias, 0.8, 4.0)
                session.model = BiasedJoint(runtime, session.tokens, *vectors)
        text = advance(session, pcm, end, text)
        duration = monotonic() - start
        elapsed += duration
        samples += size // 2
        # One delayed Metal dispatch must not make the next speaker wait
        # for a 14-frame chunk. Still adapt under sustained overload.
        if size and duration >= size / 32000:
            overruns += 1
        if end:
            if context == 13 or overruns >= 2:
                context = next_context(context, samples, elapsed)
            session = None
        print(json.dumps(text), flush=True)
        del pcm


if __name__ == "__main__":
    main()
