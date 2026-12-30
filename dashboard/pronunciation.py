"""Turn-local English pronunciation comparisons for the Mac Live helper."""

import re
from functools import lru_cache
from pathlib import Path


@lru_cache(maxsize=1)
def load_english():
    """Initialize once in the helper. No playback, subprocess or network."""
    import ctypes as ct

    for prefix in ("/opt/homebrew", "/usr/local"):
        path = Path(prefix) / "lib/libespeak-ng.dylib"
        if not path.is_file():
            continue
        try:
            lib = ct.CDLL(str(path))
            # Synchronous output, DONT_EXIT on missing data.
            if lib.espeak_Initialize(2, 0, None, 0x8000) <= 0:
                return None
            if lib.espeak_SetVoiceByName(b"en-us") != 0:
                return None
            convert = lib.espeak_TextToPhonemes
            convert.restype = ct.c_char_p
            convert.argtypes = [ct.POINTER(ct.c_char_p), ct.c_int, ct.c_int]
        except (AttributeError, OSError):
            return None

        def phones(word):
            source = ct.c_char_p(word.encode())
            data = convert(ct.byref(source), 1, ord("_") << 8) or b""
            return tuple(re.findall(r"[^_,':; ]+", data.decode("ascii", errors="ignore")))

        return phones
    return None


# Ignore voicing only alongside another recognized term (beads vs beets).
VOICING = {"d": "t", "z": "s", "g": "k", "b": "p", "v": "f", "t2": "t"}
PROTECTED = set("""
a an the is are i for or on of to too and if it do my as by from you we be me us in at
not no never yes can cannot stop start pause end cancel run send change delete remove
open save write right left add use one two three four five six seven eight nine ten zero
""".split())
TOKEN = re.compile(r"([a-zA-Z]{2,24})([.,!?;:]?)")
LINK = re.compile(r"(?:and|or|with|in|of|the|for|to|on|a|an|versus|vs)")


def signature(phones):
    return tuple(VOICING.get(p, p) for p in phones)


class Spellings:
    """Only use evidence in this utterance. Never feed a correction back as evidence."""

    def __init__(self, terms, phones):
        self.phones = lru_cache(maxsize=96)(phones)
        self.terms = {w.lower(): w for w in terms if w.lower() not in PROTECTED}
        self.index = {}
        for word, spelling in self.terms.items():
            key = signature(self.phones(word))
            if len(key) >= 2:
                self.index[key] = None if key in self.index else spelling

    def correct(self, text):
        if not self.index or len(text) > 600 or re.search(r"[@/\\`=]|https?:|--|\b(?:token|secret|password)\b", text, re.I):
            return text
        parts = text.split(" ")
        tokens = [TOKEN.fullmatch(part) for part in parts]
        words = [m[1].lower() if m else "" for m in tokens]

        def anchored(start, end):
            for step, pos in ((-1, start - 1), (1, end + 1)):
                for _ in range(3):
                    if not 0 <= pos < len(words) or not words[pos]:
                        break
                    if tokens[pos if step < 0 else pos - 1][2] not in ("", ","):
                        break
                    if words[pos] in self.terms:
                        return True
                    if not LINK.fullmatch(words[pos]):
                        break
                    pos += step
            return False

        for i, word in enumerate(words):
            if parts[i] is None or not word or word in PROTECTED or word in self.terms:
                continue
            # An ASR token can span two known names. Require both the
            # spelled prefix and a neighboring topic before splitting it.
            if len(word) >= 6 and anchored(i, i):
                joined = [self.terms[first] + " " + second
                          for first in self.terms if len(first) >= 3 and word.startswith(first)
                          and len(word) - len(first) >= 3
                          and (second := self.index.get(signature(self.phones(word[len(first):]))))]
                if len(joined) == 1:
                    parts[i] = joined[0] + tokens[i][2]
                    continue
            sequence = ()
            for j in range(i, min(i + 3, len(words))):
                if not words[j] or words[j] in PROTECTED or words[j] in self.terms:
                    break
                sequence += self.phones(words[j])
                target = self.index.get(signature(sequence))
                if target:
                    # An exact multiword sound can resolve a split name on its
                    # own. Single-word homophones always need an adjacent topic.
                    distinct = j > i and len(sequence) >= 5 and sequence == self.phones(target.lower())
                    if distinct or anchored(i, j):
                        parts[i] = target + tokens[j][2]
                        for k in range(i + 1, j + 1):
                            parts[k] = None
                        break
                if tokens[j][2]:
                    break
        return " ".join(p for p in parts if p is not None)
