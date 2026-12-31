import asyncio
import unittest
from unittest.mock import AsyncMock, patch

from dashboard import plugin_api as api, realtime as live


class DraftTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.draft = live.EarlyReply()
        self.voice = live.HeartVoice()
        self.pause = dict(verified=True, provisional="How many days?")
        self.prefs = dict(model="Qwen", provider="test", messages=[])

    def offer(self, **changes):
        self.draft.offer(self.pause | changes, self.prefs, self.voice, None)

    def question(self, text="How many days?", **changes):
        return api.Question(**(self.prefs | dict(native=True, messages=[dict(role="user", content=text)]) | changes))

    async def test_verify_then_commit_then_publish_once(self):
        with patch.object(live, 'phrase_reply', new_callable=AsyncMock, return_value={'text': 'Seven.'}) as run:
            for change in [dict(verified=False), dict(provisional=None), dict(provisional="Stop.")]:
                self.offer(**change)
            await asyncio.sleep(0)
            run.assert_not_called()
            self.offer()
            self.offer()
            await asyncio.sleep(0)
            run.assert_awaited_once()
            self.assertTrue(run.call_args.kwargs["private"])
            self.draft.commit("How many days?")
            result = await self.draft.answer(self.question(), self.voice, None)
            self.assertEqual(result['text'], 'Seven.')
            run.assert_awaited_once()
            await self.draft.answer(self.question(), self.voice, None)
            self.assertEqual(run.await_count, 2)

    async def test_changed_context_resumption_and_rejection_discard(self):
        for case in ('context', 'resume', 'reject', 'revision', 'uncommitted'):
            self.setUp()
            with patch.object(live, 'phrase_reply', new_callable=AsyncMock, side_effect=[
                    {'text': 'Old'}, {'text': 'New'}]):
                self.offer()
                await asyncio.sleep(0)
                if case == 'resume':
                    self.offer(provisional=None)
                if case != 'uncommitted':
                    self.draft.commit('' if case == 'reject' else 'How many days?')
                question = self.question(model='Other') if case == 'context' else self.question(
                    'How many days in May?' if case == 'revision' else 'How many days?')
                self.assertEqual(await self.draft.answer(question, self.voice, None), {'text': 'New'}, case)

    async def test_private_audio_cannot_populate_call_cache(self):
        def talk(question, prepare, resolve):
            prepare('Hello.')
            return {'text': 'Hello.'}
        with patch.object(api, 'talk', talk), patch.object(self.voice, 'render', AsyncMock(return_value='wav')):
            reply = await live.phrase_reply(self.question(), self.voice, None, private=lambda: True)
            self.assertEqual(reply['lead']['audio'], 'wav')
            self.assertFalse(self.voice.clips)


    async def test_abandoned_draft_cannot_render_even_when_provider_finishes(self):
        import threading
        started, release = threading.Event(), threading.Event()

        def talk(question, prepare, resolve):
            started.set()
            release.wait(timeout=2)
            prepare('Old answer.')
            return {'text': 'Old answer.'}

        with patch.object(api, 'talk', talk), patch.object(self.voice, 'render', AsyncMock()) as render:
            self.offer()
            try:
                self.assertTrue(await asyncio.to_thread(started.wait, 1))
                self.draft.begin()
            finally:
                release.set()
            await self.draft.task
            render.assert_not_awaited()

    async def test_provisional_failure_falls_back_only_on_confirmed_request(self):
        with patch.object(live, 'phrase_reply', new_callable=AsyncMock, side_effect=[
                RuntimeError('provider busy'), {'text': 'Confirmed'}]) as run:
            self.offer()
            await asyncio.sleep(0)
            self.draft.commit("How many days?")
            self.assertEqual(run.await_count, 1)
            self.assertEqual(await self.draft.answer(self.question(), self.voice, None), {'text': 'Confirmed'})
            self.assertEqual(run.await_count, 2)

    async def test_two_attempt_budget_resets_only_on_new_turn(self):
        with patch.object(live, 'phrase_reply', new_callable=AsyncMock) as run:
            for _ in range(4):
                self.offer()
                await asyncio.sleep(0)
                self.offer(provisional=None)
            self.assertEqual(run.await_count, 2)
            self.draft.begin()
            self.offer()
            await asyncio.sleep(0)
            self.assertEqual(run.await_count, 3)


