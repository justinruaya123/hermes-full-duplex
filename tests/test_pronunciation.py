import unittest

from dashboard import pronunciation as sound


class PronunciationTests(unittest.TestCase):
    def setUp(self):
        pairs = {'choi': 'choy', 'kash': 'cache', 'beats': 'beets', 'cash': 'cache',
                 'her': 'her', 'meze': 'mes', 'wun': 'one', 'rite': 'right',
                 'write': 'right', 're': 'ree', 'stop': 'stahp'}
        self.phones = lambda word: tuple(pairs.get(word, word).replace('choi', 'choy'))

    def fix(self, line, *terms):
        return sound.Spellings(terms, self.phones).correct(line)

    def test_local_anchor_or_distinct_split_is_required(self):
        terms = ['Bok', 'Choy', 'Radishes', 'Beets', 'Redis', 'Cache', 'Hermes']
        self.assertEqual(self.fix('Replace Bok Choi.', *terms), 'Replace Bok Choy.')
        self.assertEqual(self.fix('Swap beats and Radishes.', *terms), 'Swap Beets and Radishes.')
        self.assertEqual(self.fix('Check Redis cash.', *terms), 'Check Redis Cache.')
        self.assertEqual(self.fix('Open her meze.', *terms), 'Open Hermes.')
        for raw in ['The cash price.', 'Count the beats.', 'Check Bok. Choi?',
                    'Swap beats and Radishes.', 'Open her meze.']:
            self.assertEqual(self.fix(raw), raw)
        self.assertEqual(self.fix('Check Bok. Choi?', *terms), 'Check Bok. Choi?')
        self.assertEqual(self.fix('Count the beats.', *terms), 'Count the beats.')

    def test_ambiguity_commands_numbers_and_addresses_stay_literal(self):
        for raw in ['Use Bok rite.', 'Bok wun.', 'Bok stop.', 'Do not edit Bok.',
                    'Bok https://choi.io', 'Bok me@choi.io', 'Bok /tmp/choi', 'Bok `choi`',
                    'Bok --choi', 'Bok Choi2.', 'Bok #choi', 'Bok 3.14.']:
            self.assertEqual(self.fix(raw, 'Bok', 'Choy', 'Right', 'Write', 'One', 'Stahp'), raw)

    def test_optional_local_english_pronunciations(self):
        phones = sound.load_english()
        if not phones:
            self.skipTest('eSpeak NG unavailable')
        correct = sound.Spellings(['Bok','Choy','Beets','Radishes','Carrot','Broccoli'], phones).correct
        self.assertEqual(correct('Bok Choi, beats and radishes.'), 'Bok Choy, Beets and radishes.')
        self.assertEqual(correct('Try broccoli and caret.'), 'Try broccoli and Carrot.')

    def test_joined_names_need_corroboration_and_never_change_the_topic_by_themselves(self):
        terms = ["Bok", "Choy", "Broccoli", "Beets", "Radishes"]
        self.assertEqual(self.fix("Bokchoi and broccoli.", *terms), "Bok Choy and broccoli.")
        self.assertEqual(self.fix("Bokchoi is ready.", *terms), "Bokchoi is ready.")
        self.assertEqual(self.fix("Bokchoi and broccoli.", *terms, "Bokchoi"), "Bokchoi and broccoli.")

    def test_corroborated_boundary_errors_and_acronyms(self):
        terms = ('Redis', 'Cache', 'Bok', 'Choy', 'MLX', 'ASR', 'Freefall')
        for raw, fixed in [
            ('Try redisc cache.', 'Try Redis Cache.'),
            ('Compare Redis cash and bak choi.', 'Compare Redis Cache and Bok Choy.'),
            ('M L X and A S R.', 'MLX and ASR.'),
            ('Use free fall.', 'Use Freefall.'),
        ]:
            self.assertEqual(self.fix(raw, *terms), fixed)
        for raw in ('Count the beats.', 'Redisc prices.', 'The cash register.', 'Bak to school.',
                    'The word is spelled Choi.', 'A S R token = ABC', 'Stop.', 'Never write here.'):
            self.assertEqual(self.fix(raw, *terms), raw)
        self.assertEqual(self.fix('Try redisc cache.', *terms, 'Redisc'), 'Try redisc cache.')
        self.assertEqual(self.fix('Try bak choi.', *terms, 'Bek'), 'Try bak choi.')

    def test_context_cannot_create_or_remove_a_control_phrase(self):
        sounds = {'scrawl': 'scroll', 'dawn': 'down', 'tusk': 'task', 'talkin': 'talking'}
        phones = lambda word: tuple(sounds.get(word, word))
        fix = sound.Spellings(['Scroll', 'Down', 'Task', 'Talking', 'Tusk'], phones)
        for raw in ['scroll down', 'scrawl down', 'stop talking', 'update task, test']:
            self.assertEqual(fix.correct(raw, canonical=True), raw)

    def test_confirmed_pairs_can_repair_a_fused_name_without_other_topic(self):
        terms = ['Redis', 'Cache', 'Bok', 'Choy']
        fix = sound.Spellings(terms, self.phones, ['Redis Cache', 'Bok Choy']).correct
        self.assertEqual(fix('Try rediscash.'), 'Try Redis Cache.')
        self.assertEqual(fix('Use bokchoi!'), 'Use Bok Choy!')
        for raw in ('Cash price.', 'Bok cash.', 'Bok. Cash.', 'rediscash.io',
                    'Stop.', 'Spelling is rediscash.', 'A /rediscash file.'):
            self.assertEqual(fix(raw), raw)
        self.assertEqual(self.fix('Try rediscash.', *terms), 'Try rediscash.')
        self.assertEqual(sound.Spellings(terms + ['Kash'], self.phones,
                         ['Redis Cache']).correct('rediscash'), 'rediscash')

    def test_confirmed_pair_accepts_voicing_error_only_with_its_other_word(self):
        terms = ['Bok', 'Choy', 'Cache']
        fix = sound.Spellings(terms, self.phones, ['Bok Choy']).correct
        self.assertEqual(fix('Add bog choi.'), 'Add Bok Choy.')
        for raw in ['The bog.', 'Bog. Choi.', 'Bog house.', 'Bogs choi.', 'Stop task.']:
            self.assertEqual(fix(raw), raw)

    def test_rank_long_names_only_with_independent_context_and_unique_sound(self):
        phones = sound.load_english()
        if not phones:
            self.skipTest('eSpeak NG unavailable')
        terms = ['Freefall', 'Hermes', 'Parakeet']
        correct = sound.Spellings(terms, phones).correct
        self.assertEqual(correct('Use Freefall with Hermes and paragate.'),
                         'Use Freefall with Hermes and Parakeet.')
        for line in ('Paragate.', 'Hermes. Paragate?', 'Hermes and paragate.io',
                     'Hermes and the parade.', 'Stop task.', 'The cash price.'):
            self.assertEqual(correct(line), line)
        line = 'Hermes and Paragate.'
        self.assertEqual(sound.Spellings(terms[:-1], phones).correct(line), line)
        near = {'parakeet': 'parakit', 'parakate': 'parakat', 'paragate': 'paraget'}
        amb = sound.Spellings(terms + ['Parakate'], lambda w: tuple(near.get(w, w)))
        self.assertEqual(amb.correct(line), line)

    def test_consonant_across_a_confirmed_pair_requires_matching_boundary(self):
        phones = sound.load_english()
        if not phones:
            self.skipTest('eSpeak NG unavailable')
        fix = sound.Spellings(['Redis', 'Cache'], phones, ['Redis Cache']).correct
        self.assertEqual(fix('Try redisk cache.'), 'Try Redis Cache.')
        for text in ('Redisk.', 'Redisk. Cache.', 'Redisk prices.', 'Redisk charge.'):
            self.assertEqual(fix(text), text)

    def test_personal_corrections_require_a_close_sound_and_independent_anchor(self):
        phones = sound.load_english()
        if not phones:
            self.skipTest('eSpeak NG unavailable')
        terms = ['Hermes', 'Parakeet', 'Kokoro']
        fix = sound.Spellings(terms, phones, corrections=[('Paragate', 'Parakeet')]).correct
        self.assertEqual(fix('Hermes and Peregate.'), 'Hermes and Parakeet.')
        for text in ('Peregate.', 'Hermes. Peregate.', 'Hermes and Peregrine.',
                     'Hermes and Peregate.io', 'Stop task.', 'I meant Peregate, not Parakeet.'):
            self.assertEqual(fix(text), text)
        self.assertEqual(fix('I meant Parakeet, not Paragate.'), 'I meant Parakeet, not Paragate.')
        raw = 'Hermes and Peregate.'
        for corrections in ([], [('Peregate', 'Kokoro')],
                            [('Paragate', 'Parakeet'), ('Peregate', 'Kokoro')]):
            self.assertEqual(sound.Spellings(terms, phones, corrections=corrections).correct(raw), raw)
        self.assertEqual(sound.Spellings(terms + ['Peregate'], phones,
                         corrections=[('Paragate', 'Parakeet')]).correct(raw), raw)

    def test_personal_pattern_transfers_vowel_variants_without_relaxing_other_names(self):
        phones = sound.load_english()
        if not phones:
            self.skipTest('eSpeak NG unavailable')
        for target, taught, variant in [('Nemotron', 'Nemotran', 'Nomitran'),
                                        ('TensorFlow', 'Tensorflaw', 'Tansorflow'),
                                        ('Dockerfile', 'Dackerfile', 'Deckerfile')]:
            with self.subTest(target=target):
                fix = sound.Spellings(['Hermes', target], phones, corrections=[(taught, target)]).correct
                self.assertEqual(fix(f'Hermes and {variant}.'), f'Hermes and {target}.')
                self.assertEqual(fix(f'{variant}.'), f'{variant}.')
                self.assertEqual(fix(f'Hermes and {variant}.io'), f'Hermes and {variant}.io')

