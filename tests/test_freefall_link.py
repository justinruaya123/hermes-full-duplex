"""Handoff lifetime on the authenticated native channel, without any user device."""
import asyncio
import json
import unittest
from unittest.mock import AsyncMock, Mock, patch

from dashboard import freefall_panel as panel


class Socket:
    def __init__(self):
        self.input = asyncio.Queue()
        self.out = []
        self.closed = False

    async def send(self, raw):
        self.out.append(json.loads(raw))

    async def __aiter__(self):
        while (item := await self.input.get()) is not None:
            yield json.dumps(item)

    async def close(self, *args):
        self.closed = True
        self.input.put_nowait(None)


def process():
    proc = Mock()
    proc.stdout = asyncio.StreamReader()
    proc.stdin.drain = AsyncMock()
    proc.wait = AsyncMock()
    return proc


def written(proc):
    return [json.loads(call.args[0]) for call in proc.stdin.write.call_args_list]


class LinkTests(unittest.IsolatedAsyncioTestCase):
    async def wait(self, check):
        async with asyncio.timeout(1):
            while not check():
                await asyncio.sleep(.002)

    async def asyncSetUp(self):
        self.proc = process()
        self.ws = Socket()
        self.bridge = panel.Companion(self.proc)
        self.task = dict(title="Compare trains", status="active", ref="123")
        self.bridge.brain = Mock()
        self.bridge.brain.latest = AsyncMock(return_value=self.task)
        self.runner = asyncio.create_task(self.bridge.serve(self.ws))
        await self.wait(lambda: self.bridge.ws is self.ws)
        self.proc.stdout.feed_data(b'{"event":"attached","pid":43}\n')
        await self.wait(lambda: self.ws.out)
        self.ws.input.put_nowait(dict(op="focus", scope=3, label="Atlas", chat="A", stored="S"))
        await self.wait(lambda: any(i.get('event') == 'activity' for i in self.ws.out))

    async def asyncTearDown(self):
        await self.ws.close()
        await asyncio.wait_for(self.runner, 1)
        self.proc.stdin.close.assert_called_once()
        self.proc.wait.assert_awaited_once()


    async def test_navigation_bound_to_managed_link_and_scope(self):
        self.bridge.managed = True
        self.proc.stdout.feed_data(b'{"event":"workspace","scope":3,"id":6,"apps":{"front":["Brave Browser"],"open":["Finder"]}}\n')
        await self.wait(lambda: any(p['event']=='workspace' for p in self.ws.out))
        for scope, key, phrase in [(9,1,'Open Maps'), (3,2,'invalid\nrequest'), (3,3,'Open Brave.'), (3,3,'Open Brave.')]:
            self.ws.input.put_nowait(dict(op='navigate',scope=scope,id=key,text=phrase))
        await self.wait(lambda: any(p.get('op')=='navigate' for p in written(self.proc)))
        self.assertEqual([p['text'] for p in written(self.proc) if p.get('op')=='navigate'],['Open Brave.'])

    async def test_read_only_task_tool_does_not_follow_a_stale_chat(self):
        self.assertEqual(await self.bridge.read("wrong"), {"status":"denied"})
        self.assertEqual(await self.bridge.read("S"), {"status":"active","title":"Compare trains"})
        self.assertFalse(self.bridge.gate.enabled)
        self.bridge.brain.latest.return_value=None
        self.assertEqual(await self.bridge.read("S"), {"status":"empty"})
        self.bridge.brain.latest.side_effect=ConnectionError()
        self.assertEqual(await self.bridge.read("S"), {"status":"offline"})

    async def test_link_never_forwards_chat_content_to_a_second_composer(self):
        self.proc.stdout.feed_data(b'{"event":"ask","id":2,"scope":3,"text":"private"}\n')
        self.native("endVoice", 3)
        await self.wait(lambda: self.ws.out[-1]["event"]=="endVoice")
        self.assertNotIn("private", json.dumps(self.ws.out))
        self.ws.input.put_nowait(dict(op="result",scope=3,status="answer",text="private"))
        await self.wait(self.runner.done)
        self.assertNotIn("private", json.dumps(written(self.proc)))

    async def test_transfer_keeps_one_panel_and_discards_delayed_events(self):
        old = self.ws
        self.ws = Socket()
        previous = self.runner
        self.runner = asyncio.create_task(self.bridge.serve(self.ws))
        await self.wait(lambda: self.ws.out)
        await asyncio.wait_for(previous, 1)
        self.assertEqual(self.ws.out[0]["event"], "attached")
        self.assertTrue(old.closed)
        self.proc.stdin.close.assert_not_called()
        self.ws.input.put_nowait(dict(op="focus", scope=1, label="Work", chat="B", stored="T"))
        await self.wait(lambda: any(i.get("event")=="activity" for i in self.ws.out))
        self.proc.stdout.feed_data(b'{"event":"endVoice","id":2,"scope":3,"text":"stale"}\n')
        self.proc.stdout.feed_data(b'{"event":"endVoice","id":3,"scope":1,"text":"new"}\n')
        await self.wait(lambda: self.ws.out[-1].get("event")=="endVoice")
        self.assertNotIn("stale",json.dumps(self.ws.out))

    async def test_background_refresh_cannot_duplicate_unchanged_tasks(self):
        await self.bridge.refresh()
        self.assertEqual(len([m for m in self.ws.out if m["event"]=="activity"]),1)
        self.bridge.brain.latest.return_value={**self.task,"status":"needs input"}
        await self.bridge.refresh()
        self.assertEqual(self.ws.out[-1]["task"]["status"],"needs input")
        self.bridge.brain.latest.side_effect=ConnectionError()
        await self.bridge.refresh()
        self.assertTrue(self.ws.out[-1]["offline"])
        self.assertIsNone(self.ws.out[-1].get("task"))
        self.assertIsNotNone(self.bridge.ws)

    def native(self, event, index, **fields):
        self.proc.stdout.feed_data(json.dumps(dict(event=event, scope=3, id=index, **fields)).encode()+b'\n')

    async def test_only_native_can_enable_review_and_only_linked_chat_can_request(self):
        self.assertFalse(self.bridge.gate.enabled)
        self.native("enable", 1, enabled=True)
        await self.wait(lambda: self.bridge.gate.enabled)
        with patch.object(self.bridge.gate, "request", AsyncMock(return_value="verified")) as run:
            self.assertEqual(await self.bridge.tool("other", "c1", "down"), "denied")
            self.assertEqual(await self.bridge.tool("S", "c2", "down"), "verified")
            self.assertEqual(await self.bridge.tool("A", "c3", "up"), "verified")
            self.assertEqual(run.await_count, 2)
            self.assertEqual(run.call_args.args, ("tool:c3", "up", 3))
            self.assertIn("verified", json.dumps(written(self.proc)))
        self.ws.input.put_nowait(dict(op="enable", scope=3, enabled=True))
        await self.wait(self.runner.done)
        self.assertFalse(self.bridge.gate.enabled)

    async def test_consent_never_flows_from_desktop_and_emergency_keeps_voice_link(self):
        self.native("enable", 1, enabled=True)
        await self.wait(lambda: self.bridge.gate.enabled)
        gate = self.bridge.gate

        async def pending(*args):
            return "verified" if await gate.confirm("review", 5, scope=3) else "cancelled"

        with patch.object(gate, "request", pending):
            self.native("scroll", 2, direction="up")
            await self.wait(lambda: gate.pending)
            self.native("decision", 3, nonce="wrong", approved=True)
            self.ws.input.put_nowait(dict(op="stopSteps",scope=3))
            await self.wait(lambda: not gate.enabled and not gate.pending)
            self.assertIs(self.bridge.ws, self.ws)
            self.assertNotIn("verified", json.dumps(written(self.proc)))

    async def test_pending_review_cancelled_on_chat_change_and_scope_is_not_reused(self):
        self.native("enable", 1, enabled=True)
        await self.wait(lambda: self.bridge.gate.enabled)
        gate = self.bridge.gate

        async def pending(*args):
            return "verified" if await gate.confirm("review", 5, scope=3) else "cancelled"

        with patch.object(gate, "request", pending):
            task = asyncio.create_task(self.bridge.tool("S", "c1", "up"))
            await self.wait(lambda: gate.pending)
            nonce = gate.pending[0]
            self.ws.input.put_nowait(dict(op="focus",scope=4,chat="B"))
            self.assertEqual(await asyncio.wait_for(task, 1), "cancelled")
            self.native("decision", 2, nonce=nonce, approved=True)
            self.assertEqual(await self.bridge.tool("S", "c2", "up"), "denied")
            self.assertNotIn("verified", json.dumps(written(self.proc)))

    async def test_request_channel_uses_only_session_call_id_and_direction(self):
        ws = Mock()
        ws.recv = AsyncMock(return_value=json.dumps(dict(session="S", call="tool-55", direction="down")))
        ws.send = AsyncMock()
        ws.wait_closed = AsyncMock(side_effect=asyncio.Event().wait)
        with patch.object(panel, "_active", self.bridge), patch.object(
                self.bridge, "tool", AsyncMock(return_value="declined")) as tool:
            await panel.request(ws)
            tool.assert_awaited_once_with(session="S", call="tool-55", direction="down")
            self.assertEqual(json.loads(ws.send.call_args.args[0])["status"], "declined")
            ws.recv.return_value = json.dumps(dict(session="S", call="tool-56", direction="up", approve=True))
            await panel.request(ws)
            self.assertEqual(tool.await_count, 1)

    async def test_initial_link_checks_are_explicit_and_transfer_does_not_rearm(self):
        proc = process()
        link = panel.Companion(proc)
        link.ws = Socket()
        proc.stdout.feed_data(b'{"event":"attached","pid":47,"auto":true,"previews":true}\n')
        proc.stdout.feed_eof()
        await link.receive()
        self.assertTrue(link.auto)
        self.assertTrue(link.gate.enabled)
        self.assertFalse(self.bridge.auto)
        self.assertFalse(self.bridge.gate.enabled)

    async def test_loss_of_requester_during_initial_display_prevents_review(self):
        self.bridge.gate.enable(True)
        ready, resume = asyncio.Event(), asyncio.Event()

        async def display(status, *, chat=False):
            if status == "pending":
                ready.set()
                await resume.wait()

        with patch.object(self.bridge, "step_status", display), patch.object(
                self.bridge.gate, "request", AsyncMock(return_value="verified")) as gate:
            task = asyncio.create_task(self.bridge.tool("S", "c1", "up"))
            await asyncio.wait_for(ready.wait(), 1)
            task.cancel()
            with self.assertRaises(asyncio.CancelledError):
                await task
            resume.set()
            await self.wait(lambda: not self.bridge.step)
            gate.assert_not_awaited()

    async def test_previews_disabled_do_not_show_a_pending_approval(self):
        with patch.object(self.bridge, "step_status", AsyncMock()) as display:
            self.ws.input.put_nowait(dict(op="scroll", scope=3, id=1, direction="up"))
            self.ws.input.put_nowait(dict(op="focus", scope=4, chat="B"))
            await self.wait(lambda: self.bridge.scope == 4 and not self.bridge.step)
            self.assertFalse(any(m.args == ("pending",) for m in display.await_args_list))

    async def test_chat_scroll_leaves_the_spoken_result_to_hermes(self):
        self.native("enable", 1, enabled=True)
        await self.wait(lambda: self.bridge.gate.enabled)
        with patch.object(self.bridge.gate, "request", AsyncMock(return_value="verified")):
            self.assertEqual(await self.bridge.tool("S", "check", "down"), "verified")
            await self.bridge.start("voice:3:1", "up")
        updates = [x for x in self.ws.out if x.get("status") == "verified"]
        self.assertEqual([bool(x.get("chat")) for x in updates], [True, False])


