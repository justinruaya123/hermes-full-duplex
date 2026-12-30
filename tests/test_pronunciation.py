import unittest

from dashboard import pronunciation as sound


class PronunciationTests(unittest.TestCase):
    def setUp(self):
        pairs = {'choi': 'choy', 'beats': 'beets', 'cash': 'cache',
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
