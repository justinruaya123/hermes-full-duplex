"""Offline Nemotron joint-score probe. No import from the live plugin."""

import json
import re
import subprocess
import sys
import tempfile
import time
import wave
from collections import Counter, defaultdict
from pathlib import Path

MODEL = Path.home() / ".hermes/voice/nemotron/model"
TERMS = [
    "Beets Radishes Bok Choy Broccoli Cache Redis Hermes Kokoro Parakeet Nemotron Carrot".split(),
    "Thyme Basil Site Safari Pear Plum Serial Receipt Kale Vegetable Cauliflower Cache".split(),
]
DEV = [
    (0, "Where are the beets and radishes?"),
    (0, "Compare Bok Choy and broccoli."),
    (0, "Replace the carrot with cauliflower."),
    (0, "Is the cache ready in Redis?"),
    (0, "Try Hermes with Kokoro."),
    (0, "What about Parakeet and Nemotron?"),
    (1, "Is it thyme or basil?"),
    (1, "Can you see the site in Safari?"),
    (1, "Add the pear and plum."),
    (1, "Show the serial on the receipt."),
    (0, "How many beats per minute?"),
    (0, "The cash is on the table."),
    (0, "Change that to a vegetable."),
    (0, "What position is kale?"),
    (0, "Explain the phases of the moon."),
]
TEST = [
    (0, "How many radishes and beets are on the list?"),
    (0, "Is broccoli above Bok Choy?"),
    (0, "Is there a carrot next to the broccoli?"),
    (0, "How many beats does this song have?"),
    (0, "Give me a one minute break."),
    (0, "What is the price in cash?"),
    (0, "Tell me where I can find the Redis cache."),
    (1, "Do we need another site in Safari?"),
    (0, "Can you try Kokoro with Hermes?"),
    (1, "I would like a pair of gloves."),
    (1, "Can you compare the cost of basil and thyme?"),
    (1, "What time should we leave?"),
]


# Represents explicit spellings. This list is independent of the individual clip.
NAMES = {"Hermes", "Kokoro", "Nemotron", "Parakeet", "Redis", "Safari"}
FRESH = [
    "Please start Kokoro after lunch.",
    "Check the Redis logs for me.",
    "Can we run Nemotron offline?",
    "Did Hermes finish the report?",
    "Tell me more about Parakeet.",
    "Open the bookmarks in Safari.",
    "How many beats are in a bar?",
    "Read this document when you have time.",
    "We can pay in cash today.",
    "The parakeet flew out the window.",
    "Could you repeat the last sentence?",
    "Stop talking for a moment.",
]


