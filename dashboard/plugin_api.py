"""Profile-scoped Desktop voice preview. No tool dispatch or background agent."""
import asyncio
import base64
import io
import json
import re
import secrets
import wave
from contextlib import suppress
from importlib.util import find_spec
from typing import Literal
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field



def require_enabled():
    # Desktop copies are app-wide. An installed copy is not a profile grant.
    from hermes_cli.config import load_config_readonly
    plugins = load_config_readonly().get("plugins") or {}
    name = "hermes-full-duplex"
    if (name not in (plugins.get("enabled") or [])
            or name in (plugins.get("disabled") or [])):
        raise HTTPException(403, "Enable Full Duplex in this profile.")


router = APIRouter(dependencies=[Depends(require_enabled)])
turns = {}


def owner():
    from hermes_constants import get_hermes_home
    return get_hermes_home().resolve()


def deepgram_key():
    from agent.secret_scope import get_secret_str
    return get_secret_str("DEEPGRAM_API_KEY").strip()


def local_ready():
    folder = owner() / "models" / "parakeet-tdt-0.6b-v2"
    return (find_spec("parakeet_mlx") is not None
            and (folder / "model.safetensors").is_file()
            and (folder / "config.json").is_file())


@router.get("/status")
def status():
    from hermes_cli.config import load_config_readonly
    cfg = load_config_readonly()
    return {k: (cfg.get(k) or {}).get("provider") for k in ("tts", "stt")} | {
        "deepgram": bool(deepgram_key()), "parakeet": local_ready(),
        "profile": owner().name if owner().parent.name == "profiles" else "default",
    }


def wav_url(data):
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as out:
        out.setparams((1, 2, 16000, 0, "NONE", ""))
        out.writeframes(data)
    return "data:audio/wav;base64," + base64.b64encode(buffer.getvalue()).decode()


class Hermes:
    def __init__(self):
        self.data = bytearray()

    async def open(self):
        pass

    async def feed(self, data, end):
        self.data.extend(data)
        if end:
            from hermes_cli.web_models import AudioTranscriptionRequest
            from hermes_cli.web_routers.audio import transcribe_audio_upload
            payload = AudioTranscriptionRequest(data_url=wav_url(self.data),
                                                mime_type="audio/wav")
            result = await transcribe_audio_upload(payload)
            return result["transcript"]

    async def close(self):
        self.data.clear()


def deepgram_url(terms):
    params = dict(model="nova-3", language="multi", language_hint=["en", "tl"],
                  encoding="linear16", sample_rate=16000, channels=1,
                  punctuate="true", keyterm=terms, endpointing=250,
                  interim_results="true")
    return "wss://api.deepgram.com/v1/listen?" + urlencode(params, doseq=True)


class Deepgram:
    def __init__(self, terms):
        self.terms = terms
        self.text = ""
        self.socket = None
        self.reader = None

    async def open(self):
        from websockets.asyncio.client import connect
        key = deepgram_key()
        if not key:
            raise HTTPException(409, "Configure Deepgram in this profile.")
        self.socket = await connect(
            deepgram_url(self.terms), additional_headers={"Authorization": "Token " + key},
            open_timeout=6, close_timeout=1, max_size=262144, proxy=None)
        self.reader = asyncio.create_task(self.receive())

    def accept(self, event):
        if event["type"] == "Error":
            raise ValueError("Deepgram stream failed")
        if event["type"] == "Results" and event.get("is_final"):
            segment = event["channel"]["alternatives"][0]["transcript"].strip()
            self.text = (self.text + " " + segment).strip()
            if len(self.text) > 16000:
                raise ValueError("Turn too long")

    async def receive(self):
        async for message in self.socket:
            event = json.loads(message)
            if event["type"] == "Metadata":
                return self.text
            self.accept(event)
        raise ConnectionError("Stream ended before metadata")

    async def feed(self, data, end):
        if data:
            await self.socket.send(data)
        if end:
            await self.socket.send(json.dumps({"type": "CloseStream"}))
            return await asyncio.wait_for(self.reader, 8)

    async def close(self):
        if self.reader:
            self.reader.cancel()
            await asyncio.gather(self.reader, return_exceptions=True)
        if self.socket:
            await self.socket.close()


class Parakeet:
    """Use a local MLX checkpoint only. No download or cloud fallback."""
    stream = None

    async def open(self):
        if not local_ready():
            raise HTTPException(409, "Local English Parakeet is unavailable.")
        from parakeet_mlx import from_pretrained
        folder = owner() / "models" / "parakeet-tdt-0.6b-v2"
        model = await asyncio.to_thread(from_pretrained, str(folder))
        self.stream = model.transcribe_stream(context_size=(128, 2), depth=1)
        self.stream.__enter__()

    def decode(self, data, end):
        import mlx.core as mx
        import numpy as np
        if end:
            data += bytes(16000)
        if data:
            samples = np.frombuffer(data, dtype="<i2").astype(np.float32) / 32768
            self.stream.add_audio(mx.array(samples))
        if end:
            return self.stream.result.text.strip()

    async def feed(self, data, end):
        return await asyncio.to_thread(self.decode, data, end)

    async def close(self):
        if self.stream:
            await asyncio.to_thread(self.stream.__exit__, None, None, None)


