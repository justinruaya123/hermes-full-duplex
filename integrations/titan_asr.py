"""One private ME3 v1 inference worker per GPU checkpoint. No audio logging."""
import argparse
import asyncio
import hmac
import json
from pathlib import Path
import re
from types import SimpleNamespace

MODELS = {
    "unified": "nvidia/parakeet-unified-en-0.6b",
    "eou": "nvidia/parakeet_realtime_eou_120m-v1",
    "nemotron": "nvidia/nemotron-3.5-asr-streaming-0.6b",
    "whisper": "openai/whisper-large-v3-turbo",
}


class CacheAware:
    """NeMo cache-aware RNNT. Advance only whole encoder blocks until flush."""

    def __init__(self, path, name):
        import torch
        from nemo.collections.asr.models import ASRModel
        from nemo.collections.asr.parts.submodules.rnnt_decoding import RNNTDecodingConfig
        from nemo.collections.asr.parts.utils.streaming_utils import CacheAwareStreamingAudioBuffer
        if not torch.cuda.is_available():
            raise RuntimeError("CUDA required")
        torch.set_float32_matmul_precision("high")
        self.torch = torch
        m = ASRModel.restore_from(str(path), map_location="cpu")
        m.freeze()
        self.unified = name == "unified"
        if self.unified:
            m.encoder.set_default_att_context_size(att_context_size=[70, 1, 3])
        m.preprocessor.featurizer.dither = 0.0
        m.preprocessor.featurizer.pad_to = 0
        if name == "nemotron":
            m.encoder.set_default_att_context_size(att_context_size=[56, 3])
        cfg = RNNTDecodingConfig(fused_batch_size=-1)
        cfg.strategy = "greedy_batch"
        cfg.greedy.use_cuda_graph_decoder = False
        m.change_decoding_strategy(cfg)
        if hasattr(m, "set_inference_prompt"):
            m.set_inference_prompt("en-US")
        self.model = m.cuda().eval()
        self.buffer = None if self.unified else CacheAwareStreamingAudioBuffer(self.model)


    def new_state(self, hints=()):
        from copy import copy, deepcopy
        m = self.model
        if hints:
            # Keep the graph and the hypotheses local to this utterance. The
            # shared model and its decoding configuration are never modified.
            cfg = deepcopy(m.cfg.decoding)
            cfg.greedy.boosting_tree.key_phrases_list = list(hints)
            cfg.greedy.boosting_tree_alpha = 1.0
            m = copy(m)
            m.decoding = type(m.decoding)(decoding_cfg=cfg, decoder=m.decoder,
                                         joint=m.joint, tokenizer=m.tokenizer)
        cache = None if self.unified else m.encoder.get_initial_cache_state(batch_size=1)
        return SimpleNamespace(buf=copy(self.buffer), pcm=bytearray(), text="", hyp=None,
                               pred=None, cache=cache, model=m, offset=0)

    def buffered(self, state, final):
        # Unified requires explicit left and right context. Keep only outputs
        # belonging to the new chunk. Encoder stride is 80 ms.
        import numpy as np
        stride = 2560
        stop = len(state.pcm) if final else (len(state.pcm) // stride - 3) * stride
        if stop <= state.offset:
            return state.text
        start = max(0, state.offset - 70 * stride)
        data = np.frombuffer(state.pcm, dtype="<i2", offset=start).astype(np.float32) / 32768
        t = self.torch
        with t.inference_mode():
            x = t.from_numpy(data).unsqueeze(0).cuda()
            output, length = state.model(input_signal=x, input_signal_length=t.tensor([len(data)], device="cuda"))
            left = (state.offset - start) // stride
            end = int(length.item()) if final else (stop - start) // stride
            if end > left:
                state.hyp = state.model.decoding.rnnt_decoder_predictions_tensor(
                    output[:, :, left:end], t.tensor([end-left], device="cuda"),
                    return_hypotheses=True, partial_hypotheses=state.hyp)
                state.text = state.hyp[0].text.strip()
            state.offset = stop
        return state.text

    def feed(self, state, pcm, final=False):
        import numpy as np
        torch = self.torch
        b = state.buf
        state.pcm.extend(pcm)
        if not state.pcm or (len(state.pcm) < 1024 and not final):
            return state.text
        if len(state.pcm) > 32 * 32000:
            raise ValueError("Turn too long")
        if self.unified:
            return self.buffered(state, final)
        with torch.inference_mode():
            # Recompute only mel frames with a short overlap for the STFT.
            # The encoder, transducer, and accumulated features remain live.
            samples = np.frombuffer(state.pcm, dtype="<i2").astype(np.float32) / 32768
            if final:
                samples = np.pad(samples, (0, 1280))
            first = max(0, b.buffer_idx - 3)
            features, _ = b.preprocess_audio(samples[first * 160:])
            if first:
                features = torch.cat([b.buffer[:, :, :first], features], dim=-1)
            b.buffer = features
            n = features.size(-1)
            b.streams_length = torch.tensor([n], device=self.model.device)
            while b.buffer_idx < n:
                size = b.streaming_cfg.chunk_size
                if isinstance(size, list):
                    size = size[1 if b.buffer_idx else 0]
                if not final and b.buffer_idx + size + 2 > n:
                    break
                drop = b.streaming_cfg.drop_extra_pre_encoded if b.buffer_idx else 0
                packet = next(iter(b), None)
                if packet is None:
                    break
                x, lengths = packet
                pred, texts, channel, time, length, hyp = state.model.conformer_stream_step(
                    processed_signal=x, processed_signal_length=lengths,
                    cache_last_channel=state.cache[0], cache_last_time=state.cache[1],
                    cache_last_channel_len=state.cache[2],
                    keep_all_outputs=final and b.is_buffer_empty(),
                    previous_hypotheses=state.hyp, previous_pred_out=state.pred,
                    drop_extra_pre_encoded=drop, return_transcription=True)
                state.cache, state.hyp, state.pred = (channel, time, length), hyp, pred
                text = getattr(texts[0], "text", texts[0])
                state.text = re.sub(r"<[^>]{1,24}>", "", text).strip()
        return state.text


class RollingWhisper:
    """Comparison only. Whisper re-decodes snapshots, without an encoder cache."""

    def __init__(self, path):
        from faster_whisper import WhisperModel
        self.model = WhisperModel(str(path), device="cuda", compute_type="float16",
                                  local_files_only=True)

    def new_state(self, hints=()):
        return SimpleNamespace(pcm=bytearray(), seen=0, text="")

    def feed(self, state, pcm, final=False):
        import numpy as np
        state.pcm.extend(pcm)
        if len(state.pcm) > 32 * 32000:
            raise ValueError("Turn too long")
        if state.pcm and (final or len(state.pcm) - state.seen >= 25600):
            samples = np.frombuffer(state.pcm, dtype="<i2").astype(np.float32) / 32768
            words, _ = self.model.transcribe(samples, language="en", beam_size=1,
                                             condition_on_previous_text=False)
            state.text = "".join(part.text for part in words).strip()
            state.seen = len(state.pcm)
        return state.text


def validate_hints(hints):
    if not isinstance(hints, list) or len(hints) > 8:
        raise ValueError
    for phrase in hints:
        if (not isinstance(phrase, str) or
                not re.fullmatch(r"[A-Z][A-Za-z]{2,23}(?: [A-Z][A-Za-z]{2,15})?", phrase)
                or re.search(r"token|secret|password|apikey|\b(stop|start|cancel|task|pause|resume|scroll)\b",
                             phrase, re.I)):
            raise ValueError
    return tuple(hints)


async def listen(decoder, name, token, port):
    from websockets.asyncio.server import serve
    from websockets.exceptions import ConnectionClosed

    if len(token) < 32:
        raise ValueError("Missing ASR credential")
    active = None
    boosting = name != 'whisper'

    def check(ws, request):
        nonlocal active
        auth = request.headers.get_all("Authorization")
        if (request.path != "/v1/asr/stream" or request.headers.get_all("Origin")
                or len(auth) != 1 or not hmac.compare_digest(auth[0].encode(), ("Bearer " + token).encode())):
            return ws.respond(401, "Unauthorized")
        if active and active.close_code is None:
            return ws.respond(409, "Busy")
        active = ws

    async def handle(ws):
        async def send(**event):
            await asyncio.wait_for(ws.send(json.dumps(event)), 3)

        await send(type="ready", version=1, model=MODELS[name], sample_rate=16000,
                   phrase_boosting=boosting)
        uid = state = None
        try:
            while True:
                raw = await asyncio.wait_for(ws.recv(), 45)
                try:
                    if isinstance(raw, str):
                        msg = json.loads(raw)
                        if not isinstance(msg, dict) or not isinstance(msg.get('id'), str):
                            raise ValueError
                        if msg.get('type') == 'start':
                            if uid or not re.fullmatch('[a-zA-Z0-9_.-]{1,64}', msg['id']):
                                raise ValueError
                            hints = validate_hints(msg.get('hints', []))
                            if hints and not boosting:
                                raise ValueError
                            state = await asyncio.to_thread(decoder.new_state, hints)
                            uid, size, rev, last = msg['id'], 0, 0, ''
                            continue
                        if uid != msg['id'] or msg.get('type') not in ('end', 'cancel'):
                            raise ValueError
                        if msg['type'] == 'cancel':
                            await send(type='canceled', id=uid)
                            state = uid = None
                            continue
                        final, raw = True, b''
                    else:
                        final = False
                    if not uid or (not final and not raw) or len(raw) % 2:
                        raise ValueError
                    size += len(raw)
                    if not 0 < size <= 32 * 32000:
                        raise ValueError
                except (ValueError, RecursionError):
                    await send(type='error', code='invalid_request')
                    state = uid = None
                    continue
                text = await asyncio.to_thread(decoder.feed, state, raw, final)
                if final or text and text != last:
                    rev += 1
                    await send(type='final' if final else 'partial', id=uid, revision=rev, text=text)
                    last = text
                if final:
                    state = uid = None
        except (ConnectionClosed, TimeoutError):
            pass
        except Exception as exc:
            print("ASR error", type(exc).__name__, flush=True)
            await ws.close(1011, "Decoder failure")

    return await serve(handle, "127.0.0.1", port, process_request=check,
                       compression=None, max_size=6400, max_queue=16, close_timeout=1)


async def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("name", choices=MODELS)
    parser.add_argument("checkpoint", type=Path)
    parser.add_argument("port", type=int)
    args = parser.parse_args()
    path = args.checkpoint.resolve(strict=True)
    token = Path("token").read_text().strip()
    if len(token) < 32:
        raise ValueError("Missing local service token")
    if args.name == "whisper":
        decoder = RollingWhisper(path)
    else:
        decoder = CacheAware(path, args.name)
    decoder.feed(decoder.new_state(), bytes(32000), final=True)
    async with await listen(decoder, args.name, token, args.port):
        print("ready", args.name, args.port, flush=True)
        await asyncio.Future()


if __name__ == "__main__":
    asyncio.run(main())
