"""Compare first and follow-on Heart renders for fixed synthetic explanations."""
import asyncio
import base64
import csv
import io
import json
import sys
import wave
from time import perf_counter
from types import SimpleNamespace

from dashboard.plugin_api import stream_spoken
from dashboard.realtime import HeartVoice


LINES = [
    'Ice is less dense than liquid water because its crystal structure spaces the molecules further apart.',
    'Clouds look white from the ground because the droplets scatter many wavelengths of light.',
    'The deployment is waiting for approval because one integration check has failed.',
    'I saved the changes locally so that you can compare the two versions before publishing.',
    'The car is still moving slowly although the engine has stopped running.',
    'The first request was served locally whereas the next one went to the remote server.',
]


def opening(line):
    def event(delta, reason=None):
        return SimpleNamespace(choices=[SimpleNamespace(
            delta=SimpleNamespace(content=delta), finish_reason=reason)])

    events = [event(c) for c in json.dumps({'say': line})] + [event('', 'stop')]
    prepared = []
    if stream_spoken(events, '', prepared.append) != line or len(prepared) != 1:
        raise ValueError('Unexpected answer')
    lead, = prepared
    if not line.startswith(lead + ' '):
        raise ValueError('Expected a partial opening')
    return lead, line[len(lead)+1:]


async def measure(voice, text):
    start = perf_counter()
    data = await voice.render(text)
    elapsed = round(1000 * (perf_counter() - start))
    with wave.open(io.BytesIO(base64.b64decode(data.split(',', 1)[1], validate=True))) as wav:
        if wav.getframerate() != 24000 or not wav.getnframes():
            raise ValueError('Invalid speech')
        return elapsed, round(wav.getnframes() / 24)


async def main():
    voice = HeartVoice()
    out = csv.writer(sys.stdout, lineterminator='\n')
    out.writerow(['trial', 'sentence', 'lead', 'full_ms', 'lead_ms', 'tail_ms', 'lead_duration_ms'])
    try:
        await measure(voice, 'The local voice is ready.')
        for trial in range(3):
            for index, line in enumerate(LINES):
                lead, rest = opening(line)
                order = [line, lead, rest] if (index + trial) % 2 else [lead, rest, line]
                results = {part: await measure(voice, part) for part in order}
                out.writerow([trial+1, line, lead, results[line][0], results[lead][0],
                              results[rest][0], results[lead][1]])
                sys.stdout.flush()
    finally:
        await voice.close()


if __name__ == '__main__':
    asyncio.run(main())
