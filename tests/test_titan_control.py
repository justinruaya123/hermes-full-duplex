import unittest
from unittest.mock import patch

from integrations import titan_control as ctl


class ControlTests(unittest.TestCase):
    def test_busy_worker_stays_put(self):
        with patch.object(ctl, "busy", return_value=True), patch.object(ctl, "activate") as start:
            with self.assertRaises(RuntimeError):
                ctl.switch("eou", "unified")
            start.assert_not_called()

    def test_low_headroom_never_stops_active_service(self):
        with patch.object(ctl, "busy", return_value=False), \
                patch.object(ctl, "headroom", side_effect=RuntimeError("memory")), \
                patch.object(ctl, "activate") as start:
            with self.assertRaisesRegex(RuntimeError, "memory"):
                ctl.switch("nemotron", "whisper")
            start.assert_not_called()

    def test_failed_health_rolls_back(self):
        with patch.object(ctl, "busy", return_value=False), patch.object(ctl, "headroom"), patch("subprocess.run"), \
             patch.object(ctl, "activate", side_effect=[RuntimeError("failed"), None]) as start:
            with self.assertRaises(RuntimeError):
                ctl.switch("eou", "nemotron")
            self.assertEqual([c.args for c in start.call_args_list], [("nemotron",), ("eou",)])
