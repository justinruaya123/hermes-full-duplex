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
HANDOFF = {
    "type": "function", "name": "delegate_to_agent",
    "parameters": {"type": "object", "properties": {"text": {"type": "string"}},
                   "required": ["text"], "additionalProperties": False},
}
SCROLL = re.compile(r"(?:please )?(scroll (?:up|down))[.!]?", re.I)
TASK_CHANGE = re.compile(r"(?:please )?update (?:the )?task[,:. -]+\S", re.I)
FORMAT = {"type": "audio/pcm", "rate": 24000}
STOP = re.compile(r"(?:please[, ]+)?stop(?: (?:talking|speaking))?[.!?]*", re.I)
CUE = re.compile(r"(?:mm+|m+h+m+|mm?[- ]hmm?|uh[- ]?huh|hmm+|okay|ok|i see|got it)[.!…]*", re.I)


def uid(prefix):
    return prefix + "_" + secrets.token_hex(10)


def project_terms(prompt):
    """Only a small comma-separated vocabulary is accepted as an ASR prompt."""
    if not isinstance(prompt, str) or len(prompt) > 312:
        raise ValueError
    entries = [word.strip() for word in prompt.split(",")] if prompt else []
    phrases = [entry for entry in entries if " " in entry]
    terms = [word for entry in entries for word in entry.split(" ")]
    if phrases != api.acoustic_phrases(terms, phrases):
        raise ValueError
    if len(terms) > 12 or any(
        not re.fullmatch(r"[A-Za-z][A-Za-z0-9]{2,23}|[A-Z]{2}", word)
        or re.search(r"token|secret|password|apikey|\d{5}", word, re.I) for word in terms
    ):
        raise ValueError
    return list(dict.fromkeys(terms)), phrases