class ManagedLinkTests(unittest.IsolatedAsyncioTestCase):
    async def test_start_live_after_consent_before_build_then_mirror_both_ways(self):
        proc, ws = process(), Socket()
        link = panel.Companion(proc)
        link.ws = ws
        events = []

        def build():
            events.extend(ws.out)
            self.assertFalse(written(proc))

        with patch.object(panel.freefall_patch, "ensure", side_effect=build) as ensure:
            for event in [dict(event='prepare'),dict(event='launched',pid=51),
                          dict(event='live',on=False),dict(event='live',on='yes')]:
                proc.stdout.feed_data(json.dumps(event).encode()+b'\n')
            proc.stdout.feed_eof()
            await link.receive()
        ensure.assert_called_once()
        self.assertEqual(events,[{'event':'live','on':True}])
        self.assertEqual(written(proc),[{'op':'launch'}])
        self.assertEqual(ws.out[1:], [{'event':'launched','pending':True},{'event':'live','on':False}])
        self.assertEqual(panel.frame(dict(state='Hidden',text='private',id=7,live=True)),
                         dict(state='Hidden',text='',id=7,live=True))

    async def test_cancel_and_unsupported_release_never_launch_or_transfer_an_old_live_request(self):
        for action in ('cancel','prepare'):
            proc, ws = process(), Socket()
            link = panel.Companion(proc)
            link.ws = ws
            proc.stdout.feed_data(json.dumps(dict(event=action)).encode()+b'\n')
            proc.stdout.feed_eof()
            with patch.object(panel.freefall_patch,'ensure',side_effect=ValueError('private')) as ensure:
                await link.receive()
            if action=='cancel':
                ensure.assert_not_called()
                self.assertEqual(ws.out,[{'event':'cancel'}])
            else:
                self.assertEqual(ws.out[-1],{'event':'error','reason':'update'})
            self.assertFalse(written(proc))
