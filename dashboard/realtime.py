"""Single-user, default-profile Live transport. No microphone or tool access."""

import asyncio
import base64
import hashlib
import hmac
import json
import os
import re
import secrets
import struct
import sys
from contextlib import contextmanager, suppress
from importlib import import_module
from functools import lru_cache
from pathlib import Path
from threading import Lock

from websockets.asyncio.server import serve
from websockets.exceptions import ConnectionClosed

if __package__:
    from . import plugin_api as api, pronunciation, titan
else:
    import plugin_api as api
    import pronunciation
    import titan


english_phones = None
HOME = Path.home() / ".hermes"
DATA = Path.home() / "Library/Application Support/Hermes/plugin-files/data/hermes-full-duplex"
HEADER = struct.Struct("!IIB")
MAC_LIB = HOME / "voice/mac-speech/lib"
HEART = HOME / "voice/kokoro-heart"


def heart_ready():
    return all((HEART / name).is_file() for name in (
        "env/bin/python", "model/config.json", "model/kokoro-v1_0.safetensors",
        "model/voices/af_heart.safetensors",
    ))


class MacVoice:
    """One renderer for this Live connection, with one in-flight utterance."""

    python = sys.executable
    script = "mac_voice.py"
    name = "macOS"
    cold_timeout = 20
    environment = {}

    def __init__(self):
        self.process = None
        self.lock = asyncio.Lock()

    async def close(self):
        proc, self.process = self.process, None
        if proc is not None:
            if proc.returncode is None:
                with suppress(ProcessLookupError):
                    proc.kill()
            await proc.wait()

    async def render(self, text):
        async with self.lock:
            try:
                cold = self.process is None or self.process.returncode is not None
                async with asyncio.timeout(self.cold_timeout if cold else 20):
                    if cold:
                        self.process = await asyncio.create_subprocess_exec(
                            self.python, "-I", "-B", str(Path(__file__).with_name(self.script)),
                            stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
                            stderr=asyncio.subprocess.DEVNULL,
                            env={"HOME": str(Path.home()), "PATH": "/usr/bin:/bin", **self.environment},
                        )
                    proc = self.process
                    proc.stdin.write(json.dumps(text).encode() + b"\n")
                    await proc.stdin.drain()
                    size, = struct.unpack(">I", await proc.stdout.readexactly(4))
                    if not 0 < size <= 16 * 1024 * 1024:
                        raise ValueError("Invalid WAV size")
                    wav = await proc.stdout.readexactly(size)
                    return "data:audio/wav;base64," + base64.b64encode(wav).decode()
            except asyncio.CancelledError:
                await self.close()
                raise
            except (OSError, ValueError, EOFError) as exc:
                await self.close()
                raise api.HTTPException(503, f"{self.name} synthesis failed.") from exc


class HeartVoice(MacVoice):
    """Reuse only short, validated utterances within this one connection."""

    def __init__(self):
        super().__init__()
        self.clips = {}

    def remember(self, text, audio):
        if len(text) <= 48 and len(audio) <= 192 * 1024 and text not in self.clips:
            if len(self.clips) >= 8:
                del self.clips[next(iter(self.clips))]
            self.clips[text] = audio

    async def render(self, text):
        return self.clips.get(text) or await super().render(text)

    async def close(self):
        self.clips.clear()
        await super().close()

    python = str(HEART / "env/bin/python")
    script = "heart_voice.py"
    name = "Kokoro Heart"
    cold_timeout = 35  # Below the 40 s Desktop deadline, even on a busy Mac.
    environment = {"HF_HUB_OFFLINE": "1", "OMP_NUM_THREADS": "1",
                   "TOKENIZERS_PARALLELISM": "false"}


async def authenticate(ws, key):
    # Prove both peers know the per-launch secret. Never put it in a URL.
    nonce = secrets.token_hex(32)
    await ws.send(nonce)
    salt, proof = json.loads(await ws.recv())
    if not re.fullmatch("[0-9a-f]{32}", salt):
        return False

    def sign(role):
        message = (role + ":" + nonce + salt).encode()
        return hmac.new(key.encode(), message, hashlib.sha256).hexdigest()

    if not hmac.compare_digest(proof, sign("client")):
        return False
    await ws.send(sign("server"))
    return True


