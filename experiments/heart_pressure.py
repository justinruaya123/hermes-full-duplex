"""Run under the installed Heart interpreter. Fixed synthetic text, no device I/O."""
import argparse
import csv
import hashlib
import sys
from pathlib import Path
from time import perf_counter

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--baseline', action='store_true', help='Use MLX default free cache')
    parser.add_argument('--wav-dir', type=Path, help='Write the synthetic WAVs to a new directory')
    args = parser.parse_args()
    if args.wav_dir:
        args.wav_dir.mkdir()

    import mlx.core as mx
    from kokoro_mlx import KokoroTTS

    sys.path.insert(0, str(ROOT / 'dashboard'))
    from heart_voice import CACHE_LIMIT, render

    if not args.baseline:
        mx.set_cache_limit(CACHE_LIMIT)
    model = KokoroTTS.from_pretrained(Path(sys.prefix) / '../model')
    cases = [('cue', 'Hmm.'), ('alternate', 'Mm-hmm.')]
    with (ROOT / 'docs/p52w-responses.csv').open() as f:
        cases.extend((r['clip'], r['answer']) for r in csv.DictReader(f)
                     if r['mode'] == 'native' and int(r['trial']) <= 8)

    writer = csv.writer(sys.stdout, lineterminator='\n')
    writer.writerow(['cache', 'clip', 'render_ms', 'cache_bytes', 'active_bytes', 'wav_bytes', 'sha256'])
    for i, (clip, text) in enumerate(cases):
        # Kokoro's excitation uses random noise. Only the replay fixes its seed.
        mx.random.seed(i)
        start = perf_counter()
        wav = render(model, text)
        writer.writerow(['default' if args.baseline else 'bounded', clip,
                         round((perf_counter() - start) * 1000), mx.get_cache_memory(),
                         mx.get_active_memory(), len(wav), hashlib.sha256(wav).hexdigest()])
        sys.stdout.flush()
        if args.wav_dir:
            (args.wav_dir / (clip + '.wav')).write_bytes(wav)


if __name__ == '__main__':
    main()
