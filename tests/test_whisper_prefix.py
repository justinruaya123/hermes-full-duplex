import unittest

from experiments.whisper_prefix import Prefix


class PrefixTests(unittest.TestCase):
    def test_stream_only_consumes_received_audio_and_resets_after_final(self):
        seen = []

        def decode(pcm):
            seen.append(pcm)
            return str(len(pcm))

        stream = Prefix(decode)
        first = bytes(25600)
        self.assertEqual(stream.feed(first, False), '25600')
        self.assertEqual(stream.feed(bytes(5120), False), '25600')
        self.assertEqual(stream.feed(bytes(10240), False), '25600')
        self.assertEqual(stream.feed(bytes(15360), False), '56320')
        self.assertEqual(stream.feed(bytes(640), True), '56960')
        self.assertEqual([len(p) for p in seen], [25600, 56320, 56960])
        self.assertEqual(stream.feed(bytes(2048), True), '2048')

    def test_reset_drops_pending_speech_and_overflow_never_truncates(self):
        stream = Prefix(lambda pcm: str(len(pcm)))
        self.assertEqual(stream.feed(bytes(2048), False), '')
        self.assertIsNone(stream.feed(b'', False))
        self.assertEqual(stream.feed(bytes(1024), True), '1024')
        with self.assertRaises(ValueError):
            stream.feed(bytes(8*32000+2), True)
