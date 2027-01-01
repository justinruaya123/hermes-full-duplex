"""Optional fixed-enrollment Scicom C22_vbjp. No downloads during voice calls."""
import hashlib
import math
from functools import lru_cache
from pathlib import Path

ROOT = Path.home() / ".hermes/voice/scicom-c22-vbjp"
BASE = "https://huggingface.co/Scicom-intl/voice-isolator-cpu/resolve/e5799ee4a33539658cc349a6d1b063694e382e87/"
FILES = {
    "onnx_stream.py": "7006fc06cf3a0a376d59fcfd2ab6ebba8aeae3539541982184c2f15896dce481",
    "config.json": "e3510077fd3898a3974b29daa0abd037e7b10749400360297ccbf8762e5f803f",
    "enroll.onnx": "221dfa6d435d7ec996013a5f3110c6c8e9f59e02bbb7d6831331b36c4ded6029",
    "step.onnx": "c5c820d8ae51474adca5bbee32e0a6a3f567987af5e0d2f7a4a88125e534d02c",
}


def available():
    return all((ROOT / name).is_file() for name in FILES)


def validate(vector):
    if (not isinstance(vector, list) or len(vector) != 256
            or not all(type(v) in (int, float) and math.isfinite(v) and abs(v) < 1e6 for v in vector)
            or not any(vector)):
        raise ValueError("Invalid Scicom enrollment")
    return vector


def verify(folder):
    for name, expected in FILES.items():
        if hashlib.sha256((folder / name).read_bytes()).hexdigest() != expected:
            raise ValueError(f"Wrong Scicom revision for {name}")


def install():
    import tempfile
    from urllib.request import urlopen

    if ROOT.exists():
        verify(ROOT)
        return
    ROOT.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=ROOT.parent) as tmp:
        for name in FILES:
            folder = "voice_isolator/" if name.endswith(".py") else "agent/int8/"
            with urlopen(BASE + folder + name, timeout=60) as source:
                (Path(tmp) / name).write_bytes(source.read(32 * 1024 * 1024))
        verify(Path(tmp))
        Path(tmp).rename(ROOT)


@lru_cache(maxsize=1)
def runtime(root):
    from importlib.util import module_from_spec, spec_from_file_location

    verify(root)
    spec = spec_from_file_location("scicom_stream", root / "onnx_stream.py")
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    # Only immutable ONNX sessions are cached. Each turn gets its own rings.
    module.load_model(str(root), 1)
    return module


def stream():
    return runtime(ROOT).OnnxStream(ROOT, live_enroll=False, max_frames=16)


def enroll(samples):
    import numpy as np

    model = stream()
    audio = np.frombuffer(b"".join(samples), "<i2").astype(np.float32) / 32768
    model.set_enrollment(audio)
    return validate(model.emb.flatten().tolist())


class PauseSignal:
    """Keep clean prosody for Smart Turn only, never for ASR or the listener."""

    def __init__(self, delay):
        self.previous = bytes(2 * delay)
        self.energy = self.residual = 0.0

    def select(self, original, isolated):
        import numpy as np

        if self.previous is None:
            return isolated
        delayed = self.previous + original
        x = np.frombuffer(delayed[:len(original)], "<i2").astype(np.float32)
        y = np.frombuffer(isolated, "<i2")
        # A 30 dB residual margin is deliberately conservative. Once the
        # signals diverge, never switch back in the middle of a pause.
        self.energy += float(x @ x)
        diff = x - y
        self.residual += float(diff @ diff)
        if self.residual * 1000 > self.energy:
            self.previous = None
            return isolated
        self.previous = delayed[len(original):]
        return original


class Isolator:
    """Use the same sample clock even with 32 ms frames and fractional resampling."""

    def __init__(self, vector):
        import numpy as np

        self.model = stream()
        self.model.emb = np.array(validate(vector), dtype=np.float32).reshape(self.model.emb.shape)
        # Bridge 10 ms hops to arbitrary packets with less than one extra hop.
        self.delay = self.model.delay + self.model.hop - 1
        self.carry = bytes(2 * (self.model.hop - 1))

    def __call__(self, data, end):
        import numpy as np

        samples = np.frombuffer(data, "<i2").astype(np.float32) / 32768
        if end:
            samples = np.pad(samples, (0, self.model.delay + self.model.hop - 1))
        y = self.model.push(samples)
        if not np.isfinite(y).all():
            raise ValueError("Nonfinite isolated audio")
        output = self.carry + np.rint(np.clip(y * 32768, -32768, 32767)).astype("<i2").tobytes()
        count = len(data) + (2 * self.delay if end else 0)
        if len(output) < count:
            raise ValueError("Truncated isolated audio")
        self.carry = output[count:]
        return output[:count]


if __name__ == "__main__":
    install()
    runtime(ROOT)
    print("Scicom 22M Agent ready for local enrollment.")
