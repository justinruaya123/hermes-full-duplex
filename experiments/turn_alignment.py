"""Replay clean offsets and incomplete phrases through the real local turn detector."""
import argparse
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


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    args = parser.parse_args()
    for label in ("weather", "spoken", "banana", "context", "riddles", "letters",
                  "longer", "mixed", "edit", "tech"):
        clip = (args.folder / (label + ".pcm")).read_bytes()
        print(label, [verdict(clip, offset) for offset in (0, 40, 80, 120)], flush=True)
    for i, prompt in enumerate(UNFINISHED):
        print("unfinished", i, verdict(synth("Samantha", prompt), 0), flush=True)
