"""Replay clean offsets and incomplete phrases through the real local turn detector."""
import argparse
import asyncio
import csv
import sys
from pathlib import Path

from dashboard import plugin_api as api
from dashboard.realtime_provider import Session
from experiments.acoustic_bias import synth
from experiments.realtime_bench import to_wire

UNFINISHED = (
    "I wanted to ask you about the",
    "One of the things that I really like about",
    "Can you look up the weather in",
    "I would like to change the color because",
    "I am not sure whether to use",
    "Before we get started, I just want to",
    "And I was thinking that maybe we could",
    "If the weather is good tomorrow, then",
)


def verdict(raw, offset):
    wire = bytes(offset * 48) + to_wire(raw) + bytes(96000)
    session = Session(None, None)
    detector = api.TurnDetector(api.turn_model())
    for i in range(0, len(wire), 7680):
        pause = detector.feed(session.convert(wire[i:i+7680]))
        if i > 48000 and pause["quiet"] >= (14 if pause["complete"] else 40):
            return ("finish" if pause["complete"] else "hold", i // 48)
    raise RuntimeError("No endpoint")


async def first_text(engine, pcm, offset):
    """Input duration to first text, independent of wall time and worker load."""
    first = None
    # Match the first verified packet. Tiny first feeds bypass prefix handling.
    i = 0
    while i < len(pcm):
        chunk = pcm[i:i+(25600 if not i else 2560)]
        text = await engine.decode(chunk, False)
        i += len(chunk)
        if first is None and text:
            first = i // 32 - offset
    return first, await engine.decode(b'', True)


async def decoder_sweep(folder):
    from dashboard.realtime_provider import Speech
    from experiments.context_replay import HISTORY

    voice = Speech('test', 'unused')
    for exchange in HISTORY:
        voice.learn(*exchange)
    names = api.acoustic_names(voice.terms, voice.spelled) + api.acoustic_phrases(voice.terms, voice.phrases)
    bias = api.bias_packet(names)
    writer = csv.writer(sys.stdout, lineterminator='\n')
    writer.writerow(['clip', 'carry_ms', 'input_ms', 'raw_transcript'])
    try:
        for name in ('banana', 'negative', 'walk', 'spoken', 'garden', 'othercase'):
            wire = to_wire((folder / (name + '.pcm')).read_bytes())
            for offset in (0, 40, 80, 120):
                session = Session(None, voice)
                pcm = session.convert(bytes(offset * 48) + wire) + session.convert(None)
                engine = api.Nemotron()
                engine.bias = bias
                try:
                    writer.writerow([name, offset, *await first_text(engine, pcm, offset)])
                finally:
                    await engine.close()
    finally:
        proc = api.Nemotron.idle
        if proc and proc.returncode is None:
            proc.terminate()
            await proc.wait()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    parser.add_argument('--decoder', action='store_true', help='Probe isolated local ASR with synthetic PCM')
    args = parser.parse_args()
    if args.decoder:
        asyncio.run(decoder_sweep(args.folder))
        sys.exit(0)
    for label in ("weather", "spoken", "banana", "context", "riddles", "letters",
                  "longer", "mixed", "edit", "tech"):
        clip = (args.folder / (label + ".pcm")).read_bytes()
        print(label, [verdict(clip, offset) for offset in (0, 40, 80, 120)], flush=True)
    for i, prompt in enumerate(UNFINISHED):
        print("unfinished", i, verdict(synth("Samantha", prompt), 0), flush=True)
