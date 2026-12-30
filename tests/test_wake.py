import unittest

from experiments.wake import LocalWake


class WakeTests(unittest.TestCase):
    def setUp(self):
        self.wake = LocalWake("one", idle_seconds=60, minimum_similarity=0.9)
        self.clean = dict(profile="one", echo=False, mixed=False, clipped=False)
        self.owner = [1, 0]
        self.samples = [[1, 0.01], [1, 0.03], [1, -0.01]]

    def enroll(self):
        self.wake.enroll(self.samples, self.owner, **self.clean)

    def test_reject_bad_enrollment_and_mismatched_confirmation(self):
        for confirmation in ([0, 1], [0, 0], [float("nan"), 1], [1]):
            with self.assertRaises(ValueError):
                self.wake.enroll(self.samples, confirmation, **self.clean)
        with self.assertRaises(ValueError):
            self.wake.enroll(self.samples, self.owner, **(self.clean | {"mixed": True}))

    def test_busy_timeout_and_local_wake(self):
        self.enroll()
        self.wake.start(0)
        self.assertFalse(self.wake.tick(59, busy=False))
        self.assertFalse(self.wake.tick(60, busy=True))
        self.assertTrue(self.wake.tick(61, busy=False))
        self.assertTrue(self.wake.accept(62, self.owner, addressed=True, **self.clean))
        self.assertFalse(self.wake.tick(65, busy=False))
        self.wake.stop()
        self.assertFalse(self.wake.accept(66, self.owner, addressed=True, **self.clean))

    def test_vad_alone_or_another_person_cannot_wake(self):
        self.enroll()
        self.wake.start(0)
        self.wake.tick(60, busy=False)
        for change in ({"echo": True}, {"mixed": True}, {"profile": "two"},
                       {"addressed": False}, {"addressed": None}, {"echo": None}):
            evidence = dict(self.clean, addressed=True) | change
            self.assertFalse(self.wake.accept(61, self.owner, **evidence))
        self.assertFalse(self.wake.accept(62, [0, 1], addressed=True, **self.clean))
        self.assertTrue(self.wake.tick(63, busy=False))
        self.wake.forget()
        with self.assertRaises(ValueError):
            self.wake.start(70)
