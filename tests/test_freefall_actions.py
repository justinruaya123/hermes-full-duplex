import asyncio
import base64
import io
import json
import unittest
from contextlib import asynccontextmanager
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from PIL import Image, ImageDraw

from dashboard import freefall_actions as steps


def screen(offset=0, seq=1, mode='background', tasks=(), empty=False):
    image = Image.new('RGB', (480, 320), 'white')
    draw = ImageDraw.Draw(image)
    if not empty:
        for n in range(30):
            y = n * 21 - offset
            draw.rectangle((75, y, 166 + (n*37) % 171, y + 11), fill=(17, (n*25)%220, 141))
            draw.text((367, y), str(n), fill='black')
    buf = io.BytesIO()
    image.save(buf, format='JPEG', quality=90)
    data = base64.b64encode(buf.getvalue()).decode()
    info = json.dumps(dict(mode=mode, seq=seq, tasks=list(tasks), label='Listening'))
    return SimpleNamespace(isError=False, content=[SimpleNamespace(type='text', text=info),
                                                  SimpleNamespace(type='image', data=data)])


def receipt(status='ok', line='scroll 240 160 0 360'):
    return SimpleNamespace(isError=False, structuredContent={'result':[f'{line} ({status})']})


class GateTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.trace = []
        self.client = AsyncMock()
        self.seen = []
        self.observe = [screen(),screen(seq=2),screen(48,3)]
        self.receipt = receipt()
        self.approve = True
        self.still_matches = True
        self.scope = 5

        @asynccontextmanager
        async def client():
            yield self.client

        async def tool(name, args):
            self.trace.append((name, args))
            if name=='freefall_observe':
                return self.observe.pop(0) if len(self.observe)>1 else self.observe[0]
            if name=='freefall_stop':
                return SimpleNamespace(isError=False, structuredContent={'stopped':True})
            if isinstance(self.receipt, Exception):
                raise self.receipt
            return self.receipt

        async def display(**msg):
            self.seen.append(msg)
            if msg['op'] in ('review','recheck'):
                self.gate.resolve(msg['nonce'], self.approve if msg['op']=='review' else self.still_matches)

        self.client.call_tool.side_effect = tool
        self.gate = steps.ScrollGate(client,display,lambda:self.scope)
        self.gate.enable(True)

    async def request(self, cid='one', direction='down'):
        return await self.gate.request(cid, direction, 5)

    def actions(self):
        return [args for name,args in self.trace if name=='freefall_act']

    async def test_verified_down_receipt_matches_direction_scope_and_id(self):
        self.assertEqual(await self.request(),'verified')
        self.assertEqual(await self.request(),'denied')
        self.assertEqual(self.actions(),[{'lines':['scroll 240 160 0 360']}])
        self.assertEqual(self.seen[0]['direction'],'down')
        self.assertTrue(self.seen[0]['preview'])
        self.assertEqual(len([m for m in self.seen if m['op']=='review']),1)
        self.assertEqual(len([m for m in self.seen if m['op']=='recheck']),1)

    async def test_verified_up(self):
        self.observe=[screen(48),screen(48,2),screen(0,3)]
        self.receipt=receipt(line='scroll 240 160 0 -360')
        self.assertEqual(await self.request(direction="up"),"verified")

    async def test_disabled_invalid_and_wrong_chat_never_observe(self):
        self.assertEqual(await self.request(direction="down\nclick"),'denied')
        self.scope=3
        self.assertEqual(await self.request(),'denied')
        self.scope=5
        self.gate.enable(False)
        self.assertEqual(await self.request(),'denied')
        self.assertFalse(self.trace)

    async def test_decline_and_changed_native_window(self):
        self.approve=False
        self.assertEqual(await self.request(),'declined')
        self.approve=True
        self.still_matches=False
        self.observe=[screen(),screen()]
        self.assertEqual(await self.request('two'),'changed')
        self.assertFalse(self.actions())

    async def test_new_surface_changed_mode_and_active_task_do_not_dispatch(self):
        for i, second in enumerate([screen(60,2), screen(mode='drive'),screen(tasks=[{'state':'active'}]),screen(seq=0)]):
            with self.subTest(i=i):
                self.observe=[screen(),second]
                self.assertIn(await self.request(str(i)),('changed','unavailable','busy'))
                self.assertFalse(self.actions())

    async def test_ambiguous_receipt_disarms_without_replay(self):
        self.receipt=receipt('denied: name (ok)')
        self.assertEqual(await self.request(),'unknown')
        self.assertFalse(self.gate.enabled)
        self.assertEqual(await self.request('two'),'denied')
        self.assertEqual(len(self.actions()),1)

    async def test_timeout_disarms_and_never_retries(self):
        self.receipt=TimeoutError()
        self.assertEqual(await self.request(),'unknown')
        self.assertFalse(self.gate.enabled)
        self.assertEqual(len(self.actions()),1)

    async def test_simulated_receipt_is_never_reported_as_real(self):
        self.receipt=receipt('ok, simulated')
        self.assertEqual(await self.request(),'simulated')

    async def test_no_visual_change_opposite_direction_or_replayed_seq_is_not_success(self):
        for i,last in enumerate([screen(0,3),screen(-48,3),screen(48,2),screen(0,3,empty=True)]):
            with self.subTest(i=i), patch.object(steps,'CHECK_DELAYS',(0,)):
                self.gate.enable(True)
                self.observe=[screen(),screen(seq=2),last]
                self.assertEqual(await self.request(str(i)),'unconfirmed')
                self.assertFalse(self.gate.enabled)

    async def test_emergency_stop_wins_against_pending_preview_and_reused_confirmation(self):
        self.gate.display=AsyncMock()
        first=asyncio.create_task(self.request())
        async with asyncio.timeout(2):
            while not self.gate.display.await_count:
                await asyncio.sleep(.001)
        nonce=self.gate.display.call_args.kwargs['nonce']
        self.assertEqual(await self.request('two'),'busy')
        self.gate.resolve("wrong", True)
        self.assertFalse(first.done())
        self.gate.enable(False)
        self.gate.resolve(nonce, True)
        self.assertIn(await asyncio.wait_for(first,1),('cancelled','declined'))
        self.assertFalse(self.actions())
        self.assertFalse(self.gate.enabled)

    async def test_stop_while_in_flight_requests_freefall_stop_only_for_our_action(self):
        original=self.client.call_tool.side_effect
        sent=asyncio.Event()
        async def stall(name,args):
            if name=='freefall_act':
                sent.set()
                await asyncio.Event().wait()
            return await original(name,args)
        self.client.call_tool.side_effect=stall
        task=asyncio.create_task(self.request())
        await asyncio.wait_for(sent.wait(),2)
        self.gate.enable(False)
        self.assertEqual(await asyncio.wait_for(task,2),'unknown')
        self.assertEqual(self.trace.count(('freefall_stop',{})),1)

    async def test_expired_review_never_acts(self):
        self.gate.display=AsyncMock()
        with patch.object(steps,'REVIEW_SECONDS',.01):
            self.assertEqual(await self.request(),'expired')
        self.assertFalse(self.actions())

    async def test_late_approval_from_first_stage_does_not_confirm_recheck(self):
        self.gate.display=AsyncMock()
        with patch.object(steps,'CHECK_SECONDS',.1):
            task=asyncio.create_task(self.request())
            async with asyncio.timeout(2):
                while not self.gate.display.await_count:
                    await asyncio.sleep(.001)
                first=self.gate.display.call_args.kwargs['nonce']
                self.gate.resolve(first,True)
                while self.gate.display.await_count<2:
                    await asyncio.sleep(.001)
                self.gate.resolve(first,True)
                self.assertIn(await task,('changed','expired'))
        self.assertFalse(self.actions())

    async def test_replayed_approval_frame_never_authorizes_a_scroll(self):
        self.observe = [screen(), screen()]
        with patch.object(steps, "CHECK_DELAYS", (0,)):
            self.assertEqual(await self.request(), "changed")
        self.assertFalse(self.actions())

    async def test_busy_display_waits_for_new_frame_and_checks_it_before_input(self):
        self.observe = [screen(), screen(), screen(48, 2)]
        with patch.object(steps, "CHECK_DELAYS", (0,)):
            self.assertEqual(await self.request(), "changed")
        self.assertFalse(self.actions())

    async def test_a_stale_frame_followed_by_an_unchanged_fresh_frame_is_usable(self):
        self.observe = [screen(), screen(), screen(seq=2), screen(42, 3)]
        with patch.object(steps, "CHECK_DELAYS", (0, 0)):
            self.assertEqual(await self.request(), "verified")
        sent = [i for i, (name, _) in enumerate(self.trace) if name == "freefall_act"]
        self.assertEqual(sent, [3])

    async def test_wrapped_review_timeout_is_expired_before_dispatch(self):
        @asynccontextmanager
        async def grouped_client():
            async with asyncio.TaskGroup():
                yield self.client

        self.gate.client = grouped_client
        self.gate.display = AsyncMock()
        with patch.object(steps, "REVIEW_SECONDS", .01):
            self.assertEqual(await self.request(), "expired")
        self.assertEqual(self.actions(), [])