def name_paths(terms, paths):
    return [path for i, path in enumerate(paths) if terms[i // 2] in NAMES]


def synthetic(split):
    if split == "fresh":
        for i, text in enumerate(FRESH):
            yield ("Daniel", "Karen", "Samantha")[i % 3], int(i == 5), text
        return
    if split not in ("dev", "test"):
        raise ValueError("Unknown synthetic split")
    for voice in ("Samantha", "Daniel", "Karen"):
        for group, text in (TEST if split == "test" else DEV):
            yield voice, group, text


def synth(voice, text):
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory, "voice.wav")
        subprocess.run(["/usr/bin/say", "-v", voice, "-o", path, "--file-format=WAVE",
                        "--data-format=LEI16@16000", text], check=True)
        with wave.open(str(path)) as wav:
            if wav.getparams()[:3] != (1, 2, 16000):
                raise ValueError("Need mono 16 kHz PCM16")
            return bytes(10240) + wav.readframes(wav.getnframes()) + bytes(14336)


def generate(folder, split):
    for i, (voice, _, text) in enumerate(synthetic(split)):
        (folder / f"{split}{i}.pcm").write_bytes(synth(voice, text))


def prepare(folder):
    from tokenizers import Tokenizer

    folder.mkdir(parents=True, exist_ok=True)
    tokenizer = Tokenizer.from_file(str(MODEL / "tokenizer.json"))
    vocab = json.loads((MODEL / "config.json").read_text())["vocabulary"]
    if not all(tokenizer.id_to_token(i) == t for i, t in enumerate(vocab)):
        raise ValueError("Tokenizer and checkpoint vocabularies differ")
    paths = [[tokenizer.encode(form, add_special_tokens=False).ids
              for word in terms for form in (word, word.lower())] for terms in TERMS]
    (folder / "paths.json").write_text(json.dumps([vocab.index("▁"), paths]))
    for split in ("dev", "test", "fresh"):
        generate(folder, split)


class PrefixBias:
    def __init__(self, paths, boundary):
        edges = defaultdict(set)
        self.roots = set()
        for path in paths:
            if path[0] != boundary:
                self.roots.add(path[0])
            for i in range(1, len(path)):
                if path[:i] != [boundary]:
                    edges[tuple(path[:i])].add(path[i])
        self.edges = edges
        self.depth = max(map(len, edges), default=0)

    def next(self, tokens):
        suffix = tuple(tokens[-self.depth:]) if self.depth else ()
        found = set()
        for i in range(len(suffix)):
            found.update(self.edges.get(suffix[i:], ()))
        return found


def score(reference, transcript, terms):
    def words(text):
        return re.findall("[a-z0-9]+", text.lower().replace("'", ""))

    ref, hyp = words(reference), words(transcript)
    row = list(range(len(hyp) + 1))
    for i, a in enumerate(ref, 1):
        prev, row = row, [i]
        for j, b in enumerate(hyp, 1):
            row.append(min(row[-1] + 1, prev[j] + 1, prev[j - 1] + (a != b)))
    targets = {t.lower() for t in terms}
    expected = Counter(w for w in ref if w in targets)
    actual = Counter(w for w in hyp if w in targets)
    return (row[-1], len(ref), sum((expected & actual).values()),
            sum(expected.values()), sum((actual - expected).values()))


class BiasedJoint:
    """Per-stream proxy. Keep the installed greedy loop and predictor intact."""

    def __init__(self, model, tokens, tree, vectors):
        self.model = model
        self.tokens = tokens
        self.tree = tree
        self.vectors = vectors
        self.count = -1

    def __getattr__(self, name):
        return getattr(self.model, name)

    def joint(self, encoded, prediction):
        logits = self.model.joint(encoded, prediction)
        if len(self.tokens) != self.count:
            self.count = len(self.tokens)
            self.bias = self.vectors[frozenset(self.tree.next(self.tokens))]
        return logits if self.bias is None else logits + self.bias


def compile_bias(model, tree, entry, continuation):
    import mlx.core as mx
    import numpy as np

    vectors = {}
    for targets in {frozenset(tree.next(p)) for p in [(), *tree.edges]}:
        if not targets and not entry:
            vectors[targets] = None
            continue
        bias = np.zeros(model.blank_id + 1, dtype=np.float32)
        bias[list(tree.roots)] = entry
        bias[list(targets)] = continuation
        vectors[targets] = mx.array(bias)
    mx.eval(*[v for v in vectors.values() if v is not None])
    return tree, vectors


def decode(model, pcm, bias, paced):
    import numpy as np

    start = time.perf_counter()
    session = model.stream_session(language="en-US", att_context_size=(56, 3))
    if bias:
        session.model = BiasedJoint(session.model, session.tokens, *bias)
    setup = (time.perf_counter() - start) * 1000
    first = None
    costs = []
    elapsed = setup
    for offset in range(0, len(pcm), 5120):
        chunk = pcm[offset:offset + 5120]
        end = offset + len(chunk)
        if paced:
            time.sleep(max(0, start + end / 32000 - time.perf_counter()))
        before = time.perf_counter()
        session.feed(np.frombuffer(chunk, dtype="<i2").astype(np.float32) / 32768)
        if end == len(pcm):
            session.finalize()
        text = session.result().text.strip()
        now = time.perf_counter()
        costs.append((now - before) * 1000)
        elapsed = (now - start) * 1000 if paced else max(elapsed, end / 32) + costs[-1]
        if text and first is None:
            first = elapsed
    return dict(raw=text, first=first, tail=elapsed - len(pcm) / 32, costs=costs,
                setup=setup, duration=len(pcm) / 32)


def local(folder, split, modes, paced=False):
    import mlx_speech

    model = mlx_speech.asr.load(str(MODEL))
    boundary, paths = json.loads((folder / "paths.json").read_text())
    runtime = model.stream_session().model
    compiled = {}
    for mode in modes:
        if mode == "base":
            compiled[mode] = [None, None]
        else:
            entry, continuation = map(float, mode.removeprefix("names:").split("+"))
            compiled[mode] = []
            for terms, group_paths in zip(TERMS, paths, strict=True):
                if mode.startswith("names:"):
                    group_paths = name_paths(terms, group_paths)
                tree = PrefixBias(group_paths, boundary)
                compiled[mode].append(compile_bias(runtime, tree, entry, continuation))
    for variants in compiled.values():
        decode(model, bytes(32000), variants[0], False)
    if split == "control":
        cases = []
        for source in ("p51", "p51l"):
            root = folder.parent / source
            items = json.loads((root / "items.json").read_text())
            for item in items[1:]:
                file = root / item["file"]
                cases.append((0, item["text"], file.read_bytes() + bytes(14336)))
    else:
        cases = [(g, text, (folder / f"{split}{i}.pcm").read_bytes())
                 for i, (_, g, text) in enumerate(synthetic(split))]
    for i, (group, ref, pcm) in enumerate(cases):
        shift = i % len(modes)
        for mode in modes[shift:] + modes[:shift]:
            result = decode(model, pcm, compiled[mode][group], paced)
            print(json.dumps(dict(i=i, group=group, ref=ref, mode=mode, **result)), flush=True)


if __name__ == "__main__":
    command, directory, *args = sys.argv[1:]
    if command == "prepare":
        prepare(Path(directory))
    elif command in ("local", "paced") and len(args) >= 2:
        local(Path(directory), args[0], args[1:], command == "paced")
    else:
        sys.exit("Use prepare DIR or local|paced DIR SPLIT MODE [MODE ...]")
