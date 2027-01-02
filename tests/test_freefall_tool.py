import asyncio
import importlib.util
import json
import secrets
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

from dashboard import freefall_panel, plugin_api, realtime


def plugin():
    spec = importlib.util.spec_from_file_location("duplex_test", Path(__file__).parents[1]/"__init__.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class ToolTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.plugin = plugin()
        ctx = Mock()
        self.plugin.register(ctx)
        self.tools = {c.kwargs["name"]: c.kwargs for c in ctx.register_tool.call_args_list}
        self.registration = self.tools["freefall_scroll"]
        self.call = self.registration["handler"]

    def test_schema_exposes_only_direction(self):
        reg = self.registration
        self.assertEqual(reg["name"], "freefall_scroll")
        # This Desktop resolves ordinary plugins through the local CLI list.
        for tool in self.tools.values():
            self.assertEqual(set(tool["default_platforms"]), {"cli", "desktop"})
        self.assertTrue(reg["strict_args"])
        schema = reg["schema"]["parameters"]
        self.assertFalse(schema["additionalProperties"])
        self.assertEqual(schema["required"], ["direction"])
        self.assertEqual(set(schema["properties"]), {"direction"})
        self.assertEqual(set(schema["properties"]["direction"]["enum"]), {"up", "down"})

    async def test_authenticated_request_from_real_tool_handler(self):
        key = secrets.token_hex(32)
        helper = await realtime.listen(key)
        self.addAsyncCleanup(helper.wait_closed)
        self.addCleanup(helper.close)
        port = helper.sockets[0].getsockname()[1]
        active = SimpleNamespace(tool=AsyncMock(return_value="verified"))
        with tempfile.TemporaryDirectory() as home, patch.object(freefall_panel, "_active", active), \
                patch.object(plugin_api, "require_enabled"), patch.object(self.plugin, "identity", return_value="call-5"):
            path = Path(home)/"live.json"
            path.write_text(json.dumps(dict(port=port, key=key)))
            path.chmod(0o600)
            with patch.object(self.plugin, "ENDPOINT", path):
                reply = await asyncio.to_thread(self.call, {"direction":"up"}, session_id="chat")
                active.tool.assert_awaited_once_with(session="chat", call="call-5", direction="up")
                self.assertEqual(json.loads(reply)["status"], "verified")
                path.write_text(json.dumps(dict(port=port, key=secrets.token_hex(32))))
                bad = await asyncio.to_thread(self.call, {"direction":"up"}, session_id="chat")
                self.assertNotEqual(json.loads(bad)["status"], "verified")
                self.assertEqual(active.tool.await_count, 1)

    def test_no_session_no_call_id_or_extra_args_never_open_transport(self):
        with patch.object(self.plugin, "send_request") as send, patch.object(
                self.plugin, "identity", return_value="call") as identity:
            self.call({"direction":"up"})
            self.call({"direction":"left"}, session_id="A")
            self.call({"direction":"up", "approve": True}, session_id="A")
            identity.return_value = ""
            self.call({"direction":"up"}, session_id="A")
            send.assert_not_called()


    def test_native_task_reader_has_no_device_or_scope_arguments(self):
        reader = self.tools["freefall_task"]
        self.assertEqual(reader["schema"]["parameters"]["properties"], {})
        self.assertFalse(reader["schema"]["parameters"]["additionalProperties"])
        with patch.object(self.plugin, "identity", return_value="turn-1"), patch.object(
                self.plugin, "send_request", return_value=dict(status="empty")) as send:
            reader["handler"]({"session":"other"},session_id="chat")
            send.assert_not_called()
            result = reader["handler"]({},session_id="chat")
            self.assertEqual(json.loads(result)["status"], "empty")
            send.assert_called_once_with("chat","turn-1",None)
