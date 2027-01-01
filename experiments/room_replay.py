"""Build identical 16 kHz mixtures for the native and Realtime ASR replays."""
import argparse
import json
from pathlib import Path

from experiments.extraction_replay import clips, readers, mix, process, floats

NAMES = ('enroll1', 'enroll2', 'enroll3', 'check')


def write(folder, refs, cases):
    folder.mkdir(parents=True, exist_ok=True)
    for name, clip in zip(NAMES, refs, strict=True):
        (folder / (name + '.pcm')).write_bytes(clip)
    labels = {}
    for index, (key, level, speaker, audio, first, last, text) in enumerate(cases):
        name = 'room' + str(index)
        (folder / (name + '.pcm')).write_bytes(process(lambda x: x, audio))
        labels[name] = dict(key=key, level=level, speaker=speaker, first=first/16,
                            last=last/16, text=text)
    (folder / 'cases.json').write_text(json.dumps(labels))


def generate(path, archive):
    import numpy as np

    cache = path / 'mac'
    cache.mkdir(parents=True, exist_ok=True)
    refs, cases = clips(cache, ['banana', 'edit'])
    selected = []
    for case, voice in zip([c for c in cases if c[1] == 'clean'], ('Daniel', 'Karen'), strict=True):
        key, _, _, audio, first, last, text = case
        selected.append(case)
        other = floats((cache / ('room-' + voice + '.pcm')).read_bytes())[5120:-10000]
        for level in (18, 12, 6, 0):
            selected.append((key, str(level), voice, mix(audio, np.resize(other, len(audio)), level),
                             first, last, text))
    selected.extend(c for c in cases if c[1] == 'alone' and c[2] != 'Moira')
    write(path / 'synth', refs, selected)
    (_, _), (refs, loud) = readers(archive)
    (_, _), (_, quiet) = readers(archive, quiet=True)
    write(path / 'human', refs, loud + quiet)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path)
    parser.add_argument('archive', type=Path)
    args = parser.parse_args()
    generate(args.folder, args.archive)
