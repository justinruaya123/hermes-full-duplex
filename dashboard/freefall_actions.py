"""One locally reviewed vertical scroll. No arbitrary agent command lines."""
import asyncio
import base64
import io
import json
import secrets
from contextlib import asynccontextmanager, suppress
from dataclasses import dataclass
from pathlib import Path
from time import monotonic

REVIEW_SECONDS = 30
CHECK_SECONDS = 1
CHECK_DELAYS = (.18, .32, .55)
RESULTS = {
    "verified": "The view scrolled.",
    "busy": "Finish the current Freefall step first.",
    "denied": "No action taken. Check the linked chat and scroll permission.",
    "declined": "Scroll cancelled.",
    "expired": "The preview expired. Nothing was sent.",
    "changed": "The target changed. Nothing was sent.",
    "cancelled": "Scroll cancelled.",
    "unavailable": "No current Freefall view. Check sharing and the selected mode.",
    "simulated": "Practice only. Freefall simulated the scroll.",
    "unconfirmed": "Freefall accepted the scroll, but I couldn’t verify movement. Check the view.",
    "unknown": "Delivery is uncertain. Check the view before enabling scroll again.",
}


@asynccontextmanager
async def stock_client(brain, python):
    """Launch only the packaged FastMCP implementation, bound to the linked app."""
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    if not brain or not brain.endpoint:
        raise ConnectionError("No connected Freefall session")
    path, pid = brain.endpoint
    server = Path(__file__).with_name("freefall_mcp.py")
    params = StdioServerParameters(
        command=str(python), args=["-IB", str(server), str(path), str(pid)],
        env={"HOME": str(Path.home()), "PATH": "/usr/bin:/bin"})
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as client:
            async with asyncio.timeout(8):
                await client.initialize()
                if not {"freefall_act", "freefall_observe", "freefall_stop"} <= {
                        tool.name for tool in (await client.list_tools()).tools}:
                    raise ConnectionError("Incompatible Freefall MCP")
            yield client


def failed(result):
    return getattr(result, "is_error", getattr(result, "isError", True))


@dataclass
class View:
    mode: str
    seq: int
    size: tuple
    pixels: object
    preview: str

    def same(self, other):
        from PIL import ImageChops, ImageStat

        if self.mode != other.mode or self.size != other.size or self.seq >= other.seq:
            return False
        # Allow slight JPEG noise. A changed control at the destination matters
        # even when its effect on the entire display is minute.
        diff = ImageChops.difference(self.pixels, other.pixels)
        return ImageStat.Stat(diff).mean[0] < 1.8 and diff.crop((66, 42, 94, 78)).getextrema()[1] < 32

    def moved(self, other, direction):
        from PIL import ImageChops, ImageStat

        if self.mode != other.mode or self.size != other.size or self.seq >= other.seq:
            return False
        a, b = self.pixels, other.pixels
        if direction == "up":
            a, b = b, a
        # Match content, not frame counters or generic pixel changes. An
        # unrelated redraw, blank area or ambiguous displacement is inconclusive.
        def error(shift):
            top, bottom = max(0, -shift), min(120, 120-shift)
            x = a.crop((20, top+shift, 140, bottom+shift))
            y = b.crop((20, top, 140, bottom))
            return ImageStat.Stat(ImageChops.difference(x, y)).mean[0]

        baseline = error(0)
        if baseline < 5:
            return False
        best = min(error(n) for n in range(2, 85))
        if best >= baseline * .52:
            return False
        return best < min(error(-n) for n in range(2, 85)) * .8


async def observe(client, preview=False):
    async with asyncio.timeout(4):
        reply = await client.call_tool("freefall_observe", {})
    if failed(reply):
        raise ConnectionError
    metadata, image = reply.content
    data = json.loads(metadata.text)
    if (metadata.type != "text" or image.type != "image" or len(image.data) > 12_000_000
            or data.get("mode") not in ("background", "drive", "dry-run")
            or type(data.get("seq")) is not int or data["seq"] < 1):
        raise ValueError("Unsupported view")
    if any(row["state"] in ("active", "queued") for row in data["tasks"]):
        raise BlockingIOError
    return await asyncio.to_thread(decode, image.data, data["mode"], data["seq"], preview)


def decode(data, mode, seq, preview):
    from PIL import Image

    with Image.open(io.BytesIO(base64.b64decode(data, validate=True)), formats=["JPEG"]) as src:
        width, height = src.size
        if min(width, height) < 64 or width * height > 16_000_000:
            raise ValueError("Unsupported display size")
        clip = ""
        pixels = src.convert("L").resize((160, 120), Image.Resampling.BILINEAR)
        if preview:
            src.thumbnail((600, 366))
            buf = io.BytesIO()
            src.save(buf, format="JPEG", quality=78)
            clip = base64.b64encode(buf.getvalue()).decode("ascii")
        return View(mode, seq, (width, height), pixels, clip)


