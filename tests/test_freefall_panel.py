import unittest
from unittest.mock import AsyncMock
from dashboard import freefall_panel as panel


class PanelTests(unittest.IsolatedAsyncioTestCase):
    def test_only_display_state_can_reach_the_panel(self):
        self.assertIsNone(panel.frame({'op': 'act', 'text': 'scroll down'}))
        self.assertIsNone(panel.frame({'state': 'Speaking', 'text': 12}))
        self.assertIsNone(panel.frame({'state': 'Speaking', 'text': 'a', 'id': True}))
        self.assertEqual(panel.frame({'state': 'Speaking', 'text': 'a' * 400,
                                     'id': 7, 'prompt': 'never'}),
                         {'state': 'Speaking', 'text': 'a' * 240, 'id': 7})

    async def test_untrusted_receipts_fail_closed(self):
        from types import SimpleNamespace
        client = AsyncMock()
        client.list_tools.return_value = SimpleNamespace(
            tools=[SimpleNamespace(name='freefall_act')])
        client.call_tool.return_value = SimpleNamespace(
            is_error=False, structured_content={'result': ['scroll 320 200 0 360 (ok)']})
        with self.assertRaises(ValueError):
            await panel.practice(client)
        client.call_tool.return_value.structured_content['result'] = ['scroll 320 200 0 360 (ok, simulated)']
        await panel.practice(client)
        client.call_tool.assert_called_with('freefall_act', {'lines': ['scroll 320 200 0 360']})

    async def test_disconnect_releases_process_and_blocks_input_commands(self):
        import asyncio
        import json
        from unittest.mock import Mock
        proc = Mock()
        proc.stdout = asyncio.StreamReader()
        proc.stdin.drain = AsyncMock()
        proc.wait = AsyncMock()

        async def events():
            yield json.dumps(dict(id=1, state='Listening', text='Hello', prompt='hidden'))
            yield json.dumps(dict(id=2, state='Speaking', text='Hi'))
            yield json.dumps(dict(op='act', text='scroll down'))
            yield json.dumps(dict(id=3, state='Speaking', text='stale'))

        await panel.bridge(events(), proc)
        self.assertEqual(proc.stdin.write.call_count, 2)
        self.assertNotIn(b'hidden', proc.stdin.write.call_args_list[0].args[0])
        proc.stdin.close.assert_called_once()
        proc.wait.assert_awaited_once()

    def test_latest_user_task_keeps_only_the_title_and_outcome(self):
        rows = [
            dict(task_id=8, title='Write\n a checklist', state='done', origin='user',
                 outcome='needs_input', notes=['private']),
            dict(task_id=11, title='Internal step', state='active', origin='model'),
            dict(task_id=1, title='Older', state='done', origin='user', outcome='completed'),
        ]
        self.assertEqual(panel.latest_task(rows),
                         {'title': 'Write a checklist', 'status': 'needs input'})
        self.assertIsNone(panel.latest_task(rows[1:2]))
        with self.assertRaises(ValueError):
            panel.latest_task({'offline': True})

    async def test_stock_task_read_checks_parent_and_refuses_offline_fallback(self):
        import asyncio
        import json
        import os
        import tempfile
        from pathlib import Path
        from unittest.mock import patch

        calls = []

        async def accept(reader, writer):
            line = await reader.readline()
            if line:
                calls.append(json.loads(line))
                writer.write(b'{"offline":true}\n')
            writer.close()

        with tempfile.TemporaryDirectory(dir='/tmp') as directory:
            root = Path(directory)
            path = root / 'control-8766.sock'
            path.with_suffix('.token').write_text('a' * 64)
            path.with_suffix('.token').chmod(0o600)
            async with await asyncio.start_unix_server(accept, str(path)):
                with patch.object(panel, 'brain_socket', side_effect=[ConnectionError(), (path, os.getpid())]):
                    with self.assertRaises(ConnectionError):
                        await panel.read_task(42, root)
                    with self.assertRaises(ConnectionError):
                        await panel.read_task(41, root)
            self.assertEqual(calls, [{'op':'tasks', 'token':'a' * 64}])

    def test_socket_discovery_skips_unrelated_ports_and_rejects_ambiguity(self):
        from pathlib import Path
        from unittest.mock import patch
        root = Path('/tmp/unit')
        output = 'p101\nn/tmp/unit/control-8766.sock\nn/tmp/elsewhere/control-8765.sock\n'
        with patch.object(panel.subprocess, 'check_output', side_effect=['101\n',output]):
            self.assertEqual(panel.brain_socket(45, root), (root/'control-8766.sock',101))
        with patch.object(panel.subprocess, 'check_output',
                          side_effect=['101\n',output+'n/tmp/unit/control-8767.sock\n']):
            with self.assertRaises(ConnectionError):
                panel.brain_socket(45, root)

    async def test_import_reads_only_after_attach_and_leaves_captions_alive(self):
        import asyncio
        import json
        from unittest.mock import Mock, patch

        proc = Mock()
        proc.stdout = asyncio.StreamReader()
        proc.stdin.drain = AsyncMock()
        proc.wait = AsyncMock()
        proc.stdout.feed_data(b'{"event":"attached","pid":42}\n')
        attached = asyncio.Event()
        replies = []

        class Socket:
            async def send(self, line):
                replies.append(json.loads(line))
                attached.set()

            async def __aiter__(self):
                await asyncio.wait_for(attached.wait(), 1)
                for i in (1, 2):
                    yield json.dumps(dict(op="latest_task", id=i))
                yield json.dumps(dict(state="Hidden", text="", id=3))

        task = {"title": "Review this", "status": "active"}
        with patch.object(panel, "read_task", side_effect=[ConnectionError(), task]) as read:
            await panel.bridge(Socket(), proc)
        self.assertEqual(replies, [{"event": "attached"},
                                   {"event": "task", "id": 1, "error": True},
                                   {"event": "task", "id": 2, "task": task}])
        self.assertEqual(read.await_count, 2)
        read.assert_awaited_with(42)
        proc.stdin.write.assert_called_once()
        self.assertIn(b"Hidden", proc.stdin.write.call_args.args[0])
