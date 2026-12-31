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


async def recovery(client, prefix, fresh):
    """Abort our own connection after a partial. Never retry the lost utterance."""
    from websockets.exceptions import ConnectionClosed

    await client.feed(prefix, False)
    await asyncio.wait_for(client.first.wait(), 4)
    old = client.uid
    client.ws.transport.abort()
    try:
        await client.feed(b"", True)
    except ConnectionClosed:
        pass
    else:
        raise RuntimeError("An aborted utterance returned a final")
    await client.close()
    start = monotonic()
    await client.connect()
    ready = round((monotonic() - start) * 1000)
    text = await client.feed(fresh, True)
    if client.uid == old:
        raise RuntimeError("Reused interrupted turn")
    return dict(reconnect_ms=ready, transcript=text)


async def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    parser.add_argument("--models", nargs="+", choices=MODELS, default=list(MODELS))
    parser.add_argument("--cases", nargs="+", default=["banana", "context", "pair", "negative", "edit", "spoken"])
    parser.add_argument("--hints", action="store_true")
    parser.add_argument("--drops", type=int, default=0)
    args = parser.parse_args()
    if args.drops and (len(args.models) != 1 or args.hints or args.drops < 0):
        parser.error("Use --drops with one model and no hints")
    for name in args.models:
        c = configured(name)
        c.share_hints = args.hints
        try:
            await c.connect()
            if args.drops:
                prefix = (args.folder / "banana.pcm").read_bytes()[:64000]
                fresh = (args.folder / "edit.pcm").read_bytes()
                for i in range(args.drops):
                    result = await recovery(c, prefix, fresh)
                    print(json.dumps(dict(model=name, trial=i+1, **result)), flush=True)
                continue
            for label in args.cases:
                result = await measure(c, (args.folder / (label + ".pcm")).read_bytes(),
                                       ["Bok Choy", "Redis Cache", "Hermes", "Nemotron", "Kokoro", "Freefall", "Deepgram"])
                print(json.dumps(dict(model=name, case=label, **result)), flush=True)
        finally:
            await c.close()


if __name__ == "__main__":
    asyncio.run(main())
