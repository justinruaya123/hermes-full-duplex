import unittest
from types import SimpleNamespace
from unittest.mock import patch

from fastapi import HTTPException

from dashboard import plugin_api as api


class Jobs(unittest.TestCase):
    def setUp(self):
        api.jobs.clear()
        self.request = api.Work(
            chat="chat-a",
            nonce="test-1",
            goal="Compare A and B",
            provider="openai-codex",
            model="test",
            dispatch="explicit",
        )
        self.service = SimpleNamespace()
        self.handle = SimpleNamespace(subagent_id="kid", capability="private")
        self.service.launch = lambda _: self.handle
        self.service.result = lambda _: SimpleNamespace(
            ready=False, terminal_state=SimpleNamespace(value="RUNNING")
        )
        self.parent = SimpleNamespace(close=lambda: None)
        mock = patch.object(api, "make_parent", return_value=(self.parent, self.service))
        self.build = mock.start()
        self.addCleanup(mock.stop)
        self.addCleanup(api.jobs.clear)

    def test_one_launch_only_and_no_capabilities_exposed(self):
        one = api.launch(self.request)
        self.assertEqual(one, api.launch(self.request))
        self.assertEqual(self.build.call_count, 1)
        self.assertNotIn("private", str(one))
        with self.assertRaises(HTTPException):
            api.launch(self.request.model_copy(update={"nonce": "new"}))

    def test_no_cross_chat_or_cross_profile_delivery(self):
        api.launch(self.request)
        for chat in ("wrong", "chat-a"):
            with (
                patch.object(api, "owner", return_value="other")
                if chat == "chat-a"
                else self.subTest(chat=chat)
            ):
                with self.assertRaises(HTTPException):
                    api.progress(api.Lookup(chat=chat, nonce="test-1"))

    def test_updates_ignore_private_thinking_and_result_is_stable(self):
        api.launch(self.request)
        relay = self.build.call_args.args[-1]
        relay("subagent.thinking", None, "private", subagent_id="kid")
        relay("subagent.text", None, "Finding: A costs ", subagent_id="kid")
        query = api.Lookup(chat="chat-a", nonce="test-1")
        self.assertFalse(api.progress(query)["finding"])
        relay("subagent.text", None, "less.\nThe rest", subagent_id="kid")
        self.assertEqual(api.progress(query)["finding"], "A costs less.")
        self.service.result = lambda _: SimpleNamespace(
            ready=True, terminal_state=SimpleNamespace(value="SUCCEEDED"), summary="Choose A."
        )
        result = api.progress(query)
        self.assertEqual(result["result"], "Choose A.")
        self.assertEqual(result, api.progress(query))

    def test_explicit_cancellation(self):
        api.launch(self.request)
        self.service.cancel = lambda handle, reason: SimpleNamespace(accepted=True)
        state = api.stop_work(api.Lookup(chat="chat-a", nonce="test-1"))
        self.assertEqual(state["state"], "stopping")

    def test_reject_missing_dispatch(self):
        with self.assertRaises(HTTPException):
            api.launch(self.request.model_copy(update={"dispatch": None}))
        self.build.assert_not_called()

    def test_long_result_is_kept_in_full(self):
        api.launch(self.request)
        full = "Detailed comparison. " * 1000
        self.service.result = lambda _: SimpleNamespace(
            ready=True, terminal_state=SimpleNamespace(value="SUCCEEDED"), summary=full
        )
        self.assertEqual(api.progress(self.request)["result"], full)

    def test_real_chat_receives_full_child_answer_once_without_polling(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from threading import Event

        from persistence.conversation.sessions import NewSession
        from persistence_assembly import open_persistence, profile_scope

        done = Event()
        self.service.wait = lambda handle: done.wait(4)
        full = "Finding: ready.\n" + "Detailed result. " * 1500
        with TemporaryDirectory() as folder, patch.object(api, "owner", return_value=Path(folder)):
            scope = profile_scope(home=Path(folder))
            with open_persistence(scope) as store:
                for chat in ("local-original", "local-other"):
                    store.sessions.create(NewSession(session_id=chat, source="local"))
            work = self.request.model_copy(update={"stored_chat": "local-original", "profile": "default"})
            api.launch(work)
            job = api.find_job(work)
            self.service.result = lambda _: SimpleNamespace(
                ready=True, terminal_state=SimpleNamespace(value="SUCCEEDED"), summary=full
            )
            done.set()
            job.watcher.join(5)
            with open_persistence(scope) as store:
                messages = store.messages.read_transcript("local-original")
                self.assertEqual([m.role for m in messages], ["user", "assistant"])
                self.assertEqual(messages[0].content, work.goal)
                self.assertTrue(messages[1].content.endswith(full))
                self.assertIn(work.model, messages[1].content)
                for _ in range(2):
                    self.assertTrue(api.progress(work)["saved"])
                self.assertEqual(len(store.messages.read_transcript("local-original")), 2)
                self.assertFalse(store.messages.read_transcript("local-other"))

    def test_unavailable_transcript_preserves_result_and_refuses_wrong_profile(self):
        work = self.request.model_copy(update={"stored_chat": "local-missing", "profile": "wrong"})
        with self.assertRaises(HTTPException):
            api.launch(work)
        self.build.assert_not_called()
        work.profile = "default"
        self.service.wait = lambda handle: None
        self.service.result = lambda _: SimpleNamespace(
            ready=True, terminal_state=SimpleNamespace(value="SUCCEEDED"), summary="Done"
        )
        data = api.launch(work)
        self.assertEqual(data["result"], "Done")
        self.assertFalse(data["saved"])

    def test_desktop_disconnect_does_not_close_the_stored_chat_to_delivery(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from persistence.conversation.sessions import NewSession
        from persistence_assembly import open_persistence, profile_scope

        with TemporaryDirectory() as folder:
            home = Path(folder)
            with open_persistence(profile_scope(home=home)) as store:
                store.sessions.create(NewSession(session_id="local-a", source="local"))
                store.sessions.end("local-a", reason="ws_orphan_reap")
            request = self.request.model_copy(update={"stored_chat": "local-a"})
            self.assertTrue(api.save_result(home, request, "Full answer."))
