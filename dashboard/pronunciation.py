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
scroll up down update task turn interrupt please talking speaking okay got see hmm
open save write right left add use one two three four five six seven eight nine ten zero
""".split())
TOKEN = re.compile(r"([a-zA-Z]{2,24})([.,!?;:]?)")
LINK = re.compile(r"(?:and|or|with|in|of|the|for|to|on|a|an|versus|vs)")


def signature(phones):
    return tuple(VOICING.get(p, p) for p in phones)


class Spellings:
    """Only use evidence in this utterance. Never feed a correction back as evidence."""

    def __init__(self, terms, phones, phrases=(), corrections=()):
        self.phones = lru_cache(maxsize=96)(phones)
        self.terms = {w.lower(): w for w in terms if w.lower() not in PROTECTED}
        self.pairs = set()
        for phrase in phrases:
            pair = tuple(phrase.lower().split())
            if len(pair) == 2 and all(word in self.terms for word in pair):
                self.pairs.add(pair)
        self.index = {}
        for word, spelling in self.terms.items():
            key = signature(self.phones(word))
            if len(key) >= 2:
                self.index[key] = None if key in self.index else spelling

        # A correction grants one local vowel pattern, never an arbitrary replacement.
        self.learned = {}
        for heard, target in corrections:
            if not all(re.fullmatch(r"[a-zA-Z]{4,24}", w) for w in (heard, target)):
                continue
            if heard.lower() in PROTECTED or heard.lower() in self.terms:
                continue
            key = self.pattern(heard.lower())
            if key:
                self.learned.setdefault(key, set()).add(target.lower())

    def pattern(self, word):
        sounds = signature(self.phones(word))
        shape = tuple("*" if p and p[0] in "aeiouAEIOU@V0" else p for p in sounds)
        if len(shape) >= 7 and len(shape) - shape.count("*") >= 4:
            return shape

    def personal_name(self, word):
        shape = self.pattern(word)
        names = self.learned.get(shape, ())
        if len(names) != 1:
            return None
        target, = names
        if (target not in self.terms or self.pattern(target) != shape
                or any(self.pattern(other) == shape for other in self.terms if other != target)):
            return None
        return self.terms[target]

    def pair(self, left, right):
        """Resolve a boundary only if both neighbors support a unique reading."""
        second = self.index.get(signature(self.phones(right)))
        if not second or second.lower() == left:
            return
        if self.pairs and left not in self.terms:
            first = self.index.get(signature(self.phones(left)))
            if first and (first.lower(), second.lower()) in self.pairs:
                return first, second
            # One changed sound needs the exact second word of a unique
            # name. A stand-alone near match remains ordinary dictation.
            if right == second.lower() and len(left) >= 4:
                names = [a for a, b in self.pairs if b == right]
                heard = signature(self.phones(left))
                if len(names) == 1 and len(heard) >= 4 and heard not in self.index:
                    target = signature(self.phones(names[0]))
                    if (len(target) == len(heard) and heard[:2] == target[:2]
                            and self.index.get(target) == self.terms[names[0]]
                            and sum(a != b for a, b in zip(heard, target)) == 1):
                        return self.terms[names[0]], second
        # The boundary consonant can be spelled differently on either side.
        if len(left) >= 5 and (left[:-1], second.lower()) in self.pairs:
            tail = self.phones(left)
            head = self.phones(right)
            if tail and head and tail[-1] == head[0] and left[-1] not in "aeiou":
                return self.terms[left[:-1]], second
        # A repeated consonant can migrate across the word boundary.
        if (len(left) >= 5 and left[-1] == right[0] and left[:-1] in self.terms
                and left[-1] not in "aeiou"):
            return self.terms[left[:-1]], second
        # Two unfamiliar halves: require an exact homophone on the right,
        # plus a single vowel confusion on the left. A plain word on its
        # own, or two competing candidates, is never enough.
        if (len(left) < 3 or right in self.terms or self.phones(right) != self.phones(second.lower())
                or not second[0].isupper()):
            return
        candidates = [spelling for word, spelling in self.terms.items()
                      if spelling[0].isupper() and len(word) == len(left)
                      and sum(a != b for a, b in zip(word, left)) == 1
                      and all(a == b or (a in 'aeiou' and b in 'aeiou') for a, b in zip(word, left))]
        if len(candidates) == 1:
            return candidates[0], second

    def clipped_name(self, first, word):
        """A known two-word name can recover a dropped final stop."""
        candidates = [b for a, b in self.pairs if a == first]
        if len(candidates) != 1:
            return
        target = candidates[0]
        heard = self.phones(word)
        full = self.phones(target)
        if (len(heard) >= 3 and len(full) == len(heard) + 1 and full[-1] in {"p", "t", "k"}
                and full[:-1] == heard and signature(heard) not in self.index
                and self.index.get(signature(full)) == self.terms[target]):
            return self.terms[target]

    def near_name(self, word):
        """Require the same consonants and just one vowel change in a long name."""
        heard = signature(self.phones(word))
        if len(heard) < 7 or heard in self.index:
            return None
        match = None
        for key, name in self.index.items():
            if len(key) != len(heard) or key[:3] != heard[:3]:
                continue
            differences = [(a, b) for a, b in zip(key, heard) if a != b]
            if len(differences) != 1:
                continue
            if not all(p and p[0] in "aeiouAEIOU@V0" for p in differences[0]):
                continue
            if not name or match or not name[0].isupper():
                return None
            match = name
        return match

    def correct(self, text, *, canonical=False):
        if not self.terms or len(text) > 600 or re.search(r"[@/\\`=]|https?:|--|\b(?:token|secret|password|spelled|spell it|spelling is)\b", text, re.I):
            return text
        if re.match(r"(?:no[, ]+)?I meant .+?,? not ", text, re.I):
            return text
        # Only combine individual letters for a known project acronym.
        def initials(match):
            raw = match[0]
            key = "".join(raw.split()).lower()
            term = self.terms.get(key)
            return term if term and term.isupper() else raw

        text = re.sub(r"(?<![\w.-])(?:[a-zA-Z] ){2,4}[a-zA-Z]\b", initials, text)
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
            if canonical and word in self.terms and parts[i] is not None:
                parts[i] = self.terms[word] + tokens[i][2]
            if parts[i] is None or not word or word in PROTECTED or word in self.terms:
                continue
            if i+1 < len(words) and not tokens[i][2] and words[i+1] and words[i+1] not in PROTECTED:
                pair = self.pair(word, words[i+1])
                if pair:
                    parts[i] = " ".join(pair) + tokens[i+1][2]
                    parts[i+1] = None
                    continue
            if (self.pairs and i and parts[i-1] is not None and words[i-1] in self.terms
                    and not tokens[i-1][2] and not LITERAL.search(text)):
                name = self.clipped_name(words[i-1], word)
                if name:
                    parts[i-1] = self.terms[words[i-1]]
                    parts[i] = name + tokens[i][2]
                    continue
            # An explicit pair can support its own boundary. Require the exact
            # first word and a unique sound for the entire remaining suffix.
            if self.pairs:
                matches = [(a, b) for a, b in self.pairs if word.startswith(a)
                           and len(word) >= len(a) + 3 and word[len(a):] not in PROTECTED
                           and self.index.get(signature(self.phones(word[len(a):]))) == self.terms[b]]
                if len(matches) == 1:
                    a, b = matches[0]
                    parts[i] = self.terms[a] + " " + self.terms[b] + tokens[i][2]
                    continue
            # An exact split into two distinctive project names is sufficient.
            if len(word) >= 8:
                exact = [(self.terms[word[:k]], self.terms[word[k:]])
                         for k in range(4, len(word)-3)
                         if word[:k] in self.terms and word[k:] in self.terms]
                if len(exact) == 1 and all(t[0].isupper() for t in exact[0]):
                    parts[i] = " ".join(exact[0]) + tokens[i][2]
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
            if len(word) >= 6 and anchored(i, i):
                name = (self.personal_name(word) if self.learned else None) or self.near_name(word)
                if name:
                    parts[i] = name + tokens[i][2]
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
                    if j == i and any(b == target.lower() for _, b in self.pairs):
                        if i == 0 or (words[i-1], target.lower()) not in self.pairs or tokens[i-1][2]:
                            break
                    if distinct or anchored(i, j):
                        parts[i] = target + tokens[j][2]
                        for k in range(i + 1, j + 1):
                            parts[k] = None
                        break
                if tokens[j][2]:
                    break
        return " ".join(p for p in parts if p is not None)


LITERAL = re.compile(r'["“”`/@_]|\w\.\w|\b(?:literal|verbatim|spell|quote|filename|password|token|secret)\b', re.I)


def taglish(text, protected=()):
    """Conservative spelling and word boundaries in opted-in mixed speech."""
    if LITERAL.search(text):
        return text

    # Repair function words only inside a mixed construction. A pinned
    # spelling takes precedence even when it sounds like a particle.
    if re.search(r'\bang\b', text, re.I):
        keep = {w for term in protected for w in term.lower().split()}
        if 'pacy' not in keep:
            text = re.sub(r'^Pacy (?=(?:open|check|review|read|show|save|copy) ang\b)',
                          'Paki ', text, flags=re.I)
        if 'paredi' not in keep:
            text = re.sub(r'\b([Hh]indi) paredi (?=ang\b)', r'\1 pa ready ', text)
        if not keep.intersection({'and', 'naden'}):
            text = re.sub(r'^(Ano ang \w+) and (\w+) naden(?=[.?!]?$)',
                          r'\1 ng \2 natin', text, flags=re.I)
        if 'say' not in keep and re.match(r'^paki[ -]\w+ ang ', text, re.I):
            text = re.sub(r'\bsay (?=\w+ (?:natin|namin|nila|ko|mo)\b)', 'sa ', text, flags=re.I)

    # Require a separate Filipino marker. Do not globally replace English
    # homophones, infer a missing verb, or add or remove a negation.
    if re.search(r'\bang\b', text, re.I):
        text = re.sub(r'^anno(?=\s+ang\b)', 'Ano', text, flags=re.I)
        text = re.sub(r'^elong(?=\s+\w+\s+ang\b)', 'Ilang', text, flags=re.I)
        text = re.sub(r"(?i:^elong) ([a-z]+)'s (?=(?i:ang)\b)", r'Ilang \1s ', text)
        text = re.sub(r'^(Ano ang \w+) en (?=\w)', r'\1 ng ', text, flags=re.I)
        text = re.sub(r'^pakier\b', 'Paki', text, flags=re.I)
        text = re.sub(r'\b(sinabi|gusto|subukan) nai ([a-z]+)\b', r'\1 na i-\2', text, flags=re.I)
    text = re.sub(r'^(paki[ -])(check|open|read|send|review|show|find|save|list|explain|copy)ang(?=\s)', r'\1\2 ang', text, flags=re.I)
    if re.match(r'^paki[ -]', text, re.I):
        text = re.sub(r'\bsay (?=akin\b|atin\b|iyo\b|kanila\b)', 'sa ', text, flags=re.I)
        text = re.sub(r'\b(file|document|report|project|code|commit|notes) co(?=[.?!]?$)',
                      r'\1 ko', text, flags=re.I)
    return text


# Only ordinary Filipino vocabulary may replace an acoustically similar
# span. The second decoder never supplies a complete turn, action or number.
FILIPINO = frozenset("""
ako akin amin atin natin namin kayo tayo nila siya iyong para lang muna
paki paano bakit kailan saan anong kasama ngayon bukas kahapon mamaya
salamat magandang umaga hapon gabi tungkol dito doon meron pwede
sabihin sinabi mo ko ang yung kung dahil kasi tapos
""".split())


def confirm_taglish(text, evidence, protected=()):
    """Join or repair a short span when both audio decoders support its sounds."""
    from difflib import SequenceMatcher

    if not evidence or LITERAL.search(text) or len(text) > 512 or len(evidence) > 512:
        return text
    spans = list(re.finditer(r"[\w']+", text))
    source = [m[0].lower() for m in spans]
    target = re.findall(r"[\w']+", evidence.lower())
    if (not source or abs(len(source) - len(target)) > 3 or len(target) < 2
            or len(target) > 48 or target[:len(target)//2] == target[len(target)//2:]):
        return text
    blocked = PROTECTED.union(word for term in protected for word in term.lower().split())
    blocked = blocked.union({'no', 'never', 'hindi', 'wala', 'huwag', 'wag', 'ayaw'})
    mixed = any(w in {'sa', 'paki', 'ano', 'ang', 'yung', 'kung', 'hindi', 'tapos'} for w in source)

    def sounds(words):
        flat = ''.join(words).translate(str.maketrans('cdv', 'ktb'))
        return re.sub('[aeiou]', '', flat)

    for kind, a, b, c, d in reversed(SequenceMatcher(None, source, target, autojunk=False).get_opcodes()):
        if kind != 'replace' or max(b-a, d-c) > 2:
            continue
        old, new = source[a:b], target[c:d]
        if not set(new) <= FILIPINO or blocked.intersection(old + new):
            continue
        if not ((a and c and source[a-1] == target[c-1]) or
                (b < len(source) and d < len(target) and source[b] == target[d])):
            continue
        start, end = spans[a].start(), spans[b-1].end()
        if not re.fullmatch('[a-zA-Z]+(?: [a-zA-Z]+)?', text[start:end]):
            continue
        # Short, capitalized homophones can be names even in a mixed
        # sentence. Do not depend on a complete project vocabulary.
        if len(old) == 1 and text[start].isupper() and len(old[0]) <= 4:
            continue
        key = sounds(old)
        if len(key) < (2 if mixed else 4) or key != sounds(new):
            continue
        replacement = ' '.join(new)
        text = text[:start] + (replacement.capitalize() if not start else replacement) + text[end:]
    return text
