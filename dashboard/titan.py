"""ME3 v1 streaming ASR. Only the operator can configure physical endpoints."""
import asyncio
import json
import secrets
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path.home() / ".hermes/voice/titan"
MODELS = {
    "titan-unified": ("nvidia/parakeet-unified-en-0.6b", 19160),
    "titan-eou": ("nvidia/parakeet_realtime_eou_120m-v1", 19161),
    "titan-nemotron": ("nvidia/nemotron-3.5-asr-streaming-0.6b", 19162),
    "titan-whisper": ("openai/whisper-large-v3-turbo", 19163),
}


def endpoint(url):
    if not isinstance(url, str):
        raise ValueError("Invalid ASR endpoint")
    p = urlsplit(url)
    if (not p.hostname or p.username is not None or p.query or p.fragment or
            p.scheme != "wss" and not (p.scheme == "ws" and p.hostname in ("127.0.0.1", "::1"))):
        raise ValueError("Use WSS or an SSH loopback tunnel")
    return url


def configured(name):
    _, port = MODELS[name]
    path = ROOT / "endpoints.json"
    settings = json.loads(path.read_text()) if path.exists() else {}
    url = endpoint(settings.get(name, f"ws://127.0.0.1:{port}/v1/asr/stream"))
    secret = ROOT / "token"
    if secret.stat().st_mode & 0o077:
        raise ValueError("ASR token must be private")
    token = secret.read_text().strip()
    if len(token) < 32 or not token.isascii() or not token.isprintable():
        raise ValueError("Invalid ASR token")
    return Client(name, url, token)


class Client:
    """One session, one active utterance. Dropped audio is never replayed."""

    def __init__(self, name, url, token):
        self.name, self.url, self.token = name, endpoint(url), token
        self.ws = self.reader = None
        self.share_hints = False
        self.boosting = False

    async def connect(self):
        from websockets.asyncio.client import connect

        class Direct(connect):
            def process_redirect(self, exc):
                return exc

        if self.ws and self.ws.close_code is None:
            return
        async with asyncio.timeout(6):
            ws = await Direct(self.url, additional_headers={"Authorization": "Bearer " + self.token},
                              proxy=None, max_size=65536, compression=None, close_timeout=1)
            try:
                ready = json.loads(await ws.recv())
                if (ready.get("type") != "ready" or ready.get("version") != 1 or
                        ready.get("model") != MODELS[self.name][0] or ready.get("sample_rate") != 16000):
                    raise ValueError("Unexpected streaming ASR endpoint")
            except BaseException:
                await ws.close()
                raise
            self.ws = ws
            self.boosting = ready.get("phrase_boosting") is True

    async def receive(self):
        revision = -1
        while True:
            event = json.loads(await self.ws.recv())
            kind, rev, text = event.get("type"), event.get("revision"), event.get("text")
            if (kind not in ("partial", "final") or event.get("id") != self.uid or
                    type(rev) is not int or rev < 0 or rev < revision or
                    not isinstance(text, str) or len(text) > 4000):
                raise ValueError("Invalid ASR event")
            if kind == "final":
                if not self.ending:
                    raise ValueError("Early ASR final")
                return text.strip()
            if rev > revision:
                self.partial, revision = text.strip(), rev
                if self.partial:
                    self.first.set()

    async def feed(self, pcm, end, *, hints=()):
        async with asyncio.timeout(8 if end else 6):
            if self.reader is None:
                await self.connect()
                self.uid, self.partial, self.ending = secrets.token_hex(12), "", False
                self.first = asyncio.Event()
                request = {"type": "start", "id": self.uid}
                if self.share_hints and hints:
                    if not self.boosting:
                        raise ValueError("This endpoint does not support phrase boosting")
                    request["hints"] = list(hints)
                await self.ws.send(json.dumps(request))
                self.reader = asyncio.create_task(self.receive())
            if self.reader.done():
                await self.reader
                raise ValueError("Unexpected completed ASR stream")
            for i in range(0, len(pcm), 5120):
                await self.ws.send(pcm[i:i+5120])
            if not end:
                return self.partial
            self.ending = True
            await self.ws.send(json.dumps({"type": "end", "id": self.uid}))
            text = await self.reader
            self.reader = None
            return text

    async def close(self):
        if self.reader:
            self.reader.cancel()
            await asyncio.gather(self.reader, return_exceptions=True)
            self.reader = None
        if self.ws:
            await self.ws.close()
            self.ws = None


def pressure():
    """Mac snapshot on explicit request only. Unknown metrics stay unknown."""
    import plistlib
    import subprocess
    import time

    def read(*args):
        return subprocess.check_output(args, timeout=.4, stderr=subprocess.DEVNULL)

    try:
        level = int(read('/usr/sbin/sysctl', '-n', 'kern.memorystatus_vm_pressure_level'))
        memory = {1: False, 2: True, 4: True}.get(level)
    except (OSError, ValueError, subprocess.SubprocessError):
        memory = None
    samples = []
    for i in range(3):
        try:
            if i:
                time.sleep(.15)
            raw = read('/usr/sbin/ioreg', '-a', '-r', '-c', 'AGXAccelerator', '-d', '1')
            gpu = plistlib.loads(raw)[0]['PerformanceStatistics']['Device Utilization %']
            if type(gpu) is not int or not 0 <= gpu <= 100:
                return memory, None
            samples.append(gpu)
        except (OSError, KeyError, IndexError, TypeError, ValueError, plistlib.InvalidFileException,
                subprocess.SubprocessError):
            return memory, None
    return memory, sorted(samples)[1]


async def available(timeout=1.5):
    """One authenticated ready event per configured model. No speech session."""
    async def probe(name):
        try:
            client = configured(name)
            try:
                async with asyncio.timeout(timeout):
                    await client.connect()
                return name
            finally:
                await client.close()
        except Exception:
            return None

    names = ('titan-eou', 'titan-nemotron', 'titan-unified', 'titan-whisper')
    results = await asyncio.gather(*(probe(name) for name in names))
    return next((name for name in results if name), None)


async def check(status):
    eligible = status.get('speaker') and status.get('enrolled') and not status.get('reenroll')
    memory, gpu = await asyncio.to_thread(pressure)
    remote = await available() if eligible else None
    local = 'nemotron' if status.get('nemotron') else None
    busy = bool(memory or (gpu is not None and gpu >= 85))
    return dict(memory=memory, gpu=gpu, remote=remote,
                suggested=remote if remote and (busy or not local) else local)
