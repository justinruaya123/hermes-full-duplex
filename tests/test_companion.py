import unittest
from dataclasses import replace

from experiments.companion import Companion, Instance, VERSIONS
from experiments.device import DeviceGate, Scope, Step


class StockFreefall(unittest.TestCase):
    def setUp(self):
        self.gate = DeviceGate()
        self.link = Companion(self.gate)
        self.instance = Instance(1, 101, VERSIONS[-1])
        self.scope = Scope("demo", "this-device", "freefall", "local", ("display-1",))

    def test_owned_vs_attached_and_external_restart(self):
        for ref in VERSIONS:
            app = replace(self.instance, version=ref)
            for owned in (False, True):
                self.link.connect(app, self.scope, launched=owned)
                self.assertFalse(self.gate.visible(self.scope))
                self.assertEqual(self.link.disconnect(app), "quit" if owned else "detach")
            self.link.connect(app, self.scope, launched=True)
            self.assertEqual(self.link.disconnect(replace(app, started=999)), "detach")
        with self.assertRaises(ValueError):
            self.link.connect(replace(app, version="unknown"), self.scope, launched=True)

    def test_disable_revokes_freefall_and_leaves_hermes_independent(self):
        scope = replace(self.scope, executor="hermes")
        self.gate.preview(scope)
        self.gate.consent(scope, accepted=True)
        self.link.disconnect(None)
        self.assertTrue(self.gate.visible(scope))
        self.link.connect(self.instance, self.scope, launched=False)
        self.gate.consent(self.scope, accepted=True)
        step = Step(self.scope, "a", "b", "FixtureApp", "win", "frame", "select-demo-row")
        ticket = self.gate.review(step, now=0)
        self.assertTrue(self.gate.simulate(ticket, step, True, 1))
        self.link.disconnect(None)
        self.assertFalse(self.gate.visible(self.scope))
        self.assertEqual(self.gate.unknown, ticket)

    def test_silent_mirror_drops_late_controls_and_never_carries_audio(self):
        self.link.connect(self.instance, self.scope, launched=False)
        self.assertIsNone(self.link.mirror("demo", "a", 1, "Hello"))
        self.gate.consent(self.scope, accepted=True)
        self.assertIsNone(self.link.mirror("other", "a", 1, "private"))
        frame = self.link.mirror("demo", "a", 1, "Hello")
        self.assertEqual(set(frame), {"caption", "speaking", "token"})
        self.assertFalse(self.link.interrupt(frame["token"], "demo", "b", 1))
        self.assertTrue(self.link.interrupt(frame["token"], "demo", "a", 1))
        self.assertFalse(self.link.interrupt(frame["token"], "demo", "a", 1))
        for close in (self.link.restore, lambda: self.link.disconnect(None)):
            frame = self.link.mirror("demo", "a", 2, "Hello")
            close()
            self.assertFalse(self.link.interrupt(frame["token"], "demo", "a", 2))

    def test_new_grant_never_revives_an_old_caption_control(self):
        self.link.connect(self.instance, self.scope, launched=True)
        self.gate.consent(self.scope, accepted=True)
        frame = self.link.mirror("demo", "a", 1, "Hello")
        self.gate.stop()
        self.gate.preview(self.scope)
        self.gate.consent(self.scope, accepted=True)
        self.assertFalse(self.link.interrupt(frame["token"], "demo", "a", 1))
