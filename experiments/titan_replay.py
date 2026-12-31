"""Paced synthetic ME3 utterances across configured ASR endpoints, no speaker."""
import argparse
import asyncio
import json
from pathlib import Path
from time import monotonic

from dashboard.titan import MODELS, configured


async def measure(client, pcm, hints=()):
    start = monotonic()
    first = None
    for i in range(0, len(pcm), 5120):
        await asyncio.sleep(max(0, start + min(i + 5120, len(pcm)) / 32000 - monotonic()))
        await client.feed(pcm[i:i + 5120], False, hints=hints)
        if first is None and client.first.is_set():
            first = round((monotonic() - start) * 1000)
    end = monotonic()
    text = await client.feed(b'', True, hints=hints)
    return dict(partial_poll_ms=first, flush_ms=round((monotonic() - end) * 1000), transcript=text)


async def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    parser.add_argument("--models", nargs="+", choices=MODELS, default=list(MODELS))
    parser.add_argument("--cases", nargs="+", default=["banana", "context", "pair", "negative", "edit", "spoken"])
    parser.add_argument("--hints", action="store_true")
    args = parser.parse_args()
    for name in args.models:
        c = configured(name)
        c.share_hints = args.hints
        try:
            await c.connect()
            for label in args.cases:
                result = await measure(c, (args.folder / (label + ".pcm")).read_bytes(),
                                       ["Bok Choy", "Redis Cache", "Hermes", "Nemotron", "Kokoro", "Freefall", "Deepgram"])
                print(json.dumps(dict(model=name, case=label, **result)), flush=True)
        finally:
            await c.close()


if __name__ == "__main__":
    asyncio.run(main())
