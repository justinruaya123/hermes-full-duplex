"""Stock Live client and optional stock MCP server with an inert device boundary."""
import asyncio
import os
import secrets
import sys
import unittest
from importlib.util import find_spec
from unittest.mock import AsyncMock

from test_realtime_provider import Fixture
from dashboard import realtime_provider as rt


@unittest.skipUnless(find_spec('freefall'), 'Set PYTHONPATH to a Freefall source checkout')
class CompanionTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        from integrations import freefall_companion
        self.mod = freefall_companion

    async def open(self, ask, text='Investigate this project.', actions=None):
        voice = Fixture()
        voice.pause = True
        voice.final = text
        voice.answer = AsyncMock(return_value={'route': 'chat'})
        voice.update = AsyncMock(return_value={'text': 'I found three items.'})
        key = secrets.token_hex(32)
        server = await rt.listen(key, lambda: voice, port=0)
        self.addAsyncCleanup(server.wait_closed)
        self.addCleanup(server.close)
        backend = self.mod.HermesCompanion(key, ask, actions=actions, port=server.sockets[0].getsockname()[1])
        await backend.connect('', [])
        self.addAsyncCleanup(backend.close)
        await backend.send_audio(bytes(7680), 24000)
        return backend, voice

    async def test_one_final_handoff_and_audio_without_exposing_tools(self):
        ask = AsyncMock(return_value='There are three items.')
        client, voice = await self.open(ask)
        events = []
        async with asyncio.timeout(3):
            async for event in client.events():
                events.append(event.kind)
                if event.kind == 'turn_complete' and event.text:
                    break
        self.assertNotIn('tool_call', events)
        self.assertNotIn('error', events)
        self.assertIn('audio_out', events)
        ask.assert_awaited_once_with(voice.final)
        voice.update.assert_awaited_once_with('completed', 'There are three items.')
        self.assertFalse(await client.send_frame(None))

    async def test_close_while_waiting_does_not_replay(self):
        pending = asyncio.Event()
        ended = asyncio.Event()

        async def ask(text):
            pending.set()
            try:
                await asyncio.Event().wait()
            finally:
                ended.set()

        client, voice = await self.open(ask)
        async with asyncio.timeout(3):
            async for event in client.events():
                if event.kind == 'turn_complete':
                    await pending.wait()
                    break
            await client.close()
            await ended.wait()
        voice.update.assert_not_awaited()

    async def test_refusal_changed_scope_and_duplicate(self):
        mcp, approve = AsyncMock(), AsyncMock(return_value=False)
        target = self.mod.Target('profile', 'chat', 'window', 'frame', 500, 300)
        current = [target]
        actions = self.mod.ScrollActions(mcp, lambda: current[0], approve)
        for text in ('scroll down and click', 'press cmd+w', 'scroll down\npress a'):
            self.assertIsNone(await actions.request('a', text))
        self.assertEqual(await actions.request('a', 'Scroll down.'), 'approval_required')
        approve.return_value = True
        self.assertEqual(await actions.request('a', 'Scroll down.'), 'denied')

        async def switch(*args):
            current[0] = None
            return True

        approve.side_effect = switch
        self.assertEqual(await actions.request('b', 'scroll up'), 'denied')
        mcp.call_tool.assert_not_awaited()

    async def test_lost_receipt_blocks_replay_and_new_actions(self):
        client = AsyncMock()
        client.call_tool.side_effect = TimeoutError
        actions = self.mod.ScrollActions(client, lambda: self.mod.Target(
            'profile', 'chat', 'window', 'frame', 500, 300), AsyncMock(return_value=True))
        self.assertEqual(await actions.request('a', 'scroll down'), 'unknown')
        self.assertEqual(await actions.request('b', 'scroll down'), 'denied')
        client.call_tool.assert_awaited_once()

    @unittest.skipUnless(os.getenv('DUPLEX_TEST_FREEFALL_SDK'), 'Needs isolated stock MCP SDK')
    async def test_stock_mcp_stdio_with_inert_device(self):
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client
        from pathlib import Path
        import freefall
        roots = [os.environ['DUPLEX_TEST_FREEFALL_SDK'], str(Path(freefall.__file__).parents[1])]
        server = StdioServerParameters(command=sys.executable, args=['-c', '''
from freefall.mcp import build
from freefall.commands import parse_line
class Inert:
    async def close(self):
        pass
    async def call(self, op, **args):
        assert op == "act" and args == {"lines": ["scroll 250 150 0 360"]}
        assert parse_line(args["lines"][0], width=500, height=300).verb == "scroll"
        return ["dry-run"]
build(Inert()).run(transport="stdio")
'''], env={'PYTHONPATH': os.pathsep.join(roots)})
        async with stdio_client(server) as (reader, writer):
            async with ClientSession(reader, writer) as mcp:
                await mcp.initialize()
                actions = self.mod.ScrollActions(mcp, lambda: self.mod.Target(
                    'profile', 'chat', 'window', 'frame', 500, 300), AsyncMock(return_value=True))
                self.assertEqual(await actions.request('a', 'Scroll down.'), 'dry-run')
                self.assertEqual(await actions.request('a', 'Scroll down.'), 'denied')

    async def test_live_command_needs_review_and_never_becomes_model_input(self):
        from types import SimpleNamespace
        ask, mcp, review = AsyncMock(), AsyncMock(), AsyncMock(return_value=True)
        target = self.mod.Target('profile', 'chat', 'window', 'frame', 500, 300)
        action = self.mod.ScrollActions(mcp, lambda: target, review)
        mcp.call_tool.return_value = SimpleNamespace(
            is_error=False, structured_content={'result': ['scroll 250 150 0 360 (ok)']})
        client, voice = await self.open(ask, text='Scroll down.', actions=action)
        async with asyncio.timeout(3):
            async for event in client.events():
                if event.kind == 'turn_complete' and event.text:
                    break
        voice.answer.assert_not_awaited()
        ask.assert_not_awaited()
        review.assert_awaited_once_with(target, 'scroll 250 150 0 360')
        mcp.call_tool.assert_awaited_once_with('freefall_act', {'lines': ['scroll 250 150 0 360']})
        voice.update.assert_awaited_once_with('completed', 'Freefall accepted the scroll.')

    async def test_denied_status_cannot_be_misread_as_success(self):
        from types import SimpleNamespace
        mcp = AsyncMock()
        mcp.call_tool.return_value = SimpleNamespace(
            is_error=False, structured_content={'result': ['scroll 250 150 0 360 (denied: button (ok))']})
        actions = self.mod.ScrollActions(mcp, lambda: self.mod.Target(
            'profile', 'chat', 'window', 'frame', 500, 300), AsyncMock(return_value=True))
        self.assertEqual(await actions.request('id', 'scroll down'), 'unknown')

    async def test_disabled_device_does_not_fall_through_to_hermes(self):
        ask = AsyncMock()
        client, voice = await self.open(ask, text='Scroll up.')
        async with asyncio.timeout(3):
            async for event in client.events():
                if event.kind == 'turn_complete' and event.text:
                    break
        ask.assert_not_awaited()
        voice.update.assert_awaited_once_with('failed', 'Computer use is off.')

    async def test_expired_and_revoked_approvals_cannot_be_reused(self):
        from unittest.mock import patch
        mcp = AsyncMock()
        target = self.mod.Target('profile', 'chat', 'window', 'frame', 500, 300)
        actions = self.mod.ScrollActions(mcp, lambda: target, AsyncMock(return_value=True))
        with patch.object(self.mod, 'monotonic', side_effect=[0, 30]):
            self.assertEqual(await actions.request('a', 'scroll down'), 'denied')
        actions.closed = True
        self.assertEqual(await actions.request('b', 'scroll down'), 'denied')
        mcp.call_tool.assert_not_awaited()

    async def test_hard_request_isolated_during_project_switch(self):
        from unittest.mock import patch
        from dashboard import plugin_api as api
        profile = [api.owner()]
        worker = self.mod.hermes_worker('test', 'fixture')
        with patch.object(api, 'require_enabled'), patch.object(api, 'owner', side_effect=lambda: profile[0]), \
                patch.object(api, 'launch') as launch:
            profile[0] = profile[0] / 'profiles' / 'other'
            with self.assertRaises(PermissionError):
                await worker('Read these two notes.')
            launch.assert_not_called()

    async def test_worker_supplies_full_result_to_host_before_short_spoken_report(self):
        from dashboard import plugin_api as api
        from unittest.mock import patch
        save = AsyncMock()
        lead = "Carrots and spinach have the most votes."
        answer = "Finding: " + lead + "\n" + "Details. " * 300
        worker = self.mod.hermes_worker("test", "fixture", on_result=save)
        with patch.object(api, "require_enabled"), patch.object(api, "launch", return_value={
                "state": "completed", "result": answer, "id": "child"}):
            self.assertEqual(await worker("Compare the vegetables."), lead)
            save.assert_awaited_once_with('child', answer)

    async def test_bundled_freefall_simulation_is_not_a_live_action(self):
        from types import SimpleNamespace
        mcp = AsyncMock()
        mcp.call_tool.return_value = SimpleNamespace(
            is_error=False, structured_content={'result': ['scroll 250 150 0 360 (ok, simulated)']})
        actions = self.mod.ScrollActions(mcp, lambda: self.mod.Target(
            'profile', 'chat', 'window', 'frame', 500, 300), AsyncMock(return_value=True))
        self.assertEqual(await actions.request('a', 'Scroll down.'), 'dry-run')
        self.assertEqual(await actions.request('a', 'Scroll down.'), 'denied')
