import unittest
from types import SimpleNamespace as NS

from dashboard import plugin_api as api


def event(content=None, reason=None):
    return NS(choices=[NS(delta=NS(content=content), finish_reason=reason)])


class PhraseStreamTests(unittest.TestCase):
    def test_prefetch_precedes_second_sentence_and_stays_inside_say(self):
        seen = []

        def tokens():
            yield event('{"say":"The Moon reflects ')
            yield event('sunlight. As')
            self.assertEqual(seen, ["The Moon reflects sunlight."])
            yield event(' it moves, our view changes."}')
            yield event(reason="stop")

        text = api.stream_spoken(tokens(), "", seen.append)
        self.assertEqual(text, "The Moon reflects sunlight. As it moves, our view changes.")

    def test_pauses_do_not_split_numbers_initials_or_short_commas(self):
        seen = []
        line = "Yes, Dr. Cruz paid 3.14 dollars for 1,000 seeds, then left."
        events = [event(c) for c in '{"say":"' + line + '"}'] + [event(reason="stop")]
        self.assertEqual(api.stream_spoken(events, "", seen.append), line)
        self.assertEqual(seen, [line.split(", then")[0] + ","])

    def test_markers_drafts_and_truncated_payloads_cannot_be_played(self):
        for value in ['{"say":"I should respond naturally. Hello."}', '{"say":"Ok.","notes":"raw"}',
                      '{"say":"Here is a fact. More text', '{"say":"<think>secret</think>"}']:
            with self.subTest(value=value), self.assertRaises(ValueError):
                api.stream_spoken([event(value), event(reason="stop")], "", lambda _: None)
        with self.assertRaises(ValueError):
            api.stream_spoken([event('{"say":"Hello."}'), event(reason="length")], "", lambda _: None)
        self.assertEqual(api.stream_spoken([event('{"say":"[[CHAT]]"}'), event(reason="stop")],
                                           "", self.fail), "[[CHAT]]")

    def test_short_answer_can_render_privately_before_the_stop_packet(self):
        seen = []

        def tokens():
            yield event('{"say":"Seven')
            self.assertEqual(seen, [])
            yield event(' days."}')
            self.assertEqual(seen, ["Seven days."])
            yield event(reason="stop")

        self.assertEqual(api.stream_spoken(tokens(), "", seen.append), "Seven days.")
        self.assertEqual(seen, ["Seven days."])

    def test_short_opening_sentence_is_ready_while_the_explanation_streams(self):
        seen = []
        events = [event('{"say":"It floats. The'), event(' ice is less dense."}'), event(reason="stop")]
        self.assertEqual(api.stream_spoken(events, "", seen.append), "It floats. The ice is less dense.")
        self.assertEqual(seen, ["It floats."])
