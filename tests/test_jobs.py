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

    def steer_request(self, **changes):
        data = dict(chat="chat-a", nonce="test-1", child="kid", revision=0,
                    text="Use total costs.", confirmed=True)
        return api.Guidance(**(data | changes))

    def test_queue_once_without_claiming_application(self):
        api.launch(self.request)
        calls = []
        self.service.steer = lambda handle, text: calls.append(text) or True
        request = self.steer_request()
        result = api.steer(request)
        self.assertEqual(result["guidance"], "queued")
        self.assertEqual(result["revision"], 1)
        with self.assertRaises(HTTPException):
            api.steer(request)
        self.assertEqual(calls, ["Use total costs."])
        self.service.result = lambda _: SimpleNamespace(
            ready=True, terminal_state=SimpleNamespace(value="SUCCEEDED"), summary="Old"
        )
        self.assertEqual(api.progress(request)["guidance"], "unconfirmed")

    def test_no_steering_wrong_child_revision_or_missing_confirmation(self):
        api.launch(self.request)
        self.service.steer = lambda *_: self.fail("must not steer")
        for change in ({"child": "other"}, {"confirmed": False}, {"revision": 1},
                       {"nonce": "old"}, {"chat": "other"}, {"text": " "}):
            with self.assertRaises(HTTPException):
                api.steer(self.steer_request(**change))

    def test_closed_steering_window_is_reported(self):
        api.launch(self.request)
        self.service.steer = lambda *_: False
        result = api.steer(self.steer_request())
        self.assertEqual(result["guidance"], "missed")
        self.assertEqual(result["state"], "running")

    def test_lost_steering_receipt_is_never_retried(self):
        api.launch(self.request)
        from unittest.mock import Mock

        self.service.steer = Mock(side_effect=TimeoutError)
        request = self.steer_request()
        self.assertEqual(api.steer(request)["guidance"], "unconfirmed")
        with self.assertRaises(HTTPException):
            api.steer(request)
        self.service.steer.assert_called_once()

    def test_finished_before_review(self):
        api.launch(self.request)
        self.service.steer = lambda *_: self.fail("must not steer")
        self.service.result = lambda _: SimpleNamespace(
            ready=True, terminal_state=SimpleNamespace(value="SUCCEEDED"), summary="Original."
        )
        state = api.steer(self.steer_request())
        self.assertEqual(state["guidance"], "missed")
        self.assertEqual(state["result"], "Original.")
