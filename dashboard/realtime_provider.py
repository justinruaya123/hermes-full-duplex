"""Opt-in, loopback-only Realtime voice provider. No Desktop or device access."""
import asyncio
import base64
import hmac
import io
import json
import os
import re
import secrets
import signal
import wave
from functools import lru_cache

from websockets.asyncio.server import serve
from websockets.exceptions import ConnectionClosed

from . import realtime as live

api = live.api
MODEL = "hermes-duplex"
FORMAT = {"type": "audio/pcm", "rate": 24000}
STOP = re.compile(r"(?:please[, ]+)?stop(?: (?:talking|speaking))?[.!?]*", re.I)
CUE = re.compile(r"(?:mm+|m+h+m+|mm?[- ]hmm?|uh[- ]?huh|hmm+|okay|ok|i see|got it)[.!…]*", re.I)


def uid(prefix):
    return prefix + "_" + secrets.token_hex(10)


class Speech:
    """Shared implementations, fresh recognition state and provider cache per caller."""

    def __init__(self, provider, model, terms=()):
        from agent.auxiliary_client import resolve_provider_client
        self.resolve = lru_cache(maxsize=1)(resolve_provider_client)
        self.provider, self.model = provider, model
        self.terms = list(terms)
        self.voice = live.HeartVoice()
        self.turn = None

    async def feed(self, pcm, end, playback):
        if not self.turn:
            await asyncio.to_thread(api.require_enabled)
            request = api.Start(asr="nemotron", require_voice=True, playback=playback,
                                semantic=True, terms=self.terms)
            self.turn = (await api.start_turn(request))["id"]
            self.seq = 0
        # A new turn may have begun with quiet audio before the reply started.
        turn = api.lookup(self.turn)
        if not turn.engine.started:
            turn.engine.playback = playback
        packet = api.Packet(id=self.turn, sequence=self.seq, audio="", end=end)
        self.seq += 1
        return await api.feed_packet(packet, pcm)

    async def reset(self):
        turn = api.turns.get(self.turn)
        self.turn = None
        if turn:
            await turn.expire()

    async def answer(self, messages, interrupted):
        await asyncio.to_thread(api.require_enabled)
        q = api.Question(native=True, provider=self.provider, model=self.model,
                         messages=messages, interrupted=interrupted)
        return await live.phrase_reply(q, self.voice, self.resolve)

    async def render(self, text):
        return await self.voice.render(text)

    async def close(self):
        await self.reset()
        await self.voice.close()
        self.resolve.cache_clear()


def pcm24(url):
    with wave.open(io.BytesIO(base64.b64decode(url.split(",", 1)[1]))) as f:
        if f.getparams()[:3] != (1, 2, 24000) or not f.getnframes():
            raise ValueError("Expected Heart PCM")
        return f.readframes(f.getnframes())