class Start(BaseModel):
    asr: Literal["hermes", "deepgram", "parakeet"]
    terms: list[str] = Field(default_factory=list, max_length=12)


class Packet(BaseModel):
    id: str = Field(max_length=64)
    sequence: int = Field(ge=0)
    audio: str = Field(max_length=65536)
    end: bool = False


class Turn:
    def __init__(self, engine):
        self.owner = owner()
        self.id = secrets.token_hex(16)
        self.engine = engine
        self.sequence = self.size = 0
        self.lock = asyncio.Lock()
        self.timer = None

    def touch(self):
        if self.timer:
            self.timer.cancel()
        self.timer = asyncio.get_running_loop().call_later(
            15, lambda: asyncio.create_task(self.expire()))

    async def expire(self):
        async with self.lock:
            await self.close()

    async def close(self):
        if turns.pop(self.id, None) is self:
            if self.timer:
                self.timer.cancel()
            with suppress(Exception):
                await self.engine.close()


@router.post("/start")
async def start(request: Start):
    if len(turns) >= 4 or any(t.owner == owner() for t in turns.values()):
        raise HTTPException(409, "Finish the active voice turn first.")
    if any(not re.fullmatch(r"[a-zA-Z][a-zA-Z0-9]{2,23}", t) for t in request.terms):
        raise HTTPException(422, "Invalid speech hint.")
    engines = {"hermes": Hermes, "parakeet": Parakeet,
               "deepgram": lambda: Deepgram(request.terms)}
    turn = Turn(engines[request.asr]())
    turns[turn.id] = turn
    try:
        await turn.engine.open()
        turn.touch()
        return {"id": turn.id}
    except (Exception, asyncio.CancelledError) as exc:
        await turn.close()
        if isinstance(exc, (HTTPException, asyncio.CancelledError)):
            raise
        raise HTTPException(503, "Could not start recognition.") from None


def lookup(key):
    turn = turns.get(key)
    if not turn or turn.owner != owner():
        raise HTTPException(404, "Voice turn expired.")
    return turn


@router.post("/cancel")
async def cancel(packet: Packet):
    await lookup(packet.id).expire()
    return {}


@router.post("/chunk")
async def chunk(packet: Packet):
    turn = lookup(packet.id)
    async with turn.lock:
        lookup(packet.id)
        try:
            data = base64.b64decode(packet.audio, validate=True)
            turn.size += len(data)
            if (turn.sequence != packet.sequence or packet.sequence > 256
                    or len(data) % 2 or (not data and not packet.end)
                    or turn.size > 16000 * 2 * 32):
                raise HTTPException(400, "Invalid speech sequence or duration.")
            turn.sequence += 1
            turn.touch()
            text = await turn.engine.feed(data, packet.end)
            if packet.end:
                await turn.close()
                return {"text": text}
            return {}
        except (Exception, asyncio.CancelledError) as exc:
            await turn.close()
            if isinstance(exc, (HTTPException, asyncio.CancelledError)):
                raise
            raise HTTPException(503, "Speech recognition failed.") from None


class Message(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=4000)


class Question(BaseModel):
    provider: str = Field(pattern=r"^[a-zA-Z0-9_.:-]{1,100}$")
    model: str = Field(min_length=1, max_length=200)
    messages: list[Message] = Field(min_length=1, max_length=7)


@router.post("/reply")
def reply(question: Question):
    from agent.auxiliary_client import resolve_provider_client
    if (question.provider.lower() in ("auto", "default")
            or question.messages[-1].role != "user"):
        raise HTTPException(400, "Choose a configured talker.")
    try:
        client, model = resolve_provider_client(question.provider, question.model)
        system = {"role": "system", "content": (
            "You are Hermes in voice preview. Answer in one or two conversational "
            "sentences. Match the user's language. You can only converse. Never "
            "claim to see the screen, run tools or perform work.")}
        if not client or not model:
            raise ValueError("Model unavailable")
        result = client.chat.completions.create(
            model=model, messages=[system] + [m.model_dump() for m in question.messages],
            max_tokens=250, timeout=30)
        text = result.choices[0].message.content.strip()
        if text:
            return {"text": text[:4000]}
    except Exception:
        pass
    raise HTTPException(503, "The selected voice model did not answer.")


@router.post("/speak")
async def speak(message: Message):
    from hermes_cli.web_models import TTSSpeakRequest
    from hermes_cli.web_routers.audio import speak_text
    result = await speak_text(TTSSpeakRequest(text=message.content))
    return {"audio": result["data_url"]}
