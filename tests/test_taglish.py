import asyncio
import unittest
from unittest.mock import AsyncMock, Mock, patch

from dashboard import plugin_api as api, pronunciation


class SpellingTests(unittest.TestCase):
    def test_mixed_spelling_needs_local_grammar_and_respects_literals(self):
        for phrase, fixed in [
            ('Pacy review ang notes co.', 'Paki review ang notes ko.'),
            ('Paki check ang cost say project natin.', 'Paki check ang cost sa project natin.'),
            ('Hindi paredi ang backup.', 'Hindi pa ready ang backup.'),
            ('Ano ang status and report Naden?', 'Ano ang status ng report natin?'),
            ('Paki review ang quote say project natin.', None),
            ('Pacy and company.', None), ('Hindi Paredi ang name.', None),
            ('Paki say project twice.', None), ('Ano ang title and author?', None),
        ]:
            with self.subTest(phrase=phrase):
                self.assertEqual(pronunciation.taglish(phrase), fixed or phrase)
        self.assertEqual(pronunciation.taglish('Ano ang title and report Naden?', ['Naden']),
                         'Ano ang title and report Naden?')

    def test_salient_span_needs_acoustic_agreement_and_neighbor(self):
        repair = pronunciation.confirm_taglish
        text = 'What does Salem ot mean?'
        self.assertEqual(repair(text, 'What does salamat mean?'), 'What does salamat mean?')
        self.assertEqual(repair(text, 'Salamat.'), text)
        self.assertEqual(repair(text, 'What does salamat mean?', ['Salem']), text)
        self.assertEqual(repair('Check sa project Naden.', 'Check sa project natin.'), 'Check sa project natin.')
        self.assertEqual(repair('Paki show Moang file.', 'Paki show mo ang file.'), 'Paki show mo ang file.')

    def test_do_not_rewrite_terms_or_short_name_homophones_in_mixed_speech(self):
        for source, evidence, terms in [
            ('Paki show Hong Kong.', 'Paki show Hong kung.', []),
            ('Paki ask Yang.', 'Paki ask yung.', []),
            ('Check sa project Naden.', 'Check sa project natin.', ['Project Naden']),
            ('Paki open project Naden.', 'Paki open project natin.', ['Naden']),
            ('Paki check the password Salem ot.', 'Paki check the password salamat.', []),
        ]:
            with self.subTest(source=source):
                self.assertEqual(pronunciation.confirm_taglish(source, evidence, terms), source)

    def test_protect_names_literals_commands_and_numbers(self):
        for transcript, other in [
            ('I live in Hong Kong.', 'I live in Hong kung.'),
            ('Do not delete 12 files.', 'Delete 2 files.'),
            ('Tell me about Yang.', 'Tell me about yung.'),
            ('Paki open the file.', 'Paki delete the file.'),
            ('Type "Salem ot" here.', 'Type salamat here.'),
            ('What is Salem ot?', 'What is salamat? What is salamat?'),
            ('Spell Salem ot.', 'Spell salamat.'),
            ('What does Salem ot mean?', 'What does sabihin mean?'),
            ('Tell me about this.', 'Tell me about salamat.'),
        ]:
            self.assertEqual(pronunciation.confirm_taglish(transcript, other), transcript)

    def test_spelling_respects_filipino_count_and_possession(self):
        self.assertEqual(pronunciation.taglish("Elong day's ang trip?"), "Ilang days ang trip?")
        self.assertEqual(pronunciation.taglish('Ano ang price en rice?'), 'Ano ang price ng rice?')
        self.assertEqual(pronunciation.taglish('Paki check ang summary say akin.'), 'Paki check ang summary sa akin.')
        self.assertEqual(pronunciation.taglish('I say akin to this.'), 'I say akin to this.')
        self.assertEqual(pronunciation.taglish("Elong John's ang project."), "Elong John's ang project.")


class AcousticTests(unittest.IsolatedAsyncioTestCase):
    async def test_pending_and_resumed_checks_do_not_revise_the_final(self):
        stream = api.Nemotron()
        check = api.TaglishCheck('unused', [])
        stream.check = check
        check.task = asyncio.create_task(asyncio.sleep(10))
        stream.started = True
        stream.decode = AsyncMock(return_value='What is Salem ot?')
        final = await asyncio.wait_for(stream.feed(bytes(128), True), .2)
        self.assertEqual(final, 'What is Salem ot?')
        await stream.close()
        self.assertIsNone(check.task)

    async def test_final_can_use_ready_evidence_only_from_this_pause(self):
        for resumed in (False, True):
            stream = api.Nemotron()
            stream.started = True
            stream.check = api.TaglishCheck('unused', [])
            stream.decode = AsyncMock(return_value='What is Salem ot?')
            stream.check.task = asyncio.create_task(asyncio.sleep(0, result='What is salamat?'))
            await stream.check.task
            if resumed:
                stream.check.update(Mock(quiet=0, resuming=True), bytes(2048))
            text = await stream.feed(bytes(128), True)
            self.assertEqual(text, 'What is Salem ot?' if resumed else 'What is salamat?')
            await stream.close()

    async def test_resumed_speech_inside_last_packet_invalidates_old_evidence(self):
        check = api.TaglishCheck('unused', [])
        check.task = asyncio.create_task(asyncio.sleep(0, result='What is salamat?'))
        await check.task
        last = (1000).to_bytes(2, 'little') * 1024 + bytes(2048)
        self.assertEqual(check.apply('What is Salem ot?', last), 'What is Salem ot?')

    async def test_pause_work_is_bounded_and_never_queues_behind_whisper(self):
        check = api.TaglishCheck('unused', [])
        check.recognize = Mock(return_value='Ano ang status?')
        paused = Mock(quiet=1, resuming=False, audio=bytes(24000))
        for n in range(4):
            check.update(paused, bytes(1024))
            if check.task:
                await check.task
            check.update(Mock(quiet=0, resuming=True), bytes(1024))
        self.assertEqual(check.recognize.call_count, 2)
        with api.Whisper.lock:
            other = api.TaglishCheck('unused', [])
            self.assertEqual(await asyncio.wait_for(
                asyncio.to_thread(other.recognize, bytes(24000)), 1), '')

    async def test_no_retry_or_remote_fallback_for_missing_local_weights(self):
        with patch.object(api, 'cached_model', return_value=None):
            with self.assertRaises(api.HTTPException):
                await api.TaglishCheck.open([])