class Session:
    def __init__(self, ws, engine):
        self.ws, self.engine = ws, engine
        self.id = uid("sess")
        self.auto = True
        self.history = []
        self.interrupted = None
        self.pending = self.task = self.response = self.audio_ids = None
        self.clock = 0
        self.fresh()

    def fresh(self):
        self.buffer = bytearray()
        self.item = None
        self.start = self.clock
        self.resampler = None
        self.preview = ""

    def convert(self, data):
        # One continuous rate converter. Flushing each append loses filter history.
        import av
        if not self.resampler:
            self.resampler = av.AudioResampler(format="s16", layout="mono", rate=16000)
        frame = None
        if data:
            frame = av.AudioFrame(format="s16", layout="mono", samples=len(data) // 2)
            frame.sample_rate = 24000
            frame.planes[0].update(data)
        return b"".join(bytes(f.planes[0])[:2*f.samples] for f in self.resampler.resample(frame))

    async def emit(self, kind, **data):
        await self.ws.send(json.dumps(dict(type=kind, event_id=uid("evt"), **data)))

    async def error(self, code, ref=None):
        await self.emit("error", error=dict(type="invalid_request_error", code=code,
                                           message=code.replace("_", " "), event_id=ref))

    async def describe(self, event):
        vad = {"type": "server_vad", "create_response": True, "interrupt_response": True} if self.auto else None
        await self.emit(event, session=dict(
            id=self.id, type="realtime", model=MODEL, output_modalities=["audio"], tools=[],
            audio={"input": {"format": FORMAT, "turn_detection": vad, "transcription": {"model": "nemotron"}},
                   "output": {"format": FORMAT, "voice": "heart"}}))

    async def update(self, s):
        if self.buffer or self.start != self.clock or self.response or self.pending:
            raise ValueError
        if (s.keys() - {"type", "model", "audio", "output_modalities", "tools", "tool_choice"}
                or s.get("type", "realtime") != "realtime" or s.get("model", MODEL) != MODEL
                or s.get("output_modalities", ["audio"]) != ["audio"]
                or s.get("tools") or s.get("tool_choice", "none") not in ("auto", "none")):
            raise ValueError
        audio = s.get("audio", {})
        inp, out = audio.get("input", {}), audio.get("output", {})
        if (audio.keys() - {"input", "output"} or inp.keys() - {"format", "turn_detection", "transcription"}
                or out.keys() - {"format", "voice"} or out.get("voice", "heart") != "heart"
                or inp.get("transcription", {"model": "nemotron"}) != {"model": "nemotron"}
                or any(x.get("format", FORMAT) != FORMAT for x in (inp, out))):
            raise ValueError
        if "turn_detection" in inp:
            vad = inp["turn_detection"]
            if vad is not None and (vad.get("type") != "server_vad" or
                    vad.keys() - {"type", "create_response", "interrupt_response"} or
                    any(vad.get(k, True) is not True for k in ("create_response", "interrupt_response"))):
                raise ValueError
            self.auto = vad is not None
        await self.describe("session.updated")

    async def started(self):
        if not self.item:
            self.item = uid("item")
            if self.auto:
                await self.emit("input_audio_buffer.speech_started", item_id=self.item,
                                audio_start_ms=self.start // 24)

    async def append(self, raw):
        if not raw or len(raw) % 2 or self.pending:
            raise ValueError
        self.buffer.extend(raw)
        # One 160 ms decoder feed. Clients can send much smaller audio frames.
        while len(self.buffer) >= 7680:
            data = bytes(self.buffer[:7680])
            del self.buffer[:7680]
            self.clock += 3840
            result = await self.engine.feed(self.convert(data), False, bool(self.response))
            words = result.get("partial", "").strip()
            if result.get("verified"):
                await self.started()
                if self.auto and words and not CUE.fullmatch(words):
                    await self.cancel()
                # Emit only extensions. The final transcript replaces the hypothesis.
                if words.startswith(self.preview) and words != self.preview:
                    await self.emit("conversation.item.input_audio_transcription.delta",
                                    item_id=self.item, content_index=0, delta=words[len(self.preview):])
                    self.preview = words
            limit = self.clock - self.start >= 31 * 24000
            if limit and not self.auto:
                await self.clear()
                raise ValueError
            if self.auto and (limit or result.get("duck") or
                    (self.item and result.get("quiet", 0) >= (14 if result.get("complete") else 40))):
                tail = self.buffer
                self.buffer = bytearray()
                await self.commit()
                self.buffer = tail

    async def clear(self):
        await self.engine.reset()
        self.fresh()

    async def commit(self):
        if self.clock - self.start + len(self.buffer)//2 < 2400:
            raise ValueError
        self.clock += len(self.buffer)//2
        data = self.convert(bytes(self.buffer)) if self.buffer else b""
        result = await self.engine.feed(data + self.convert(None), True, bool(self.response))
        text = "" if result.get("rejected") else result.get("text", "").strip()
        if text:
            await self.started()
        item = self.item
        await self.clear()
        if not item:
            if not self.auto:
                raise ValueError
            return
        if self.auto:
            await self.emit("input_audio_buffer.speech_stopped", item_id=item, audio_end_ms=self.clock//24)
        if not text:
            await self.emit("conversation.item.input_audio_transcription.failed", item_id=item, content_index=0,
                            error={"type": "transcription_error", "message": "No verified speech"})
            return
        await self.emit("input_audio_buffer.committed", item_id=item, previous_item_id=None)
        await self.emit("conversation.item.input_audio_transcription.completed",
                        item_id=item, content_index=0, transcript=text)
        if STOP.fullmatch(text):
            await self.cancel()
        elif not CUE.fullmatch(text):
            self.pending = text
            if self.auto:
                await self.cancel()
                await self.create()

    async def create(self):
        if not self.pending or self.response:
            raise ValueError
        text, self.pending = self.pending, None
        rid = uid("resp")
        await self.emit("response.created", response=dict(id=rid, object="realtime.response",
                                                         status="in_progress", output=[]))
        self.response = rid
        self.task = asyncio.create_task(self.reply(rid, text))

    async def finish(self, status, output, code=None):
        response = dict(id=self.response, object="realtime.response", status=status, output=output)
        if code:
            # Freefall surfaces error events, but ignores failed captions.
            error = dict(type="server_error", code=code, message=code.replace("_", " "))
            response["status_details"] = {"type": "failed", "error": error}
            await self.emit("error", error=error)
        self.response = self.audio_ids = None
        await self.emit("response.done", response=response)

    async def cancel(self):
        rid = self.response
        if rid:
            self.task.cancel()
            await asyncio.gather(self.task, return_exceptions=True)
            if self.response == rid:
                if self.audio_ids:
                    await self.emit("response.output_audio.done", **self.audio_ids)
                await self.finish("cancelled", [])

    async def reply(self, rid, text):
        item = dict(id=uid("item"), type="message", role="assistant", content=[], status="in_progress")
        ids = dict(response_id=rid, item_id=item["id"], output_index=0, content_index=0)
        user = dict(role="user", content=text)
        ahead = answer = None
        try:
            reply = await self.engine.answer([*self.history, user], self.interrupted)
            if reply.get("route"):
                return await self.finish("failed", [], "agent_delegation_required")
            answer = reply["text"]
            lead = reply.get("lead")
            rest = answer[len(lead["text"]):] if lead else answer
            parts = ([lead["text"]] if lead else []) + re.split(r"(?<=[.!?])(?=\s+)", rest)
            await self.emit("response.output_item.added", response_id=rid, output_index=0, item=item)
            await self.emit("response.content_part.added", **ids, part=dict(type="output_audio", transcript=""))
            self.audio_ids = ids
            for i, part in enumerate(parts):
                if not i:
                    wav = lead["audio"] if lead else await self.engine.render(part)
                else:
                    wav = await ahead
                if i+1 < len(parts):
                    ahead = asyncio.create_task(self.engine.render(parts[i+1].strip()))
                pcm = pcm24(wav)
                await self.emit("response.output_audio_transcript.delta", **ids, delta=part)
                for offset in range(0, len(pcm), 1920):
                    chunk = pcm[offset:offset+1920]
                    await self.emit("response.output_audio.delta", **ids, delta=base64.b64encode(chunk).decode())
                    await asyncio.sleep(len(chunk)/48000)
            content = dict(type="output_audio", transcript=answer)
            item.update(status="completed", content=[content])
            self.audio_ids = None
            await self.emit("response.output_audio.done", **ids)
            await self.emit("response.output_audio_transcript.done", **ids, transcript=answer)
            await self.emit("response.content_part.done", **ids, part=content)
            await self.emit("response.output_item.done", response_id=rid, output_index=0, item=item)
            self.history = [*self.history, user, dict(role="assistant", content=answer)][-6:]
            self.interrupted = None
            await self.finish("completed", [item])
        except asyncio.CancelledError:
            self.history = [*self.history, user][-6:]
            self.interrupted = answer
            raise
        except ConnectionClosed:
            return
        except Exception:
            if self.response == rid:
                await self.finish("failed", [], "voice_provider_failed")
        finally:
            if ahead:
                ahead.cancel()
                await asyncio.gather(ahead, return_exceptions=True)

    async def handle(self, event):
        kind = event["type"]
        if kind == "session.update":
            await self.update(event["session"])
        elif kind == "input_audio_buffer.append":
            await self.append(base64.b64decode(event["audio"], validate=True))
        elif kind == "input_audio_buffer.clear":
            await self.clear()
            await self.emit("input_audio_buffer.cleared")
        elif kind == "input_audio_buffer.commit" and not self.auto:
            await self.commit()
        elif kind == "response.create" and not event.get("response"):
            await self.create()
        elif kind == "response.cancel" and self.response and event.get("response_id", self.response) == self.response:
            await self.cancel()
        else:
            raise ValueError

    async def dispatch(self, event):
        try:
            await self.handle(event)
        except (KeyError, TypeError, ValueError, AttributeError):
            await self.error("invalid_or_unsupported_event")
        except api.HTTPException:
            await self.clear()
            await self.error("voice_provider_unavailable")

    async def run(self):
        # Keep PCM ordered but let an explicit cancel reach the active player
        # even during a slow recognition packet. Never replay queued audio.
        queue = asyncio.Queue(maxsize=32)

        async def consume():
            while True:
                await self.dispatch(await queue.get())

        async def receive():
            async for raw in self.ws:
                try:
                    event = json.loads(raw)
                    if not isinstance(event, dict):
                        raise ValueError
                except (ValueError, RecursionError):
                    await self.error("invalid_json")
                    continue
                if event.get("type") == "response.cancel" and self.response and self.task:
                    await self.dispatch(event)
                elif queue.full():
                    await self.ws.close(1013, "Audio backlog")
                    return
                else:
                    queue.put_nowait(event)

        workers = []
        try:
            await self.describe("session.created")
            workers = [asyncio.create_task(receive()), asyncio.create_task(consume())]
            done, _ = await asyncio.wait(workers, return_when=asyncio.FIRST_COMPLETED)
            for task in done:
                task.result()
        finally:
            for task in workers:
                task.cancel()
            await asyncio.gather(*workers, return_exceptions=True)
            if self.task:
                self.task.cancel()
                await asyncio.gather(self.task, return_exceptions=True)
            await self.engine.close()


async def listen(key, factory, port=8765):
    if not key.isascii() or len(key) < 32:
        raise ValueError("Use a dedicated random local bearer token")
    owner = None

    def check(ws, request):
        nonlocal owner
        if request.path != f"/v1/realtime?model={MODEL}":
            return ws.respond(404, "Unknown voice model")
        auth = request.headers.get_all("Authorization")
        if ("Origin" in request.headers or len(auth) != 1 or not auth[0].isascii()
                or not hmac.compare_digest(auth[0], "Bearer " + key)):
            return ws.respond(403, "Local authorization required")
        if owner and owner.close_code is None:
            return ws.respond(409, "Voice session already active")
        owner = ws

    async def run(ws):
        try:
            await Session(ws, factory()).run()
        except ConnectionClosed:
            pass

    return await serve(run, "127.0.0.1", port, process_request=check, compression=None,
                       max_size=65536, max_queue=8, close_timeout=1)


async def main():
    from dotenv import load_dotenv
    os.environ["HERMES_HOME"] = str(live.HOME)
    load_dotenv(live.HOME / ".env", override=False)
    status = live.ready()
    if not all(status[k] for k in ("speaker", "enrolled", "semantic", "nemotron", "heart")):
        raise RuntimeError("Set up Nemotron, Smart Turn, Heart and Voice ID in Hermes first")
    provider, model = os.environ["DUPLEX_PROVIDER"], os.environ["DUPLEX_TALKER"]
    server = await listen(os.environ["DUPLEX_TOKEN"], lambda: Speech(provider, model))
    done = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(sig, done.set)
    try:
        async with server:
            await api.warm()
            await done.wait()
    finally:
        worker, api.Nemotron.idle = api.Nemotron.idle, None
        if worker and worker.returncode is None:
            worker.terminate()
            await worker.wait()


if __name__ == "__main__":
    asyncio.run(main())