class TaglishTests(unittest.TestCase):
    def test_keep_the_floor_after_filipino_connectors(self):
        detector = api.TurnDetector(None)
        detector.complete = True
        detector.confidence = .99
        for fragment in ("Please check kung", "Can you explain ang", "We need this para sa",
                         "Try it again tapos", "Check the file ng"):
            self.assertEqual(detector.deadline(fragment), 40, fragment)
        self.assertEqual(detector.deadline("Please play the song"), 10)

    def test_taglish_is_explicit(self):
        self.assertFalse(api.Start(asr='nemotron').taglish)
        self.assertTrue(api.Start(asr='nemotron', taglish=True).taglish)

class SnapshotTests(unittest.TestCase):
    def test_preview_isolates_mutable_caches_and_decoder(self):
        from types import SimpleNamespace as Box
        from dashboard.nemotron_worker import preview
        layer = Box(attention=Box(buffer=[1]), convolution=Box(buffer=[2]))
        class Session:
            def finalize(self):
                self.tokens.append(5)
                self.encoder.layers[0].attention.buffer[0] = 9
                self.encoder.mel_history.buffer[0] = 4
                self.mel.finalized = True
                self.model.tokens.append(6)

            def result(self):
                return Box(text=str(self.tokens))
        s = Session()
        s.tokens, s.frame_indices = [1], []
        s.encoder = Box(layers=[layer], mel_history=Box(buffer=[3]))
        s.mel = Box(finalized=False)
        s.model = Box(tokens=s.tokens)
        self.assertEqual(preview(s), '[1, 5, 6]')
        self.assertEqual(s.tokens, [1])
        self.assertEqual(layer.attention.buffer, [1])
        self.assertEqual(s.encoder.mel_history.buffer, [3])
        self.assertFalse(s.mel.finalized)

class TaglishSpellingTests(unittest.TestCase):
    def test_anchored_mixed_utterances(self):
        from dashboard.pronunciation import taglish

        for raw, expected in [
            ('Anno ang status?', 'Ano ang status?'),
            ('Elong pages ang document?', 'Ilang pages ang document?'),
            ('Pakier read ang notes.', 'Paki read ang notes.'),
            ('Paki sendang email.', 'Paki send ang email.'),
            ('Paki check ang file co.', 'Paki check ang file ko.'),
            ('Yung report lang muna.', 'Yung report lang muna.'),
            ('Hindi ko sinabi nai cancel ang task.', 'Hindi ko sinabi na i-cancel ang task.'),
        ]:
            self.assertEqual(taglish(raw), expected)
            self.assertEqual(taglish(expected), expected)

    def test_protect_plain_english_names_literals_and_numbers(self):
        from dashboard.pronunciation import taglish

        for line in ('That is Anno 1800.', 'Elong is my name.', 'I know the meaning of that.',
                     'I work at Smith and Co.', 'Paki explain the song.', 'Ang Lee and Yang.',
                     'Stop.', 'Do not cancel task 21.', 'Please type "Anno ang".', 'Paki sendang.py', 'Paki Mustang parts.'):
            self.assertEqual(taglish(line), line)


class MixedPauseTests(unittest.TestCase):
    def test_taglish_waits_for_the_delayed_connector_without_changing_words(self):
        detector = api.TurnDetector(None)
        detector.complete = True
        detector.confidence = .95
        self.assertEqual(detector.deadline('I need to finish this'), 10)
        detector.taglish = True
        for fragment in ['I want to finish this', 'Let me see those', 'I need to finish this Kashi.',
                         'Can you check Kong?', 'Show me Yang']:
            self.assertGreaterEqual(detector.deadline(fragment), 21, fragment)
        self.assertEqual(detector.deadline('I need to finish this today'), 10)
