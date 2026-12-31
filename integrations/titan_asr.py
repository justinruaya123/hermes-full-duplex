"""One private ME3 v1 inference worker per GPU checkpoint. No audio logging."""
import argparse
import asyncio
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
        if name == "nemotron":
            m.encoder.set_default_att_context_size(att_context_size=[56, 3])
        cfg = RNNTDecodingConfig(fused_batch_size=-1)
        cfg.strategy = "greedy_batch"
        cfg.greedy.use_cuda_graph_decoder = False
        m.change_decoding_strategy(cfg)
        if hasattr(m, "set_inference_prompt"):
            m.set_inference_prompt("en-US")
        self.model = m.cuda().eval()
        self.buffer = CacheAwareStreamingAudioBuffer(self.model)
        print(name, self.buffer.streaming_cfg, flush=True)

    def new_state(self):
        from copy import copy
        buf = copy(self.buffer)
        return SimpleNamespace(buf=buf, pcm=bytearray(), text="", hyp=None, pred=None,
                               cache=self.model.encoder.get_initial_cache_state(batch_size=1))

    def feed(self, state, pcm, final=False):
        import numpy as np
        torch = self.torch
        b = state.buf
        state.pcm.extend(pcm)
        if not state.pcm or (len(state.pcm) < 1024 and not final):
            return state.text
        if len(state.pcm) > 32 * 32000:
            raise ValueError("Turn too long")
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
                pred, texts, channel, time, length, hyp = self.model.conformer_stream_step(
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

    def new_state(self):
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


async def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("name", choices=MODELS)
    parser.add_argument("checkpoint", type=Path)
    parser.add_argument("port", type=int)
    args = parser.parse_args()
    import server  # Existing ME3 asr-stream checkout on the inference host.
    path = args.checkpoint.resolve(strict=True)
    token = Path("token").read_text().strip()
    if len(token) < 32:
        raise ValueError("Missing local service token")
    if args.name == "unified":
        from decoder import ParakeetDecoder
        decoder = ParakeetDecoder(str(path))
    elif args.name == "whisper":
        decoder = RollingWhisper(path)
    else:
        decoder = CacheAware(path, args.name)
    decoder.feed(decoder.new_state(), bytes(32000), final=True)
    server.READY = dict(server.READY, model=MODELS[args.name])
    service = await server.start_server(decoder, token, host="127.0.0.1",
                                        port=args.port, max_connections=2)
    print("ready", args.name, args.port, flush=True)
    try:
        await asyncio.Future()
    finally:
        service.close()
        await service.wait_closed()


if __name__ == "__main__":
    asyncio.run(main())