class ScrollGate:
    """One per linked app. Only its native panel may grant or confirm a step."""

    def __init__(self, client, display, scope):
        self.client, self.display, self.scope = client, display, scope
        self.seen = set()
        self.enabled = False
        self.cancel = self.pending = None

    def revoke(self):
        if self.cancel:
            self.cancel.set()
        if self.pending:
            self.resolve(self.pending[0], False)

    def enable(self, enabled):
        self.enabled = enabled is True
        if not self.enabled:
            self.revoke()

    def resolve(self, nonce, approved):
        if self.pending and nonce == self.pending[0] and not self.pending[1].done():
            self.pending[1].set_result(approved is True)

    async def confirm(self, kind, seconds, **fields):
        nonce = secrets.token_hex(16)
        future = asyncio.get_running_loop().create_future()
        self.pending = nonce, future
        try:
            async with asyncio.timeout(seconds):
                await self.display(op=kind, nonce=nonce, **fields)
                return await future
        finally:
            self.pending = None

    async def request(self, cid, direction, scope):
        if (not self.enabled or not scope or self.scope() != scope or direction not in ("up", "down")
                or not isinstance(cid, str) or not 1 <= len(cid) <= 256
                or cid in self.seen or len(self.seen) >= 256):
            return "denied"
        self.seen.add(cid)
        if self.cancel:
            return "busy"
        stop = self.cancel = asyncio.Event()
        sent = False
        result = "unavailable"

        def valid():
            return self.enabled and not stop.is_set() and self.scope() == scope

        try:
            async with self.client() as client:
                if not valid():
                    return "cancelled"
                view = await observe(client, True)
                if not valid():
                    return "cancelled"
                start = monotonic()
                if not await self.confirm("review", REVIEW_SECONDS, direction=direction,
                                          preview=view.preview, mode=view.mode, scope=scope):
                    return "declined" if valid() else "cancelled"
                if not valid():
                    return "cancelled"
                # Freefall may still be serving the frame used for the preview.
                # Allow the local review window to close. Never approve a frame
                # twice or wait past the first changed view for a better match.
                for delay in CHECK_DELAYS:
                    await asyncio.sleep(delay)
                    if not valid():
                        return "cancelled"
                    current = await observe(client)
                    if current.seq != view.seq:
                        break
                else:
                    return "changed"
                if not valid() or not view.same(current):
                    return "changed"
                if not await self.confirm("recheck", CHECK_SECONDS, scope=scope):
                    return "changed"
                if not valid() or monotonic() - start >= REVIEW_SECONDS:
                    return "expired"
                w, h = current.size
                dy = 360 if direction == "down" else -360
                line = f"scroll {w//2} {h//2} 0 {dy}"
                sent = True
                result = await execute(client, line, stop)
                if result == "accepted":
                    result = "unconfirmed"
                    for delay in CHECK_DELAYS:
                        await asyncio.sleep(delay)
                        if not valid():
                            break
                        updated = await observe(client)
                        if valid() and await asyncio.to_thread(current.moved, updated, direction):
                            result = "verified"
                            break
            return result
        except Exception as exc:
            # The MCP stdio context wraps review timeouts in nested task groups.
            while isinstance(exc, ExceptionGroup) and len(exc.exceptions) == 1:
                exc = exc.exceptions[0]
            if sent:
                result = "unknown"
            elif isinstance(exc, BlockingIOError):
                result = "busy"
            elif isinstance(exc, TimeoutError):
                result = "expired"
            return result
        finally:
            if sent and result not in ("verified", "simulated"):
                self.enabled = False
            self.cancel = None


async def execute(client, line, stop):
    if stop.is_set():
        return "cancelled"
    action = asyncio.create_task(client.call_tool("freefall_act", {"lines": [line]}))
    interrupt = asyncio.create_task(stop.wait())
    try:
        await asyncio.wait((action, interrupt), timeout=12, return_when=asyncio.FIRST_COMPLETED)
        if not action.done() or stop.is_set():
            return "unknown"
        receipt = action.result()
        body = getattr(receipt, "structured_content", None) or getattr(receipt, "structuredContent", None)
        if failed(receipt) or not isinstance(body, dict):
            return "unknown"
        values = body.get("result")
        if values in (["dry-run"], [line+" (ok, simulated)"]):
            return "simulated"
        return "accepted" if values == [line+" (ok)"] else "unknown"
    finally:
        if not action.done():
            # The pinned adapter refuses stop unless this action is in flight.
            with suppress(Exception):
                await asyncio.wait_for(client.call_tool("freefall_stop", {}), 2)
        action.cancel()
        interrupt.cancel()
        await asyncio.gather(action, interrupt, return_exceptions=True)
