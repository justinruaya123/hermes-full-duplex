from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from fastapi import HTTPException
from persistence.conversation.messages import TranscriptRead
from persistence.conversation.sessions import NewSession
from persistence_assembly import open_persistence, profile_scope

from dashboard import plugin_api as api


class ExchangeTests(TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        home = Path(folder.name)
        self.enterContext(patch.object(api, "owner", return_value=home))
        self.store = self.enterContext(open_persistence(profile_scope(home=home)))
        self.store.sessions.create(NewSession(session_id="a", source="local"))
        self.store.sessions.create(NewSession(session_id="b", source="local"))
        self.request = api.Exchange(profile="default", chat="a", nonce="unit-test-01",
                                    words="Why?", answer="The Earth orbits the Sun.")

    def rows(self, chat="a"):
        return self.store.messages.read_transcript(chat, TranscriptRead(latest=True, limit=10))

    def test_interrupted_pair_is_idempotent_and_keeps_full_answer(self):
        self.request.interrupted = True
        self.request.boundary = 9
        first = api.save_exchange(self.request)
        again = api.save_exchange(self.request)
        self.assertEqual(first["row"], again["row"])
        user, answer = self.rows()
        self.assertEqual((user.role, user.content), ("user", "Why?"))
        self.assertEqual(answer.role, "assistant")
        self.assertIn("The Earth orbits the Sun.", answer.content)
        self.assertEqual(answer.content, self.request.answer)
        self.assertIn("The Earth", answer.content)
        self.assertFalse(self.rows("b"))

    def test_wrong_profile_and_missing_chat_refuse(self):
        for change in (dict(chat="c"), dict(profile="other")):
            with self.assertRaises(HTTPException):
                api.save_exchange(self.request.model_copy(update=change))
        self.assertFalse(self.rows())

    def test_busy_parent_is_never_overwritten(self):
        self.assertTrue(self.store.coordination.try_acquire_turn_lease(session_id="a",holder="test"))
        self.assertEqual(api.save_exchange(self.request), {"busy": True})
        self.assertFalse(self.rows())
        self.store.coordination.release_turn_lease(session_id="a",holder="test")
        self.assertGreater(api.save_exchange(self.request)["row"], 0)
        self.assertEqual(self.rows()[1].content, self.request.answer)
