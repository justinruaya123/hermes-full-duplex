"""Compare the installed worker and pinned MLX Community BF16 on synthetic PCM."""
import argparse
import hashlib
import json
from pathlib import Path

from dashboard.bias import BiasedJoint, PrefixBias, compile_bias
from experiments.context_replay import PHRASES
from experiments.nemotron_modes import CLIPS, MODEL, scan

BF16_SHA = '1b78e4551371b1438daba0e8c9e1673bb18606994c1bcc493d85c5454d428ee5'
NAMES = ['Hermes', 'Freefall', 'Kokoro', 'Nemotron', 'Redis', 'Deepgram']
HINTS = {
    'off': [],
    'names': NAMES,
    'pairs': NAMES + PHRASES,
    'scoped': ['Parakeet' if w == 'Redis' else w for w in NAMES] + PHRASES,
}


def community_model(path):
    """Use all published parameters and only the installed frontend's two constants."""
    import mlx.core as mx
    from mlx_speech.models.nemotron_asr.checkpoint import load_state_dict_strict
    from mlx_speech.models.nemotron_asr.config import NemotronASRConfig
    from mlx_speech.models.nemotron_asr.model import NemotronASRModel

    with path.open('rb') as file:
        if hashlib.file_digest(file, 'sha256').hexdigest() != BF16_SHA:
            raise ValueError('Expected the pinned MLX Community BF16 snapshot')
    config = json.loads((MODEL / 'config.json').read_text())
    config.pop('quantization')
    model = NemotronASRModel(NemotronASRConfig.from_dict(config))
    weights = mx.load(str(path))
    base = mx.load(str(MODEL / 'model.safetensors'))
    for key in ('preprocessor.featurizer.fb', 'preprocessor.featurizer.window'):
        weights[key] = base[key]
    load_state_dict_strict(model, weights)
    model.eval()
    mx.eval(model.parameters())
    return model


def replay(folder, model, label, cases):
    import numpy as np
    from tokenizers import Tokenizer

    tokenizer = Tokenizer.from_file(str(MODEL / 'tokenizer.json'))
    boundary = json.loads((MODEL / 'config.json').read_text())['vocabulary'].index('▁')
    boosts = {}
    runtime = model.stream_session().model
    for _, kind in cases:
        if not HINTS[kind] or kind in boosts:
            continue
        paths = [tokenizer.encode(form, add_special_tokens=False).ids
                 for word in HINTS[kind] for form in [word, word.lower()]]
        boosts[kind] = compile_bias(runtime, PrefixBias(paths, boundary), .8, 4.)
    for i, name in enumerate(['banana'] + CLIPS):
        pcm = np.fromfile(folder / (name + '.pcm'), dtype='<i2').astype(np.float32) / 32768
        j = i % len(cases)
        for right, key in cases[j:] + cases[:j]:
            session = model.stream_session(language='en-US', att_context_size=(56, right))
            if key in boosts:
                session.model = BiasedJoint(session.model, session.tokens, *boosts[key])
            result = scan(session, pcm, 160)
            if i:
                print(json.dumps(dict(precision=label, clip=name, window_ms=(right + 1) * 80,
                                      hints=key, **result)), flush=True)


if __name__ == '__main__':
    import mlx_speech

    parser = argparse.ArgumentParser()
    parser.add_argument('folder', type=Path)
    parser.add_argument('--community', type=Path)
    parser.add_argument('--sweep', action='store_true')
    args = parser.parse_args()
    cases = ([(3, 'off'), (3, 'names'), (3, 'pairs'), (6, 'pairs'), (13, 'pairs')]
             if args.sweep else [(3, 'pairs'), (3, 'scoped')])
    if args.community:
        replay(args.folder, community_model(args.community), 'community-bf16', cases)
    else:
        replay(args.folder, mlx_speech.asr.load(str(MODEL)), 'int8', cases)
