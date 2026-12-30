"""Replay a 16 kHz PCM16 WAV locally, without sending, transcribing or playing it."""

import argparse
from pathlib import Path
from time import perf_counter
import wave

import numpy as np
from faster_whisper.vad import VadOptions, get_speech_timestamps

from dashboard import plugin_api as api


def evaluate(filename, seconds):
    with wave.open(str(filename)) as audio:
        if audio.getframerate() != 16000 or audio.getsampwidth() != 2:
            raise ValueError("Expected 16 kHz PCM16 WAV")
        pcm = np.frombuffer(audio.readframes(16000 * seconds), "<i2")
        channels = pcm.reshape(-1, audio.getnchannels()).T

    api.listener_model()
    costs = []
    for index, samples in enumerate(channels):
        speech = get_speech_timestamps(
            samples.astype(np.float32) / 32768,
            VadOptions(threshold=.5, min_silence_duration_ms=448,
                       min_speech_duration_ms=350, max_speech_duration_s=28, speech_pad_ms=0),
        )
        next_cue = 0
        times = []
        for segment in speech:
            predictor = api.ListenerCue()
            start = max(0, segment["start"] - 5120)
            turn = samples[start:segment["end"]].tobytes()
            proposed = False
            for offset in range(0, len(turn) - 5119, 5120):
                before = perf_counter()
                age = predictor.feed(turn[offset:offset + 5120])
                costs.append((perf_counter() - before) * 1000)
                position = start / 16000 + (offset + 5120) / 32000
                if age is not None and not proposed and position >= next_cue:
                    proposed = True
                    times.append(round(position, 2))
                    next_cue = position + 15
        print(f"Channel {index+1}, {len(speech)} segments, {len(times)} candidate times (s)", times)
    if costs:
        print(f"{len(costs)} packets, model ms per 160 ms at p50/p95/p99",
              np.percentile(costs, [50, 95, 99]).round(3))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("wav", type=Path)
    parser.add_argument("--model", type=Path, default=api.LISTENER_MODEL)
    parser.add_argument("--seconds", type=int, default=360)
    args = parser.parse_args()
    api.LISTENER_MODEL = args.model
    evaluate(args.wav, args.seconds)