def ready():
    api.require_enabled()
    if api.owner() != HOME:
        raise ValueError("Unexpected Hermes profile")
    return dict(profile="default", heart=heart_ready(), semantic=api.TURN_MODEL.is_file(), missing=[], mac=Path("/usr/bin/say").is_file(),
                predictive=api.LISTENER_MODEL.is_file(),
                nemotron=api.nemotron_ready(), speaker=api.SPEAKER_MODEL.is_file()
                and (api.VOICE_RUNTIME / "lib/sherpa_onnx").is_dir(),
                **api.voice_status())


def warm_imports(predictive=False):
    # Local code and optional listener only. The talker waits for a real turn.
    for module in ("faster_whisper.vad", "agent.auxiliary_client", "openai.resources.chat.completions"):
        with suppress(ImportError):
            import_module(module)
    if predictive:
        # Errors surface on the first turn, without blocking speech startup.
        for load in (api.verifier, api.turn_model, api.listener_model):
            with suppress(Exception):
                load()


def warm_session(predictive=False):
    """Off the audio loop, after authentication. No provider or model requests."""
    warm_imports(predictive)
    # Hermes discovers enabled plugins lazily on the first HTTP response.
    # Ask the same question early. Only real responses invoke observers.
    with suppress(Exception):
        import_module("hermes_cli.plugins").has_hook("llm_http_response")


class EarlyReply:
    """At most one private answer in flight. Only the committed request can claim it."""

    def __init__(self):
        self.task = self.claimed = self.preview = None
        self.question = self.source = self.final = self.lead = None
        self.attempted = False

    def begin(self):
        self.discard()
        self.attempted = False

    def discard(self):
        # A request already sent may still finish. Do not kill a shared Heart
        # renderer mid-frame, or surface errors for an abandoned hypothesis.
        self.question = self.source = self.final = self.lead = None

    async def close(self):
        self.discard()
        if self.task and not self.task.done():
            self.task.cancel()
            await asyncio.gather(self.task, return_exceptions=True)

    def offer(self, packet, settings, voice, resolve, spelling=None):
        text = packet.get("provisional")
        if not packet.get("verified") or not text:
            self.discard()
            return
        if (self.question or self.attempted or (self.task and not self.task.done())
                or len(text.split()) < 3 or len(text) > 4000
                or "qwen" not in settings["model"].lower()):
            return
        # The decoder can flush a complete-looking question in the gap
        # before a qualifier. Delay only the speculative request. The normal
        # commit path never waits for another packet or a timer.
        if not text.endswith((".", "?", "!")) or (packet.get("target") or 0) >= 24:
            return
        if text.endswith("?") and "," not in text:
            partial = (packet.get("partial") or "").rstrip(".?! ").split()
            if (not packet.get("complete") or packet.get("quiet", 0) < 10
                    or partial[-1:] != text[:-1].split()[-1:]):
                return
        elif re.match(r"(?i)^(at|in|on|before|after|during|if|when|while)\b", text) and "," not in text:
            return
        # Native Desktop submits the corrected text but confirms the raw
        # decoder result. Require both to match before reusing the draft.
        self.source = text
        if spelling:
            text = spelling.correct(text)
        self.question = api.Question(native=True, provider=settings["provider"], model=settings["model"],
                                     messages=[*settings["messages"][-6:], dict(role="user", content=text)])
        self.attempted = True
        question = self.question

        async def preview_claimed(line):
            # A matching committed request can retire its waiting cue while
            # Heart finishes. An abandoned or still-private draft stays silent.
            if self.question is question:
                self.lead = line
            elif self.claimed is question and self.preview:
                await self.preview(line)

        self.task = asyncio.create_task(phrase_reply(
            question, voice, resolve, on_validated=preview_claimed,
            private=lambda: self.question is question or self.claimed is question))
        self.task.add_done_callback(lambda t: None if t.cancelled() else t.exception())

    def commit(self, text):
        if self.question and text == self.source:
            self.final = text
            return
        self.discard()

    async def answer(self, question, voice, resolve, preview=None):
        if self.final and self.question == question:
            task, validated = self.task, self.lead
            self.claimed, self.preview = self.question, preview
            self.discard()
            try:
                if validated and preview and not task.done():
                    await preview(validated)
                reply = await task
            except Exception:
                pass  # Retry the confirmed request through the normal path.
            else:
                # Only the matching final turn can promote a whole, validated line.
                lead = reply.get("lead")
                if isinstance(voice, HeartVoice) and lead and lead["text"] == reply["text"]:
                    voice.remember(lead["text"], lead["audio"])
                return reply
            finally:
                self.claimed = self.preview = None
        self.discard()
        return await phrase_reply(question, voice, resolve, preview)


