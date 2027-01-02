"""External Freefall Live client. No app patches, vendor fallback or implicit desktop access."""
import asyncio
import json
import secrets
import shutil
from contextlib import asynccontextmanager
from dataclasses import dataclass
from time import monotonic

from freefall import instant
from freefall.providers.base import ProviderError

from dashboard.realtime_provider import HANDOFF, SCROLL
from .freefall_voice import HermesVoice


@dataclass(frozen=True)
class Target:
    """The host supplies the current consented target, or None after revocation."""
    profile: str
    chat: str
    window: str
    frame: str
    width: int
    height: int


class ScrollActions:
    """Optional, single-session MCP capability. Never act on a model's proposed text."""

    def __init__(self, mcp, target, approve):
        self.mcp, self.target, self.approve = mcp, target, approve
        self.seen = set()
        self.busy = self.closed = False

    async def request(self, cid, text):
        match = SCROLL.fullmatch(text)
        if not match:
            return None
        if self.closed or self.busy or not cid or cid in self.seen or len(self.seen) >= 256:
            return "denied"
        self.seen.add(cid)
        target = self.target()
        if (not isinstance(target, Target) or not all((target.profile, target.chat,
                target.window, target.frame)) or min(target.width, target.height) <= 0):
            return "denied"
        command = match[1].lower()
        plan = instant.plan(instant.match(command), target.width, target.height)
        # An upstream parser change cannot expand this grant.
        dy = 360 if command == "scroll down" else -360
        line = f"scroll {target.width//2} {target.height//2} 0 {dy}"
        if plan != [line]:
            return "denied"
        self.busy = True
        try:
            start = monotonic()
            if await self.approve(target, line) is not True:
                return "approval_required"
            if self.closed or monotonic()-start >= 30 or self.target() != target:
                return "denied"
            # Lose the capability on uncertain delivery, including cancellation.
            self.closed = True
            try:
                async with asyncio.timeout(10):
                    receipt = await self.mcp.call_tool("freefall_act", {"lines": [line]})
            except Exception:
                return "unknown"
            data = getattr(receipt, "structured_content", None) or getattr(receipt, "structuredContent", None)
            error = getattr(receipt, "is_error", getattr(receipt, "isError", True))
            result = data.get("result") if isinstance(data, dict) else None
            simulated = result in (["dry-run"], [line + " (ok, simulated)"])
            if error or not (simulated or result == [line + " (ok)"]):
                return "unknown"
            self.closed = False
            return "dry-run" if simulated else "ok"
        finally:
            self.busy = False


@asynccontextmanager
async def stock_scroll_actions(target, approve, executable="freefall"):
    """Keep the stock server and its SDK in their own stdio process."""
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    if executable == "freefall" and not shutil.which(executable):
        from dashboard.freefall_panel import BRAIN
        if not BRAIN.is_file():
            raise ProviderError("Install Freefall or supply its CLI path.")
        params = StdioServerParameters(command=str(BRAIN), args=["-IB", "-m", "freefall", "mcp"])
    else:
        params = StdioServerParameters(command=executable, args=["mcp"])
    async with stdio_client(params) as (reader, writer):
        async with ClientSession(reader, writer) as mcp:
            await mcp.initialize()
            tools = await mcp.list_tools()
            if not any(t.name == "freefall_act" for t in tools.tools):
                raise ProviderError("This server does not advertise freefall_act.")
            actions = ScrollActions(mcp, target, approve)
            try:
                yield actions
            finally:
                actions.closed = True


