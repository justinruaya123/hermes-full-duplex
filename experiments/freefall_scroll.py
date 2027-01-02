"""Exercise stock Freefall MCP in a disposable home against a synthetic viewport.

No capture, desktop input, live account or model. Test approvals only exist on the
in-process test channel. The shipping panel never accepts these messages from JS.
"""
import asyncio
import os
import tempfile
from pathlib import Path

from dashboard.freefall_actions import ScrollGate, stock_client
from dashboard.freefall_panel import BRAIN, Brain


SERVER = r"""
import asyncio, json, sys
from io import BytesIO
from PIL import Image, ImageDraw
from freefall.server import Hub, Session, _start_unix_control, socket_path
from freefall.server.session import HEADER
from freefall.config import load_config

class Viewport:
    count = seq = offset = 0

    def frame(self):
        self.seq += 1
        image = Image.new('RGB', (800, 600), 'white')
        draw = ImageDraw.Draw(image)
        for n in range(100):
            y = 29*n - self.offset
            draw.rectangle((100, y, 280 + (n*91) % 470, y + 16), fill=(20,(n*35)%230,140))
            draw.text((40, y), str(n), fill='black')
        out = BytesIO()
        image.save(out, format='JPEG', quality=90)
        self.session.media(HEADER.pack(1, self.seq * .1, self.seq) + out.getvalue())

    async def reply(self, kind, **data):
        await self.session.receive(json.dumps(dict(
            type=kind, id=f"evt_c{self.seq}", session=self.session.id, ts=.1, data=data)))

    async def send(self, msg):
        if not isinstance(msg, str):
            return
        event = json.loads(msg)
        kind, d = event["type"], event["data"]
        if kind == 'computer.commands':
            cmd, = d['cmds']
            assert cmd['line'] == 'scroll 400 300 0 360'
            self.count += 1
            self.offset += 180
            await self.reply('computer.command.results',
                 results=[dict(cmd_id=cmd['cmd_id'], ok=True, at=1.0, observed=dict(via='fixture'))])
            self.frame()
        elif kind == 'ax.query':
            await self.reply('ax.result', query_id=d['query_id'], app=None, elements=[])
        elif kind == 'confirm.request':
            await self.reply('confirm.reply', confirm_id=d['confirm_id'], approved=False)

async def main():
    cfg = load_config()
    hub = Hub(cfg)
    async with await _start_unix_control(hub, socket_path(8766)):
        view = Viewport()
        session = view.session = Session(cfg, ws=view)
        session.mode, session.modes, session.target_app = "background", {"dry-run","background"}, "FixtureApp"
        hub.sessions.add(session)
        view.frame()
        print('ready', flush=True)
        while not view.count:
            await asyncio.sleep(.3)
            view.frame()
        print(view.count, flush=True)
        await asyncio.to_thread(sys.stdin.readline)
        assert view.count == 1

asyncio.run(main())
"""


async def main():
    with tempfile.TemporaryDirectory(dir="/tmp") as home:
        proc = await asyncio.create_subprocess_exec(
            str(BRAIN), "-IB", "-c", SERVER,
            env={"HOME": home, "PATH": "/usr/bin:/bin"},
            stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE)
        try:
            if await asyncio.wait_for(proc.stdout.readline(), 12) != b"ready\n":
                raise RuntimeError("Freefall fixture failed to start")
            brain = Brain(os.getpid(), Path(home) / ".freefall")
            await brain.latest()
            approvals = []

            async def review(**msg):
                approvals.append(msg["op"])
                gate.resolve(msg["nonce"], len(approvals) > 1)

            gate = ScrollGate(lambda: stock_client(brain, BRAIN), review, lambda: 1)
            gate.enable(True)
            for key, expected in [("reject", "declined"), ("approve", "verified"), ("approve", "denied")]:
                actual = await asyncio.wait_for(gate.request(key, "down", 1), 25)
                if actual != expected:
                    raise RuntimeError(f"Expected {expected}, got {actual}")
            if approvals != ["review", "review", "recheck"] or await asyncio.wait_for(
                    proc.stdout.readline(), 3) != b"1\n":
                raise RuntimeError("Expected one verified scroll")
        finally:
            proc.stdin.close()
            try:
                await asyncio.wait_for(proc.wait(), 5)
            except TimeoutError:
                proc.kill()
                await proc.wait()
        if proc.returncode != 0:
            raise RuntimeError("Freefall test server failed")
        print("Stock MCP + synthetic viewport passed. One decline, one verified scroll, replay rejected.")


if __name__ == "__main__":
    asyncio.run(main())