async def phrase_reply(question, voice, resolve, preview=None, *, private=None, on_validated=None):
    """Prepare one clause privately while the provider finishes its JSON."""
    loop = asyncio.get_running_loop()
    audio = lead = None
    # Cancelling to_thread cannot stop a provider already streaming on its
    # worker thread. Seal the callback before the voice can be released.
    guard = Lock()
    closed = False

    def prepare(text):
        nonlocal audio, lead
        with guard:
            if closed or (private and not private()):
                return
            lead = text
            audio = asyncio.run_coroutine_threadsafe(voice.render(text), loop)

    try:
        reply = await asyncio.to_thread(api.talk, question, prepare, resolve)
        text = reply.get("text", "")
        if audio and (text == lead or text.startswith(lead + " ")):
            # Only publish after the entire public answer passed validation.
            if private and on_validated:
                await on_validated(lead)
            elif preview and not private:
                await preview(lead)
            wav = await asyncio.wrap_future(audio)
            if not private and isinstance(voice, HeartVoice) and text == lead:
                voice.remember(lead, wav)
            reply["lead"] = {"text": lead, "audio": wav}
        return reply
    finally:
        with guard:
            closed = True
        if audio and not audio.done():
            audio.cancel()


@contextmanager
def speaker_slot():
    """An authenticated call owns playback until its tasks have drained."""
    import fcntl
    import tempfile

    path = Path(tempfile.gettempdir()) / f"hermes-duplex-{os.getuid()}.lock"
    fd = os.open(path, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            yield False
        else:
            yield True
    finally:
        os.close(fd)


async def session(ws, key):
    if ws.request.path not in ("/live", "/freefall", "/freefall/follow", "/freefall/request"):
        return await ws.close(1008)
    try:
        async with asyncio.timeout(5):
            if not await authenticate(ws, key):
                return await ws.close(1008)
    except (ConnectionClosed, ValueError, TypeError, TimeoutError):
        return await ws.close(1008)

    if ws.request.path in ("/freefall", "/freefall/follow", "/freefall/request"):
        if __package__:
            from . import freefall_panel
        else:
            import freefall_panel
        api.require_enabled()
        if ws.request.path == "/freefall/request":
            return await freefall_panel.request(ws)
        if ws.request.path == "/freefall/follow":
            return await freefall_panel.connect(ws, follow=True)
        return await freefall_panel.connect(ws)

    with speaker_slot() as acquired:
        if not acquired:
            return await ws.close(1008, "Another voice session is active")
        await active_session(ws)


async def active_session(ws):
    turn_id = None
    spelling = None
    cloud = remote = None
    early = EarlyReply()
    settings = draft_id = duck_id = None
    pending = set()
    warming = None
    voice = MacVoice() if MAC_LIB.is_dir() else None
    playback = None

    @lru_cache(maxsize=1)
    def resolve(provider, model):
        # Credentials and connections never cross calls. No startup model request.
        from agent.auxiliary_client import resolve_provider_client
        return resolve_provider_client(provider, model)

    async def respond(index, operation):
        try:
            result = {"id": index, "data": await operation}
        except api.HTTPException as exc:
            result = {"id": index, "error": str(exc.detail)}
        except Exception:
            result = {"id": index, "error": "Local voice request failed."}
        try:
            await ws.send(json.dumps(result))
        except ConnectionClosed:
            pass

    async def recognize(packet, pcm, index):
        if packet.id == duck_id and not packet.end:
            engine = api.lookup(packet.id).engine
            if not engine.started:
                async def duck():
                    await ws.send(json.dumps({"id": index, "duck": True}))

                engine.on_duck = duck
        result = await api.feed_packet(packet, pcm)
        text = result.get("text" if packet.end else "partial")
        if spelling and text:
            corrected = spelling.correct(text)
            if corrected != text:
                result["spelling"] = corrected
        if settings and packet.id == draft_id:
            if packet.end:
                early.commit(result.get("text"))
            else:
                engine = api.lookup(packet.id).engine
                early.offer(dict(result, provisional=engine.provisional), settings, voice, resolve, spelling)
        return result

    async def dispatch(action, data, index):
        nonlocal settings, draft_id, duck_id
        nonlocal turn_id, warming, voice, playback, spelling, cloud, remote
        if action == "recognition.check" and data == {"profile": "default"} and playback is None:
            return await titan.check(await asyncio.to_thread(ready))
        if action == "session.open" and data.get("profile") == "default":
            status = await asyncio.to_thread(ready)
            if playback is not None:
                raise ValueError("Session already open")
            playback = data.get("voice", "mac")
            if playback == "heart":
                if not status.get("heart"):
                    raise api.HTTPException(503, "Kokoro Heart is unavailable. Check the local installation.")
                voice = HeartVoice()
            if data.get("asr") in titan.MODELS:
                if not status.get("enrolled"):
                    raise api.HTTPException(409, "Enroll Voice ID before using SCL-Titan.")
                try:
                    remote = titan.configured(data["asr"])
                    remote.share_hints = remote.name != "titan-whisper" and data.get("share_hints") is True
                    await remote.connect()
                except Exception:
                    raise api.HTTPException(503, "SCL-Titan unavailable. Check the tunnel and selected worker.") from None
                status["remote"] = remote.name
            if data.get("asr") == "deepgram":
                key = await asyncio.to_thread(api.live_deepgram_key)
                if not key:
                    raise api.HTTPException(409, "Deepgram key unavailable in Hermes or macOS Keychain.")
                cloud = api.CloudCall(key)
                cloud.scope = data.get("scope")
                cloud.prepare([])
                status["deepgram"] = True
            return status
        if action == "turn.cancel":
            if turn_id and data.get("id") == turn_id:
                await release()
            return {}
        await asyncio.to_thread(api.require_enabled)
        if action == "session.warm":
            result = {} if cloud or remote else await api.warm()
            if warming is None:
                warming = asyncio.create_task(asyncio.to_thread(warm_session, data.get("predictive") is True))
            return result
        if action == "turn.start":
            request = api.Start(**data)
            expected = remote.name if remote else "deepgram" if cloud else "nemotron"
            if request.asr != expected:
                raise api.HTTPException(409, "Reopen Live to change recognizers.")
            if cloud and data.get("scope") != cloud.scope:
                await cloud.close()
                cloud.scope = data.get("scope")
            result = await api.start_turn(request, cloud, remote)
            turn_id = result["id"]
            # Older clients expect exactly one reply per PCM packet.
            duck_id = (turn_id if expected == "nemotron" and request.playback
                       and data.get("early_duck") is True else None)
            early.begin()
            settings = data.get("early") if expected == "nemotron" and playback == "heart" else None
            draft_id = turn_id if settings else None
            if settings:
                api.lookup(turn_id).engine.drafting = True
            spelling = (pronunciation.Spellings(request.terms, english_phones, request.phrases,
                                                  request.corrections if request.asr == "nemotron" else ())
                        if not cloud and request.terms and english_phones else None)
            return result
        if action == "response.create":
            question = api.Question(**data)
            if question.native and not question.allow_delegate:
                if data.get("phrases") is True and voice and not question.brief:
                    try:
                        async def preview(text):
                            await ws.send(json.dumps({"id": index, "preview": text}))

                        if draft_id and data.get("turn") == draft_id:
                            return await early.answer(question, voice, resolve, preview)
                        return await phrase_reply(question, voice, resolve, preview)
                    except Exception:
                        resolve.cache_clear()
                        raise
                return await asyncio.to_thread(api.reply, question)
        if action == "speech.create" and data.get("voice") == (playback or "mac"):
            if playback == "heart":
                return {"audio": await voice.render(api.Message(**data).content)}
            speech = api.Speech(**data)
            if voice:
                return {"audio": await voice.render(speech.content)}
            return await api.speak(speech)
        if action == "context.terms":
            return await asyncio.to_thread(api.chat_terms, api.TermRequest(**data))
        if action == "exchange.save":
            return await asyncio.to_thread(api.save_exchange, api.Exchange(**data))
        raise ValueError("Unsupported Live event")

    async def release():
        nonlocal turn_id
        early.discard()
        turn = api.turns.get(turn_id)
        turn_id = None
        if turn:
            await turn.expire()

    # One in-flight packet. Only the next audio/control operation must
    # wait for it. Replies and synthesis can arrive during a slow decode.
    decoding = None
    try:
        async for frame in ws:
            if isinstance(frame, bytes):
                if decoding:
                    await decoding
                index, sequence, end = HEADER.unpack_from(frame)
                if not turn_id or end > 1:
                    break
                packet = api.Packet(id=turn_id, sequence=sequence, end=bool(end), audio="")
                decoding = asyncio.create_task(
                    respond(index, recognize(packet, frame[HEADER.size:], index))
                )
                if end:
                    turn_id = None
                continue
            event = json.loads(frame)
            index, action, data = event["id"], event["type"], event["data"]
            if not isinstance(index, int) or not isinstance(data, dict):
                break
            # Keep turn operations ordered. A slow model must never block input.
            if action in ("response.create", "speech.create", "context.terms", "exchange.save"):
                if len(pending) >= 8:
                    await ws.send(json.dumps({"id": index, "error": "Live is busy."}))
                    continue
                task = asyncio.create_task(respond(index, dispatch(action, data, index)))
                pending.add(task)
                task.add_done_callback(pending.discard)
            else:
                if decoding:
                    await decoding
                    decoding = None
                await respond(index, dispatch(action, data, index))
    except (ConnectionClosed, KeyError, ValueError, TypeError, struct.error):
        pass
    finally:
        if decoding:
            await asyncio.gather(decoding, return_exceptions=True)
        await release()
        await early.close()
        if remote:
            await remote.close()
        if cloud:
            await cloud.close()
        if warming:
            pending.add(warming)
        try:
            if pending:
                await asyncio.gather(*pending, return_exceptions=True)
        finally:
            if voice:
                await voice.close()


async def listen(key):
    return await serve(lambda ws: session(ws, key), "127.0.0.1", 0,
                       origins=["file://", "null"], compression=None,
                       max_size=65536, max_queue=8, close_timeout=2)


async def main():
    global english_phones
    from dotenv import load_dotenv

    os.umask(0o077)
    os.environ["HERMES_HOME"] = str(HOME)
    load_dotenv(HOME / ".env", override=False)
    DATA.mkdir(mode=0o700, parents=True, exist_ok=True)
    key = secrets.token_hex(32)
    async with await listen(key) as server:
        port = server.sockets[0].getsockname()[1]
        tmp = DATA / ("live-" + secrets.token_hex(8))
        tmp.write_text(json.dumps(dict(port=port, key=key)))
        tmp.replace(DATA / "live.json")
        # listen() is already accepting sockets. Load Python code once outside
        # the first turn, without starting ASR, synthesis or a provider request.
        # A transient config/import error can be retried by session.warm.
        with suppress(Exception):
            await asyncio.to_thread(api.require_enabled)
            english_phones = await asyncio.to_thread(pronunciation.load_english)
            await asyncio.to_thread(warm_imports)
            if api.nemotron_ready():
                await asyncio.to_thread(api.speech_tokenizer)
        await server.serve_forever()


if __name__ == "__main__":
    # Keep the standalone voice worker in its installed runtime during discovery.
    os.environ.setdefault("HERMES_DISABLE_LAZY_INSTALLS", "1")
    asyncio.run(main())
