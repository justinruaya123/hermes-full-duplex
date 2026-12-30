import unittest
from dataclasses import replace

from experiments.device import DeviceGate, Scope, Step


class Device(unittest.TestCase):
    def setUp(self):
        self.scope = Scope("demo", "this-device", "hermes", "local", ("display-1",))
        self.step = Step(self.scope, "chat-a", "job-a", "FixtureApp", "window-1",
                         "frame-1", "select-demo-row")
        self.gate = DeviceGate()

    def grant(self):
        self.gate.preview(self.scope)
        self.gate.consent(self.scope, accepted=True)

    def test_no_capture_or_action_on_preview_or_refusal(self):
        self.gate.preview(self.scope)
        self.assertFalse(self.gate.visible(self.scope))
        self.gate.consent(self.scope, accepted=False)
        with self.assertRaises(PermissionError):
            self.gate.review(self.step, now=0)
        with self.assertRaises(PermissionError):
            self.gate.preview(replace(self.scope, machine="remote"))

    def test_changed_approval_is_consumed_and_cannot_be_reused(self):
        self.grant()
        for changes in ({"window": "b"}, {"frame": "b"}, {"chat": "b"}, {"job": "b"},
                        {"operation": "other"}, {"app": "other"}):
            ticket = self.gate.review(self.step, now=1)
            self.assertFalse(self.gate.simulate(ticket, replace(self.step, **changes), True, 2))
            self.assertFalse(self.gate.simulate(ticket, self.step, True, 3))
        for key in ("profile", "provider", "executor", "machine", "displays"):
            self.assertFalse(self.gate.visible(replace(self.scope, **{key: "other"})))

    def test_shared_visibility_but_separate_action_approval_and_stop(self):
        self.grant()
        self.assertTrue(self.gate.visible(self.scope))
        ticket = self.gate.review(self.step, now=1)
        self.assertTrue(self.gate.simulate(ticket, self.step, True, 2))
        self.assertFalse(self.gate.simulate(ticket, self.step, True, 2))
        with self.assertRaises(PermissionError):
            self.gate.review(replace(self.step, chat="chat-b"), 3)
        self.gate.stop()
        self.assertFalse(self.gate.visible(self.scope))
        self.assertEqual(self.gate.unknown, ticket)
        with self.assertRaises(PermissionError):
            self.gate.preview(self.scope)
        self.gate.reconcile(ticket)
        self.grant()
        self.assertFalse(self.gate.simulate(ticket, self.step, True, 3))

    def test_exact_step_expires_or_is_denied(self):
        self.grant()
        for accepted, now in [(False, 2), (True, 31), (True, 0)]:
            ticket = self.gate.review(self.step, now=1)
            self.assertFalse(self.gate.simulate(ticket, self.step, accepted, now))
        with self.assertRaises(PermissionError):
            self.gate.review(replace(self.step, operation="unreviewed"), 4)

    def test_changed_display_revokes_visibility_until_previewed_again(self):
        self.grant()
        ticket = self.gate.review(self.step, now=0)
        changed = replace(self.step, scope=replace(self.scope, displays=("new",)))
        self.assertFalse(self.gate.simulate(ticket, changed, True, 2))
        self.assertFalse(self.gate.visible(self.scope))
