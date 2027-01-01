"""Isolated bilingual MLX replay. Rolling prefixes, never a live provider."""
import asyncio
import json
from pathlib import Path
import struct
import sys
from unittest.mock import patch


class Prefix:
    """One verified short utterance, refreshed at most once per 960 ms of audio."""

    def __init__(self, decode):
        self.decode = decode
        self.reset()

    def reset(self):
        self.audio = bytearray()
        self.next_size = 800 * 32
        self.text = ''

    def feed(self, data, end):
        if not data and not end:
            self.reset()
            return None
        if len(self.audio) + len(data) > 8 * 32000:
            raise ValueError('Whisper prefix replay requires short clips')
        self.audio.extend(data)
        if end or len(self.audio) >= self.next_size:
            self.text = self.decode(bytes(self.audio))
            self.next_size = len(self.audio) + 960 * 32
        text = self.text
        if end:
            self.reset()
        return text


def replay_worker(api):
    """Use the same verified PCM pipe and cleanup path in an isolated probe."""
    home = Path.home() / '.hermes/voice/mlx-stt'
    python = (home / '.venv/bin/python').absolute()
    model = (home / 'model').resolve(strict=True)
    if not python.is_file() or not (model / 'weights.safetensors').is_file():
        raise RuntimeError('Install local MLX Whisper Turbo before this comparison')

    async def worker(cls, *, reserve):
        async with cls.spawn_lock:
            proc = cls.idle
            if proc is None or proc.returncode is not None:
                proc = await asyncio.create_subprocess_exec(
                    str(python), '-I', '-B', '-u', str(Path(__file__).resolve()), str(model),
                    env={'HOME': str(Path.home()), 'PATH': '/usr/bin:/bin', 'HF_HUB_OFFLINE': '1'},
                    stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE)
            cls.idle = None if reserve else proc
            return proc

    return patch.object(api.Nemotron, 'worker', classmethod(worker))


def recognizer(folder):
    import mlx.core as mx
    import numpy as np
    from mlx_whisper.audio import log_mel_spectrogram, pad_or_trim
    from mlx_whisper.decoding import DecodingOptions, decode
    from mlx_whisper.load_models import load_model

    mx.set_cache_limit(512 * 1024**2)
    model = load_model(folder, dtype=mx.float16)
    # mlx-whisper 0.4.3 uses a fixed positional table. Limit this isolated
    # encoder to eight seconds instead of padding every prefix to thirty.
    model.encoder._positional_embedding = model.encoder._positional_embedding[:400]
    options = DecodingOptions(language='tl', task='transcribe', temperature=0,
                              prompt='Taglish. Magandang umaga, can we go over our plans?',
                              sample_len=64)

    def transcribe(pcm):
        samples = mx.array(np.frombuffer(pcm, '<i2').astype(np.float32) / 32768)
        mel = log_mel_spectrogram(pad_or_trim(samples, 8 * 16000), n_mels=model.dims.n_mels)
        return decode(model, mel, options).text.strip()

    return transcribe


def main():
    decode = recognizer(sys.argv[1])
    decode(bytes(25600))
    stream = Prefix(decode)
    inp = sys.stdin.buffer
    while header := inp.read(5):
        size, end = struct.unpack('>I?', header)
        if size > 65536 or size % 2:
            raise ValueError('Expected plain PCM16 without model-specific hints')
        data = inp.read(size)
        if len(data) != size:
            raise EOFError('Short input packet')
        print(json.dumps(stream.feed(data, end)), flush=True)


if __name__ == '__main__':
    main()
