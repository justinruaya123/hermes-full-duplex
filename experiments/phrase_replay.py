"""Unpaced decoder comparison on synthetic clips. Never accepts a recording path."""
import argparse
import asyncio
import json

from dashboard import plugin_api as api, pronunciation, titan
from experiments.acoustic_bias import synth


def cases():
    project = ['Bok Choy', 'Redis Cache']
    places = ['Cedar Creek', 'Maple Lane']
    for voice in ('Samantha', 'Daniel', 'Karen'):
        for group, hints, lines in (
            ('project', project, ['Clear the Redis Cache.', 'Let us plant some Bok Choy.',
                                  'Actually change that to Bok Choy.', 'Check Redis Cache again.']),
            ('places', places, ['Meet me at Cedar Creek.', 'We live on Maple Lane.']),
            ('mixed', project, ['Pakiulit ang Redis Cache.', 'Palitan mo ng Bok Choy.']),
            ('control', project, ['Check the cash price.', 'The bog is full of water.',
                                  'Count the beats.', 'Stop the task.']),
        ):
            for text in lines:
                yield voice, group, text, hints


async def main(model):
    phones = pronunciation.load_english()
    if not phones:
        raise RuntimeError("Requires local eSpeak")
    remote = titan.configured(model) if model != 'nemotron' else None
    if remote:
        remote.share_hints = True
    try:
        for i, (voice, group, text, hints) in enumerate(cases()):
            pcm = synth(voice, text)
            terms = ' '.join(hints).split()
            base = pronunciation.Spellings(terms, phones)
            scoped = pronunciation.Spellings(terms, phones, hints)
            for enabled in (bool(i % 2), not i % 2):
                choices = hints if enabled else []
                engine = api.TitanTurn(remote) if remote else api.Nemotron()
                if remote:
                    engine.hints = choices
                elif choices:
                    engine.bias = api.bias_packet(choices)
                try:
                    for offset in range(0, len(pcm), 5120):
                        await engine.decode(pcm[offset:offset+5120], False)
                    raw = await engine.decode(b'', True)
                finally:
                    await engine.close()
                print(json.dumps(dict(model=model, voice=voice, group=group, reference=text,
                                      bias=enabled, raw=raw, previous=base.correct(raw, canonical=True),
                                      current=scoped.correct(raw, canonical=True))), flush=True)
    finally:
        if remote:
            await remote.close()
        proc = api.Nemotron.idle
        if proc and proc.returncode is None:
            proc.terminate()
            await proc.wait()


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--asr', choices=['nemotron', 'titan-eou'], default='nemotron')
    asyncio.run(main(parser.parse_args().asr))
