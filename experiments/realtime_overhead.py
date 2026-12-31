"""CPU cost for the same 160 ms of silence, without sockets, devices or inference."""
import asyncio
import base64
import json
import statistics
from time import perf_counter_ns

from dashboard import realtime_provider as rt


class Sink:
    async def feed(self, pcm, end, playback):
        if not 4800 <= len(pcm) <= 5120:
            raise ValueError("Unexpected conversion duration")
        return {}

    async def reset(self):
        pass


async def main():
    sink = Sink()
    session = rt.Session(None, sink)
    session.auto = False
    block = bytes(5120)
    packet = bytes(1920)

    async def native():
        data = rt.live.HEADER.pack(1, 0, 0) + block
        _, _, end = rt.live.HEADER.unpack_from(data)
        await sink.feed(data[rt.live.HEADER.size:], end, False)

    async def external():
        for _ in range(4):
            data = json.dumps(dict(type="input_audio_buffer.append",
                                   audio=base64.b64encode(packet).decode()))
            await session.handle(json.loads(data))

    results = {native: [], external: []}
    for i in range(1050):
        if i % 100 == 0:
            await session.clear()
        for fn in ([native, external] if i % 2 else [external, native]):
            start = perf_counter_ns()
            await fn()
            elapsed = (perf_counter_ns() - start) / 1e6
            if i >= 50:
                results[fn].append(elapsed)
    for fn, times in results.items():
        print(fn.__name__, len(times), "median %.4f ms, p95 %.4f ms" %
              (statistics.median(times), statistics.quantiles(times, n=100)[94]))


if __name__ == "__main__":
    asyncio.run(main())
