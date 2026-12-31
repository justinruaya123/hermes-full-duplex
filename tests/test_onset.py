import unittest
from types import SimpleNamespace
from unittest.mock import Mock

from dashboard import nemotron_worker as worker


class OnsetTests(unittest.TestCase):
    def test_decoder_aligns_only_quiet_lead_in_without_moving_voiced_samples(self):
        speech = b'\0\x12' * 8192
        for blocks in (5, 6, 7, 8, 9, 10):
            self.assertEqual(worker.align_onset(bytes(blocks * 1024) + speech),
                             bytes((263 if blocks < 10 else 260) * 32) + speech)
            # Nonzero room tone stays on the original alignment path.
            room = b'\1\0' * (blocks * 512) + speech
            self.assertTrue(worker.align_onset(room).endswith(room))
        for raw in (speech, bytes(20480), bytes(1024) + speech,
                    b'\x35\0' * 5120 + speech, bytes(2048)):
            self.assertEqual(worker.align_onset(raw), raw)

    def test_unchanged_tokens_skip_render_and_final_flush_can_add_a_word(self):
        session = SimpleNamespace(feed=Mock(side_effect=[(7,), (), ()]),
                                  finalize=Mock(return_value=(9,)),
                                  result=Mock(side_effect=[SimpleNamespace(text='Hello'),
                                                           SimpleNamespace(text='Hello there')]))
        text = worker.advance(session, bytes(1024), False, '')
        self.assertEqual(text, 'Hello')
        self.assertEqual(worker.advance(session, bytes(1024), False, text), 'Hello')
        self.assertEqual(session.result.call_count, 1)
        self.assertEqual(worker.advance(session, bytes(1024), True, text), 'Hello there')
        self.assertEqual(session.result.call_count, 2)
        session.finalize.assert_called_once()

    def test_long_replay_catches_a_partial_mismatch_even_if_both_finals_agree(self):
        from experiments.stream_profile import compare

        class Session:
            def feed(self, samples):
                return ()

            def result(self):
                return SimpleNamespace(text='changed without new tokens')

            def finalize(self):
                pass

        with self.assertRaisesRegex(ValueError, 'partial'):
            list(compare(Session, bytes(5120), blocks=1))

    def test_decoder_normalizes_only_surplus_digital_silence_on_packet_grid(self):
        speech = b'\0\x12' * 8192
        canonical = bytes(260 * 32) + speech  # 260 ms, no second trim.
        for extra in (1280, 2560, 3840):
            raw = bytes(10240 + extra) + speech
            self.assertEqual(worker.align_onset(raw), canonical)
            noisy = b'\1\0' + raw[2:]
            self.assertEqual(worker.align_onset(noisy), noisy)


class ReplayTests(unittest.IsolatedAsyncioTestCase):
    async def test_phase_replay_counts_received_audio_and_flushes_once(self):
        from unittest.mock import AsyncMock
        from experiments.turn_alignment import first_text
        engine = SimpleNamespace(decode=AsyncMock(side_effect=['', 'hey', 'hey', 'hello']))
        data = bytes(range(256)) * 111
        # The first 40 ms were already queued before the clip began.
        self.assertEqual(await first_text(engine, data, 40), (840, 'hello'))
        calls = engine.decode.await_args_list
        self.assertEqual(b''.join(c.args[0] for c in calls), data)
        self.assertEqual([c.args[1] for c in calls], [False, False, False, True])