class ApplicationContext(unittest.TestCase):
    def test_clipped_final_stop_requires_an_exact_unique_phrase(self):
        sounds = {"float": "flot", "flow": "flo", "flowed": "flod", "flat": "flat"}
        phones = lambda w: tuple(sounds.get(w, w))
        names = ["Ice", "Float"]
        fix = sound.Spellings(names, phones, ["Ice Float"]).correct
        self.assertEqual(fix("Show Ice flow."), "Show Ice Float.")
        self.assertEqual(fix("Show ice flow."), "Show Ice Float.")
        for raw in ("Show flow.", "Ice. Flow.", "Ice flat.", "Ice flow.io",
                    "Keep Ice flow verbatim.", "Ice stop.", 'Read "Ice flow".'):
            self.assertEqual(fix(raw), raw)
        for terms, phrases in [(names, []), (names + ["Flow"], ["Ice Float"]),
                               (names + ["Flowed"], ["Ice Float", "Ice Flowed"])]:
            self.assertEqual(sound.Spellings(terms, phones, phrases).correct("Ice flow."), "Ice flow.")

    def test_unique_former_word_needs_the_exact_second_word(self):
        phones = sound.load_english()
        if not phones:
            self.skipTest("eSpeak NG unavailable")
        names = ["Brave", "Browser"]
        fix = sound.Spellings(names, phones, ["Brave Browser"]).correct
        for heard in ("brief", "braid"):
            self.assertEqual(fix(f"Switch to {heard} browser."), "Switch to Brave Browser.")
        for heard in ("Keep it brief.", "A brief summary.", "Brief. Browser.", "Open brief.",
                      "The word is spelled brief browser.", "Stop task.", "Change the browser."):
            self.assertEqual(fix(heard), heard)
        ambiguous = sound.Spellings(names+["Breed"], phones, ["Brave Browser", "Breed Browser"])
        self.assertEqual(ambiguous.correct("Brief browser."), "Brief browser.")
