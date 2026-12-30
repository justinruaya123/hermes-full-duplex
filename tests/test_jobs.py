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
            confirmed=True,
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

    def test_reject_unconfirmed(self):
        with self.assertRaises(HTTPException):
            api.launch(self.request.model_copy(update={"confirmed": False}))
        self.build.assert_not_called()

    def test_long_result_is_kept_in_full(self):
        api.launch(self.request)
        full = "Detailed comparison. " * 1000
        self.service.result = lambda _: SimpleNamespace(
            ready=True, terminal_state=SimpleNamespace(value="SUCCEEDED"), summary=full
        )
        self.assertEqual(api.progress(self.request)["result"], full)