class Speech:
    """Shared implementations, fresh recognition state and provider cache per caller."""

    def __init__(self, provider, model, terms=(), *, predictive=False, asr="nemotron"):
        from agent.auxiliary_client import resolve_provider_client
        self.resolve = lru_cache(maxsize=1)(resolve_provider_client)
        self.provider, self.model = provider, model
        self.set_project(*project_terms(",".join(terms)))
        self.asr = asr
        self.remote = live.titan.configured(asr) if asr != "nemotron" else None
        if self.remote:
            self.remote.share_hints = asr != "titan-whisper" and os.getenv("DUPLEX_TITAN_HINTS") == "1"
        self.predictive = predictive
        self.spelling = self.cue_pcm = None
        self.voice = live.HeartVoice()
        self.early = live.EarlyReply() if not self.remote and os.getenv("DUPLEX_EARLY_REPLY") == "1" else None
        self.turn = None

    def set_project(self, terms, phrases):
        self.terms = self.pinned = terms
        self.phrases = self.pinned_pairs = phrases
        self.evidence = []
        self.corrections = []
        self.spelled = []

    def learn(self, text, answer):
        # Only completed public exchanges reach this method. No raw history is retained here.
        self.evidence = [*self.evidence[-22:], api.term_evidence("user", text),
                         api.term_evidence("assistant", answer)]
        selected = api.project_vocabulary(self.evidence, self.pinned, self.pinned_pairs)
        self.terms = selected["confirmed"]
        self.phrases = selected["phrases"]
        self.corrections = selected["corrections"]
        self.spelled = selected["spelled"]

    async def feed(self, pcm, end, playback):
        if not self.turn:
            await asyncio.to_thread(api.require_enabled)
            request = api.Start(asr=self.asr, require_voice=True, playback=playback,
                                taglish=not self.remote and os.getenv("DUPLEX_TAGLISH") == "1",
                                taglish_check=not self.remote and os.getenv("DUPLEX_TAGLISH_CHECK") == "1",
                                semantic=True, terms=self.terms, phrases=self.phrases,
                                spelled=self.spelled if not self.remote else [], predictive=self.predictive)
            phones = live.pronunciation.load_english() if self.terms else None
            self.spelling = (live.pronunciation.Spellings(self.terms, phones, self.phrases,
                                                          self.corrections if not self.remote else ())
                             if phones else None)
            self.turn = (await api.start_turn(request, remote=self.remote))["id"]
            self.seq = 0
        # A new turn may have begun with quiet audio before the reply started.
        turn = api.lookup(self.turn)
        if self.early:
            turn.engine.drafting = True
        listening = not turn.engine.started
        if listening:
            turn.engine.playback = playback
        packet = api.Packet(id=self.turn, sequence=self.seq, audio="", end=end)
        self.seq += 1
        result = await api.feed_packet(packet, pcm)
        if not end and getattr(turn.engine, "isolator", None) is not None:
            result["_isolating"] = True
        # Auto-commit can leave queued silence ahead of the answer task.
        # Transfer the draft budget only after the next speaker check.
        if self.early and listening and turn.engine.started:
            self.early.begin()
        if self.early and not end:
            result["provisional"] = turn.engine.provisional
        predictor = getattr(turn.engine, "predictor", None)
        if (not end and predictor and predictor.worker and result.get("verified")
                and result.get("quiet") == 0 and result.get("complete") is None
                and not result.get("listener")):
            result["_listener"] = predictor
        field = "text" if end else "partial"
        if (self.spelling and result.get(field) and not result.get("rejected")
                and (end or result.get("verified"))):
            result[field] = self.spelling.correct(result[field], canonical=True)
            if result.get("provisional"):
                result["provisional"] = self.spelling.correct(result["provisional"], canonical=True)
        return result

    async def reset(self):
        turn = api.turns.get(self.turn)
        self.turn = None
        if turn:
            await turn.expire()

    async def answer(self, messages, interrupted):
        await asyncio.to_thread(api.require_enabled)
        q = api.Question(native=True, provider=self.provider, model=self.model,
                         messages=messages, interrupted=interrupted)
        if self.early:
            return await self.early.answer(q, self.voice, self.resolve)
        return await live.phrase_reply(q, self.voice, self.resolve)

    async def update(self, state, text):
        await asyncio.to_thread(api.require_enabled)
        # Match the native plainSpeech fast path for public, finished answers.
        if state == "completed" and len(text) <= 100 and not re.search(
                r"[<>{}\[\]#*_`$\\^=|\n]|\b(?:ERROR|WARN|Exception|Traceback|[Ss]ubagent|[Dd]elegate)\b", text):
            return {"text": api.validate_spoken(text, "")}
        q = api.Question(native=True, provider=self.provider, model=self.model,
                         brief="reply" if state == "completed" else "failed",
                         messages=[dict(role="user", content=f"{state}: {text}")])
        return await live.phrase_reply(q, self.voice, self.resolve)

    async def render(self, text):
        return await self.voice.render(text)

    async def close(self):
        await self.reset()
        if self.remote:
            await self.remote.close()
        if self.early:
            await self.early.close()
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
        self.asr = getattr(engine, "asr", "nemotron")
        self.id = uid("sess")
        self.auto = True
        self.cue = False
        self.next_cue = 0
        self.last_cue = None
        self.history = []
        self.interrupted = None
        self.pending = self.task = self.response = self.audio_ids = None
        self.tools = []
        self.call = self.report = None
        self.update_requested = False
        self.playable = asyncio.Event()
        self.playable.set()
        self.events = asyncio.Queue(maxsize=32)
        self.clock = 0
        self.fresh()

    def fresh(self):
        self.buffer = bytearray()
        self.item = None
        self.start = self.clock
        self.resampler = None
        self.preview = ""
        self.caption_feeds = ()
        self.caption_offset = 0
        self.pause_bytes = 0
        self.cued = False
        self.listener_error = False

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
            id=self.id, type="realtime", model=MODEL, output_modalities=["audio"], tools=self.tools,
            audio={"input": {"format": FORMAT, "turn_detection": vad, "transcription": {"model": self.asr}},
                   "output": {"format": FORMAT, "voice": "heart"}}))

    async def update(self, s):
        if self.buffer or self.start != self.clock or self.response or self.pending or self.call:
            raise ValueError
        if (s.keys() - {"type", "model", "audio", "output_modalities", "tools", "tool_choice"}
                or s.get("type", "realtime") != "realtime" or s.get("model", MODEL) != MODEL
                or s.get("output_modalities", ["audio"]) != ["audio"]
                or s.get("tools", []) not in ([], [HANDOFF])
                or s.get("tool_choice", "auto") not in ("auto", "none")):
            raise ValueError
        audio = s.get("audio", {})
        inp, out = audio.get("input", {}), audio.get("output", {})
        transcription = inp.get("transcription", {"model": self.asr})
        terms = project_terms(transcription["prompt"]) if "prompt" in transcription else None
        if (audio.keys() - {"input", "output"} or inp.keys() - {"format", "turn_detection", "transcription"}
                or out.keys() - {"format", "voice"} or out.get("voice", "heart") != "heart"
                or transcription.keys() - {"model", "prompt"} or transcription.get("model") != self.asr
                or any(x.get("format", FORMAT) != FORMAT for x in (inp, out))):
            raise ValueError
        if "turn_detection" in inp:
            vad = inp["turn_detection"]
            if vad is not None and (vad.get("type") != "server_vad" or
                    vad.keys() - {"type", "create_response", "interrupt_response"} or
                    any(vad.get(k, True) is not True for k in ("create_response", "interrupt_response"))):
                raise ValueError
            self.auto = vad is not None
        if terms is not None:
            self.engine.set_project(*terms)
        self.tools = [] if s.get("tool_choice") == "none" else s.get("tools", self.tools)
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
        # Rejoin the 160 ms clock after the first caption or a backlog.
        # Do not wait for the next frame when a complete packet is available.
        while self.buffer:
            split = self.caption_feeds and self.events.empty() and len(self.buffer) < 7680
            size = self.caption_feeds[0] if split else 7680 - self.caption_offset
            if self.pause_bytes and len(self.buffer) < 7680:
                size = self.pause_bytes
            if len(self.buffer) < size:
                break
            self.pause_bytes = 0
            data = bytes(self.buffer[:size])
            del self.buffer[:size]
            self.clock += size // 2
            if split:
                self.caption_feeds = self.caption_feeds[1:]
                self.caption_offset = (self.caption_offset + size) % 7680
            else:
                # Skip this pair only. A slow verifier often queues the first
                # packet but the next two still have time for an early caption.
                if self.caption_offset or len(self.caption_feeds) <= 2:
                    self.caption_feeds = ()
                else:
                    self.caption_feeds = self.caption_feeds[:1] + self.caption_feeds[3:]
                self.caption_offset = 0
            if self.response and not self.cue:
                self.cued = True  # Never backchannel over a barge-in.
            result = await self.engine.feed(self.convert(data), False, bool(self.response and not self.cue))
            if self.auto and getattr(self.engine, "early", None) and not self.response and not self.interrupted:
                self.engine.early.offer(result, dict(provider=self.engine.provider, model=self.engine.model,
                                                     messages=self.history), self.engine.voice, self.engine.resolve)
            if self.cue and (result.get("quiet") or not result.get("verified")):
                await self.cancel()
            words = result.get("partial", "").strip()
            if (not self.item and self.auto and self.asr == "nemotron" and not self.response
                    and result.get("verified") and result.get("quiet") == 0 and not words):
                # Shift the first five probes forward one wire frame with
                # isolation. Same 480 ms and six calls at most on either path.
                self.caption_feeds = ((1920, 3840, 3840, 3840, 3840, 5760)
                                      if result.get("_isolating") else (3840,) * 6)
            if words or result.get("quiet") or not result.get("verified"):
                self.caption_feeds = ()
            if result.get("verified"):
                await self.started()
                if self.auto and not self.cue and words and not CUE.fullmatch(words):
                    await self.cancel()
                # Emit only extensions. The final transcript replaces the hypothesis.
                if words.startswith(self.preview) and words != self.preview:
                    await self.emit("conversation.item.input_audio_transcription.delta",
                                    item_id=self.item, content_index=0, delta=words[len(self.preview):])
                    self.preview = words
                await self.handle_listener(result)
            # For 1–3 remaining 32 ms Silero frames, the next whole 40 ms
            # boundary is 40, 80 or 120 ms away. Always recheck for new speech.
            target = result.get("target") or (14 if result.get("complete") else 40)
            remaining = target - result.get("quiet", 0)
            if (self.auto and self.asr == "nemotron" and self.item and not self.response
                    and result.get("verified") and result.get("complete") is not None
                    and 0 < remaining <= 3):
                self.caption_feeds = ()
                self.caption_offset = 0
                self.pause_bytes = remaining * 1920
            limit = self.clock - self.start >= 31 * 24000
            if limit and not self.auto:
                await self.clear()
                raise ValueError
            if self.auto and (limit or result.get("duck") or result.get("rejected") or
                    (self.item and remaining <= 0)):
                tail = self.buffer
                self.buffer = bytearray()
                # Short speaker match: hold queued packets while checking "Stop".
                # An empty verdict releases this same response without a restart.
                if result.get("duck"):
                    self.playable.clear()
                try:
                    await self.commit()
                finally:
                    self.playable.set()
                self.buffer = tail

    async def handle_listener(self, result):
        if result.get("listener_unavailable"):
            if not self.listener_error:
                self.listener_error = True
                await self.error("listener_unavailable")
        elif result.get("listener"):
            await self.backchannel(result)
        elif predictor := result.get("_listener"):
            self.watch_prediction(predictor)

    def watch_prediction(self, predictor):
        # A fast decoder can return before the listener. Wake the serialized
        # consumer immediately, only if the same audio window is still current.
        item, clock = self.item, self.clock

        def ready(future):
            if (not future.cancelled() and predictor.worker is future and
                    self.events.empty() and self.item == item and self.clock == clock):
                self.events.put_nowait((item, clock, predictor))

        predictor.worker.add_done_callback(ready)

    async def backchannel(self, result):
        # Out-of-band, cached audio only. Never invoke the talker or queue TTS.
        now = asyncio.get_running_loop().time()
        pcm = getattr(self.engine, "cue_pcm", None)
        if (not pcm or not getattr(self.engine, "predictive", False) or not self.auto
                or self.response or self.cued or self.report or self.call or self.pending
                or result.get("quiet") != 0 or result.get("complete") is not None
                or now < self.next_cue or len(self.buffer) >= 7680):
            return
        self.cued = True
        self.next_cue = now + 15
        alternate = getattr(self.engine, "alt_cue_pcm", None)
        use_alt = self.last_cue == "Hmm." and alternate
        self.last_cue = "Mm-hmm." if use_alt else "Hmm."
        await self.begin(self.last_cue, None, alternate if use_alt else pcm)

    async def clear(self):
        if self.cue:
            await self.cancel()
        await self.engine.reset()
        self.fresh()

    async def commit(self):
        if self.cue:
            await self.cancel()
        if self.clock - self.start + len(self.buffer)//2 < 2400:
            raise ValueError
        self.clock += len(self.buffer)//2
        data = self.convert(bytes(self.buffer)) if self.buffer else b""
        result = await self.engine.feed(data + self.convert(None), True, bool(self.response))
        text = "" if result.get("rejected") else result.get("text", "").strip()
        if self.auto and getattr(self.engine, "early", None):
            self.engine.early.commit(text)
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
            return await self.deliver()
        await self.emit("input_audio_buffer.committed", item_id=item, previous_item_id=None)
        await self.emit("conversation.item.input_audio_transcription.completed",
                        item_id=item, content_index=0, transcript=text)
        if STOP.fullmatch(text):
            await self.cancel()
            # Explicit stop closes the unanswered request. A spoken revision
            # still needs the draft when the user asks to change it.
            if self.history and self.history[-1]["role"] == "user":
                self.history.pop()
            self.interrupted = None
        elif not CUE.fullmatch(text):
            self.pending = text
            if self.auto:
                await self.cancel()
                await self.create()
        else:
            await self.deliver()

    async def delegate(self, rid, text):
        if not self.tools or self.call:
            code = "handoff_busy" if self.call else "agent_delegation_required"
            return await self.finish("failed", [], code)
        item = dict(id=uid("item"), type="function_call", call_id=uid("call"),
                    name=HANDOFF["name"], status="in_progress", arguments="")
        ids = dict(response_id=rid, output_index=0)
        await self.emit("response.output_item.added", **ids, item=item)
        item.update(arguments=json.dumps({"text": text}), status="completed")
        await self.emit("response.function_call_arguments.done", **ids, item_id=item["id"],
                        name=item["name"], arguments=item["arguments"], call_id=item["call_id"])
        # Only the completed output is a request. The caller owns the job.
        self.call = item["call_id"]
        await self.emit("response.output_item.done", **ids, item=item)
        await self.finish("completed", [item])

    async def receive_result(self, item):
        if (not self.call or self.report or item.get("call_id") != self.call
                or item.get("type") != "function_call_output"
                or item.keys() - {"type", "call_id", "output"}):
            raise ValueError
        report = json.loads(item["output"])
        state, text = report["state"], report["text"]
        if (set(report) != {"state", "text"} or not isinstance(text, str) or len(text) > 1500
                or state not in ("completed", "failed", "approval_required", "cancelled")
                or (state != "cancelled" and not text.strip())):
            raise ValueError
        if state == "cancelled":
            self.call = None
        else:
            self.report = (state, text)
        await self.emit("conversation.item.done", item=dict(item, id=uid("item"), status="completed"))

    async def deliver(self):
        if self.update_requested and not (self.item or self.response or self.pending):
            await self.create()

    async def create(self):
        if self.response or not (self.pending or self.report) or self.item:
            raise ValueError
        text, self.pending = self.pending, None
        report = None
        if not text:
            report, self.report, self.call = self.report, None, None
            self.update_requested = False
        await self.begin(text, report)

    def response_data(self, rid, status, output):
        data = dict(id=rid, object="realtime.response", status=status, output=output)
        if self.cue:
            data.update(conversation_id=None, metadata={"kind": "backchannel"})
        return data

    async def begin(self, text, report, cue_pcm=None):
        rid = uid("resp")
        self.cue = bool(cue_pcm)
        await self.emit("response.created", response=self.response_data(rid, "in_progress", []))
        self.response = rid
        self.task = asyncio.create_task(self.reply(rid, text, report, cue_pcm))

    async def finish(self, status, output, code=None):
        response = self.response_data(self.response, status, output)
        if code:
            # Freefall surfaces error events, but ignores failed captions.
            error = dict(type="server_error", code=code, message=code.replace("_", " "))
            response["status_details"] = {"type": "failed", "error": error}
            await self.emit("error", error=error)
        self.response = self.audio_ids = None
        self.cue = False
        await self.emit("response.done", response=response)
        if status != "cancelled":
            await self.deliver()

    async def cancel(self):
        rid = self.response
        if rid:
            self.task.cancel()
            await asyncio.gather(self.task, return_exceptions=True)
            if self.response == rid:
                if self.audio_ids:
                    await self.emit("response.output_audio.done", **self.audio_ids)
                await self.finish("cancelled", [])

    async def reply(self, rid, text, report, cue_pcm):
        item = dict(id=uid("item"), type="message", role="assistant", content=[], status="in_progress")
        ids = dict(response_id=rid, item_id=item["id"], output_index=0, content_index=0)
        user = dict(role="user", content=text)
        ahead = answer = None
        failure = "spoken_update_failed" if report else "talker_failed"
        try:
            if cue_pcm:
                reply = {"text": text}
            elif report:
                reply = await self.engine.update(*report)
            elif self.tools and (TASK_CHANGE.match(text) or SCROLL.fullmatch(text)):
                return await self.delegate(rid, text)
            else:
                reply = await self.engine.answer([*self.history, user], self.interrupted)
            if reply.get("route"):
                return await self.delegate(rid, text)
            answer = reply["text"]
            failure = "speech_synthesis_failed"
            lead = reply.get("lead")
            rest = answer[len(lead["text"]):] if lead else answer
            parts = [lead["text"]] if lead else []
            if rest:
                parts.extend(re.split(r"(?<=[.!?])(?=\s+)", rest))
            await self.emit("response.output_item.added", response_id=rid, output_index=0, item=item)
            await self.emit("response.content_part.added", **ids, part=dict(type="output_audio", transcript=""))
            self.audio_ids = ids
            for i, part in enumerate(parts):
                if cue_pcm:
                    pcm = cue_pcm
                elif not i:
                    wav = lead["audio"] if lead else await self.engine.render(part)
                else:
                    wav = await ahead
                if i+1 < len(parts):
                    ahead = asyncio.create_task(self.engine.render(parts[i+1].strip()))
                if not cue_pcm:
                    pcm = pcm24(wav)
                await self.emit("response.output_audio_transcript.delta", **ids, delta=part)
                for offset in range(0, len(pcm), 1920):
                    await self.playable.wait()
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
            if not report and not cue_pcm:
                self.history = [*self.history, user, dict(role="assistant", content=answer)][-6:]
                if hasattr(self.engine, "learn"):
                    self.engine.learn(text, answer)
            if not cue_pcm:
                self.interrupted = None
            await self.finish("completed", [item])
        except asyncio.CancelledError:
            if not report and not cue_pcm:
                self.history = [*self.history, user][-6:]
                self.interrupted = answer
            raise
        except ConnectionClosed:
            return
        except Exception:
            if self.response == rid:
                await self.finish("failed", [], failure)
        finally:
            if ahead:
                ahead.cancel()
                await asyncio.gather(ahead, return_exceptions=True)

    async def handle(self, event):
        kind = event["type"]
        if kind == "session.update":
            await self.update(event["session"])
        elif kind == "conversation.item.create":
            await self.receive_result(event["item"])
        elif kind == "input_audio_buffer.append":
            await self.append(base64.b64decode(event["audio"], validate=True))
        elif kind == "input_audio_buffer.clear":
            await self.clear()
            await self.emit("input_audio_buffer.cleared")
            await self.deliver()
        elif kind == "input_audio_buffer.commit" and not self.auto:
            await self.commit()
        elif kind == "response.create" and not event.get("response"):
            if self.report and self.auto:
                if self.update_requested:
                    raise ValueError
                self.update_requested = True
                await self.deliver()
            else:
                await self.create()
        elif kind == "response.cancel" and self.response and event.get("response_id", self.response) == self.response:
            await self.cancel()
        else:
            raise ValueError

    async def dispatch(self, event):
        try:
            await self.handle(event)
        except (KeyError, TypeError, ValueError, AttributeError, RecursionError):
            await self.error("invalid_or_unsupported_event")
        except api.HTTPException:
            await self.clear()
            await self.error("voice_provider_unavailable")

    async def run(self):
        # Keep PCM ordered but let an explicit cancel reach the active player
        # even during a slow recognition packet. Never replay queued audio.
        queue = self.events

        async def consume():
            while True:
                event = await queue.get()
                if isinstance(event, dict):
                    await self.dispatch(event)
                    continue
                item, clock, predictor = event
                if self.item == item and self.clock == clock:
                    pause = {"quiet": 0}
                    predictor.read(pause)
                    await self.handle_listener(pause)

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
                elif not queue.full():
                    queue.put_nowait(event)
                else:
                    # Let the bounded websocket reader apply TCP backpressure
                    # during a decoder stall. No frame loss or commit reordering.
                    # The decoder owns the inference deadline. A second,
                    # shorter timeout here used to kill recoverable sessions.
                    await queue.put(event)

        async def cache_cue():
            try:
                self.engine.cue_pcm = pcm24(await self.engine.render("Hmm."))
            except Exception:
                await self.error("backchannel_audio_unavailable")
                return
            try:
                self.engine.alt_cue_pcm = pcm24(await self.engine.render("Mm-hmm."))
            except Exception:
                pass  # A single cached cue is sufficient.

        workers = []
        warm = []
        try:
            await self.describe("session.created")
            if isinstance(self.engine, Speech):
                warm.append(asyncio.create_task(asyncio.to_thread(live.warm_session)))
            if getattr(self.engine, "predictive", False):
                warm.append(asyncio.create_task(cache_cue()))
            workers = [asyncio.create_task(receive()), asyncio.create_task(consume()),
                       asyncio.create_task(self.ws.wait_closed())]
            done, _ = await asyncio.wait(workers, return_when=asyncio.FIRST_COMPLETED)
            for task in done:
                task.result()
        finally:
            self.item = None
            workers.extend(warm)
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
            with live.speaker_slot() as acquired:
                if not acquired:
                    return await ws.close(1008, "Another voice session is active")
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
    asr = os.environ.get("DUPLEX_ASR", "nemotron")
    if asr != "nemotron":
        if asr not in live.titan.MODELS:
            raise ValueError("Unknown streaming ASR")
        probe = live.titan.configured(asr)
        await probe.connect()
        await probe.close()
    if not all(status[k] for k in ("speaker", "enrolled", "semantic", "heart")) or (
            asr == "nemotron" and not status["nemotron"]):
        raise RuntimeError("Set up Nemotron, Smart Turn, Heart and Voice ID in Hermes first")
    provider, model = os.environ["DUPLEX_PROVIDER"], os.environ["DUPLEX_TALKER"]
    predictive = os.environ.get("DUPLEX_PREDICTIVE") == "1"
    if predictive and not status["predictive"]:
        raise RuntimeError("Install Streaming Turn before enabling predictive listening")
    server = await listen(os.environ["DUPLEX_TOKEN"],
                          lambda: Speech(provider, model, predictive=predictive, asr=asr))
    done = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(sig, done.set)
    try:
        async with server:
            if asr == "nemotron":
                await api.warm()
            await done.wait()
    finally:
        worker, api.Nemotron.idle = api.Nemotron.idle, None
        if worker and worker.returncode is None:
            worker.terminate()
            await worker.wait()


if __name__ == "__main__":
    # Keep the standalone voice worker in its installed runtime during discovery.
    os.environ.setdefault("HERMES_DISABLE_LAZY_INSTALLS", "1")
    asyncio.run(main())
