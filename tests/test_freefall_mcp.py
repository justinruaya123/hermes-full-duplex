"""The stock MCP bridge must never fall back to a new local session."""
import unittest
from pathlib import Path
from unittest.mock import patch

from dashboard import freefall_mcp as link
from test_freefall_actions import screen


class BridgeTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.bridge = link.Pinned(Path("/unused"), 5)
        self.view = dict(mode="background", seq=10, tasks=[dict(state="done", notes=["secret"])],
                         jpeg=screen().content[1].data, label="private")
        patcher = patch.object(link, "control", return_value=self.view)
        self.control = patcher.start()
        self.addCleanup(patcher.stop)
        self.lines = ["scroll 240 160 0 360"]

    async def test_denies_everything_but_one_exact_recent_scroll(self):
        for op in ("stop", "run_task", "set_mode", "decide", "act", "tasks"):
            with self.assertRaises(ValueError):
                await self.bridge.call(op, lines=self.lines)
        self.control.assert_not_awaited()
        for _ in range(2):
            self.view["seq"] += 1
            view = await self.bridge.call("observe")
            self.assertEqual(view["tasks"], [{"state": "done"}])
            self.assertNotIn("label", view)
        for lines in (["scroll 0 0 0 360"], ["type abc"], self.lines*2, ["scroll 240 160 0 720"]):
            with self.assertRaises(ValueError):
                await self.bridge.call("act", lines=lines)
        self.control.return_value = ["dry-run"]
        self.assertEqual(await self.bridge.call("act", lines=self.lines), ["dry-run"])
        with self.assertRaises(ValueError):
            await self.bridge.call("act", lines=self.lines)
        self.assertEqual(self.control.await_count, 3)

    async def test_never_stop_a_standalone_task(self):
        with self.assertRaises(ValueError):
            await self.bridge.call("stop")
        self.control.assert_not_awaited()

    async def test_network_error_does_not_rebind(self):
        self.control.side_effect = OSError()
        with self.assertRaises(OSError):
            await self.bridge.call("observe")
        self.control.assert_awaited_once_with(Path("/unused"), 5, "observe")

    async def test_scrub_stale_or_changed_mode_before_dispatch(self):
        await self.bridge.call("observe")
        self.view["mode"] = "drive"
        with self.assertRaises(ValueError):
            await self.bridge.call("observe")
        with self.assertRaises(ValueError):
            await self.bridge.call("act", lines=self.lines)
        self.assertEqual(self.control.await_count, 2)

    async def test_the_stdio_bridge_cannot_act_on_two_copies_of_the_same_frame(self):
        await self.bridge.call("observe")
        await self.bridge.call("observe")
        with self.assertRaises(ValueError):
            await self.bridge.call("act", lines=self.lines)
        self.assertEqual(self.control.await_count, 2)