def hermes_worker(provider, model, *, on_result=None):
    """Use the configured Hermes lifecycle with no tools, memory or chat writes."""
    from dashboard import plugin_api as api

    home = api.owner()

    def check_profile():
        if api.owner() != home:
            raise PermissionError("The Hermes profile changed. Reconnect first.")
        api.require_enabled()

    async def ask(text):
        await asyncio.to_thread(check_profile)
        request = api.Work(provider=provider, model=model, goal=text, dispatch="explicit",
                           nonce=secrets.token_hex(12), chat="companion-" + secrets.token_hex(12))
        state = await asyncio.to_thread(api.launch, request)
        while state["state"] in ("starting", "running", "stopping"):
            await asyncio.sleep(.2)
            state = await asyncio.to_thread(api.progress, request)
        await asyncio.to_thread(check_profile)
        if state["state"] != "completed" or not state["result"]:
            raise ProviderError("Hermes could not finish the task.")
        result = state["result"]
        if on_result:
            # The host owns the durable result even if the speaker disconnects.
            await on_result(state["id"], result)
            lead = result.partition("\n")[0]
            if lead.startswith("Finding: ") and lead[9:].strip():
                return lead[9:].strip()[:1500]
        return result.removeprefix("Finding: ").strip()[:1500]

    return ask


class HermesCompanion(HermesVoice):
    """Pump stock Live events while one host-owned request is outstanding."""

    def __init__(self, token, ask, *, port=8765, actions=None):
        super().__init__(token, port)
        self.ask, self.actions = ask, actions
        self.pending = None

    async def connect(self, system, tools):
        await super().connect(system, tools)
        try:
            async with asyncio.timeout(5):
                await self._send({"type": "session.update", "session": {"tools": [HANDOFF]}})
                ack = json.loads(await self._ws.recv())
                if ack["type"] != "session.updated" or ack["session"]["tools"] != [HANDOFF]:
                    raise ProviderError("Local voice provider did not accept delegation.")
        except BaseException:
            await self.close()
            raise

    async def _answer(self, ws, cid, text):
        try:
            action = await self.actions.request(cid, text) if self.actions else None
            if action is None and SCROLL.fullmatch(text):
                state, reply = "failed", "Computer use is off."
            elif action is None:
                state, reply = "completed", await self.ask(text)
            else:
                state, reply = {
                    "ok": ("completed", "Freefall accepted the scroll."),
                    "dry-run": ("completed", "Freefall simulated the scroll."),
                    "approval_required": ("approval_required", "The scroll needs approval in the app."),
                    "denied": ("failed", "The scroll was blocked."),
                    "unknown": ("failed", "I couldn't confirm the scroll. Check the window before retrying.")
                }[action]
            if not isinstance(reply, str) or not reply.strip() or len(reply) > 1500:
                raise ValueError
        except Exception:
            state, reply = "failed", "I couldn't confirm the result. Please check the task."
        if self._ws is ws:
            try:
                await self._send({"type": "conversation.item.create", "item": {
                    "type": "function_call_output", "call_id": cid,
                    "output": json.dumps({"state": state, "text": reply})}})
                await self._send({"type": "response.create"})
            except Exception:
                await ws.close()

    async def events(self):
        transcript = call = None
        seen = set()
        async for event in super().events():
            if event.kind == "transcript_in" and event.final:
                transcript = event.text
            elif event.kind == "tool_call":
                if (not transcript or event.name != HANDOFF["name"] or event.args != {"text": transcript}
                        or call or not event.call_id or event.call_id in seen or len(seen) >= 256):
                    raise ProviderError("Unbound or duplicate request.")
                call = event.call_id
                continue  # No second tool dispatcher in the host.
            elif event.kind in ("interrupted", "error", "closed", "transcript_failed"):
                transcript = call = None
            elif event.kind == "turn_complete" and call:
                if self.pending and not self.pending.done():
                    raise ProviderError("Another request is still running.")
                seen.add(call)
                self.pending = asyncio.create_task(self._answer(self._ws, call, transcript))
                transcript = call = None
            yield event

    async def close(self):
        if self.actions:
            self.actions.closed = True
        if self.pending:
            self.pending.cancel()
            await asyncio.gather(self.pending, return_exceptions=True)
            self.pending = None
        await super().close()
