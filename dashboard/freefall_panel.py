"""Local Freefall link. Only the native Mac panel can approve device input."""
import asyncio
import json
import os
import subprocess
import tempfile
from pathlib import Path

if __package__:
    from .freefall_actions import RESULTS, ScrollGate, stock_client
    from .freefall_mcp import control
    from . import freefall_patch
else:
    from freefall_actions import RESULTS, ScrollGate, stock_client
    from freefall_mcp import control
    import freefall_patch

BUNDLE = Path("/Applications/Freefall.app")
BRAIN = BUNDLE / "Contents/Resources/brain/python/bin/python3"
PANEL = Path.home() / ".hermes/voice/freefall-panel"
_slot = asyncio.Lock()


def frame(data):
    if not isinstance(data, dict):
        return None
    state, text, index = data.get("state"), data.get("text"), data.get("id")
    if (state not in ("Hidden", "Listening", "Transcribing", "Speaking", "Thinking")
            or type(index) is not int or not 0 < index < 2**53 or not isinstance(text, str)):
        return None
    result = {"state": state, "id": index, "text": "" if state == "Hidden" else text[:240]}
    if isinstance(data.get("live"), bool):
        result["live"] = data["live"]
    return result


async def practice(client):
    tools = await client.list_tools()
    if not any(tool.name == "freefall_act" for tool in tools.tools):
        raise ValueError("Freefall action tool unavailable")
    line = "scroll 320 200 0 360"
    result = await client.call_tool("freefall_act", {"lines": [line]})
    data = getattr(result, "structured_content", None) or getattr(result, "structuredContent", None)
    if (getattr(result, "is_error", getattr(result, "isError", True))
            or not isinstance(data, dict)
            or data.get("result") not in (["dry-run"], [line + " (ok, simulated)"])):
        raise ValueError("Expected an explicit simulation receipt")


async def check_stock(simulate=False):
    """Empty HOME isolates the MCP server from every live Freefall control socket."""
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    with tempfile.TemporaryDirectory(dir="/tmp") as home:
        params = StdioServerParameters(command=str(BRAIN), args=["-IB", "-m", "freefall", "mcp"],
                                       env={"HOME": home, "PATH": "/usr/bin:/bin"})
        async with asyncio.timeout(20):
            async with stdio_client(params) as (reader, writer):
                async with ClientSession(reader, writer) as client:
                    await client.initialize()
                    if simulate:
                        await practice(client)
                    elif not {"freefall_act", "freefall_stop", "freefall_tasks"} <= {
                            t.name for t in (await client.list_tools()).tools}:
                        raise ValueError("Incompatible Freefall server")


def latest_task(rows, *, identify=False):
    """Only manually created/reactivated tasks. Never copy notes or model steps."""
    if not isinstance(rows, list):
        raise ValueError("Unexpected Freefall task list")
    tasks = (row for row in rows if isinstance(row, dict) and row.get("origin") == "user"
             and type(row.get("task_id")) is int)
    task = max(tasks, key=lambda row: row["task_id"], default=None)
    if task is None:
        return None
    status = task.get("outcome") or task.get("state")
    if status not in ("active", "queued", "completed", "needs_input", "stopped"):
        raise ValueError("Unknown Freefall task status")
    title = task.get("title")
    if not isinstance(title, str) or not title.strip():
        raise ValueError("Missing Freefall task title")
    text = " ".join(title.split())
    return {**({"ref": str(task["task_id"])} if identify else {}),
            "title": text if len(text) <= 500 else text[:499] + "…",
            "status": status.replace("_", " ")}


def brain_socket(app_pid, root):
    """Discover the linked Mac app's brain even if its default port was busy."""
    def output(*args):
        try:
            return subprocess.check_output(args, text=True, timeout=1, stderr=subprocess.DEVNULL)
        except subprocess.SubprocessError as exc:
            raise ConnectionError("Freefall brain unavailable") from exc

    children = output("/usr/bin/pgrep", "-P", str(app_pid)).split()
    if not children:
        raise ConnectionError("Freefall is starting")
    files = output("/usr/sbin/lsof", "-nP", "-a", "-U", "-Fpn", "-p", ",".join(children))
    matches = set()
    pid = None
    for line in files.splitlines():
        if line.startswith("p"):
            pid = line[1:]
        elif line.startswith("n") and pid in children:
            path = Path(line[1:])
            if path.parent == root and path.match("control-*.sock"):
                matches.add((path, int(pid)))
    if len(matches) != 1:
        raise ConnectionError("Expected one connected Freefall brain")
    return matches.pop()


async def query_tasks(path, pid):
    return await control(path, pid, "tasks")


class Brain:
    """Keep the linked parent, never a guessed port or a fallback session."""

    def __init__(self, pid, root=None):
        self.pid = pid
        self.root = root or Path.home() / ".freefall"
        self.endpoint = None

    async def latest(self):
        try:
            async with asyncio.timeout(4):
                if self.endpoint is None:
                    self.endpoint = await asyncio.to_thread(brain_socket, self.pid, self.root)
                rows = await query_tasks(*self.endpoint)
                task = latest_task(rows, identify=True)
                if task:
                    task["ref"] = f"{self.endpoint[1]}-{task['ref']}"
                return task
        except Exception:
            self.endpoint = None
            raise


async def read_task(app_pid, root=None):
    if type(app_pid) is not int or app_pid <= 1:
        raise ConnectionError("No linked app")
    task = await Brain(app_pid, root).latest()
    if task:
        task.pop("ref")
    return task


def index(value):
    return type(value) is int and 0 < value < 2**53


def text(value, limit):
    if not isinstance(value, str):
        return ""
    return "".join(c for c in value[:limit] if c.isprintable() or c == "\n").strip()


class Companion:
    """One native panel. A focused Desktop window owns its controls at a time."""

    def __init__(self, proc):
        self.proc = proc
        self.running = self.ws = self.scope = self.kind = self.app_pid = self.brain = None
        self.sessions = set()
        self.step = None
        self.gate = ScrollGate(lambda: stock_client(self.brain, BRAIN), self.display, lambda: self.scope)
        self.seen = 0
        self.auto = False
        self.activity = None
        self.managed = False
        self.last_request = 0
        self.wake = asyncio.Event()
        self.done = asyncio.Event()
        self.output = asyncio.Lock()

    async def display(self, **payload):
        async with self.output:
            self.proc.stdin.write(json.dumps(payload, ensure_ascii=False).encode() + b"\n")
            await self.proc.stdin.drain()

    async def tell(self, event, **payload):
        if self.ws:
            await self.ws.send(json.dumps(dict(event=event, **payload)))

    async def step_status(self, status, *, chat=False):
        data = dict(scope=self.scope, status=status, enabled=self.gate.enabled,
                    text=RESULTS.get(status, "Preparing the preview…" if status == "pending" else ""))
        await self.display(op="step", **data)
        await self.tell("step", chat=chat, **data)

    async def perform(self, call, direction, scope):
        try:
            await self.step_status("pending")
            if self.abandoned or self.done.is_set() or scope != self.scope:
                status = "cancelled"
            else:
                status = await self.gate.request(call, direction, scope)
            if self.scope == scope and not self.done.is_set():
                # A chat tool already returns this result to the native turn.
                await self.step_status(status, chat=call.startswith("tool:"))
            elif self.scope and not self.done.is_set() and not self.gate.enabled:
                await self.step_status("off")
            return status
        finally:
            self.step = None

    def start(self, call, direction):
        if (self.step or not self.gate.enabled or self.done.is_set()
                or not self.scope or direction not in ("up", "down")):
            return None
        self.abandoned = False
        self.step = asyncio.create_task(self.perform(call, direction, self.scope))
        return self.step

    async def read(self, session):
        if session not in self.sessions or not self.brain or self.done.is_set():
            return {"status":"denied"}
        scope = self.scope
        try:
            task = await self.brain.latest()
        except (OSError, ValueError, subprocess.SubprocessError):
            return {"status":"offline"}
        if self.scope != scope or self.done.is_set():
            return {"status":"denied"}
        if not task:
            return {"status":"empty"}
        return {"title":task["title"], "status":task["status"]}

    async def tool(self, session, call, direction):
        if (not self.gate.enabled or session not in self.sessions or not call or len(call)>200
                or not call.isprintable() or direction not in ("up", "down")):
            return "denied"
        task = self.start("tool:" + call, direction)
        if not task:
            return "busy"
        try:
            return await asyncio.shield(task)
        except asyncio.CancelledError:
            if self.step is task:
                self.abandoned = True
                self.gate.revoke()
            raise

    async def stop_steps(self):
        self.gate.enable(False)
        await self.step_status("cancelled" if self.step else "off")

    async def refresh(self):
        scope = self.scope
        if not self.brain or not scope:
            return
        try:
            change = dict(task=await self.brain.latest(), offline=False)
        except (OSError, ValueError, subprocess.SubprocessError):
            change = dict(task=None, offline=True)
        if scope != self.scope or change == self.activity:
            return
        self.activity = change
        await self.tell("activity", scope=scope, **change)
        if scope == self.scope:
            await self.display(op="activity", scope=scope, offline=change["offline"])

    async def poll(self):
        while True:
            self.wake.clear()
            await self.refresh()
            status = ((self.activity or {}).get("task") or {}).get("status")
            try:
                await asyncio.wait_for(self.wake.wait(), 1 if status in ("active", "queued") else 3)
            except TimeoutError:
                pass

    async def from_desktop(self, ws):
        async for raw in ws:
            if self.ws is not ws or not isinstance(raw, str) or len(raw) > 8192:
                return
            packet = json.loads(raw)
            if not isinstance(packet, dict):
                return
            op = packet.get("op")
            if op == "latest_task":
                key = packet.get("id")
                if not self.app_pid or not index(key):
                    return
                reply = dict(id=key)
                try:
                    reply["task"] = await read_task(self.app_pid)
                except (OSError, ValueError, subprocess.SubprocessError):
                    reply["error"] = True
                if self.ws is ws:
                    await self.tell("task", **reply)
            elif op == "focus" and self.app_pid and index(packet.get("scope")):
                self.gate.revoke()
                self.scope = packet["scope"]
                self.last_request = 0
                self.sessions = {v for v in (text(packet.get("chat"), 256),
                                             text(packet.get("stored"), 256)) if v and v != "new"}
                self.activity = None
                await self.display(op="focus", scope=self.scope, label=text(packet.get("label"), 80))
                await self.tell("auto", scope=self.scope, enabled=self.auto)
                await self.step_status("ready" if self.gate.enabled else "off")
                self.wake.set()
            elif op in ("context", "navigate"):
                if not self.managed or not self.scope or packet.get("scope") != self.scope:
                    continue
                if op == "context":
                    await self.display(op=op, scope=self.scope, text=text(packet.get("text"), 720))
                    continue
                key = packet.get("id")
                words = text(packet.get("text"), 400)
                if (not index(key) or key <= self.last_request or not words
                        or words != packet.get("text") or "\n" in words):
                    continue
                self.last_request = key
                await self.display(op=op, scope=self.scope, text=words, id=key)
            elif op in ("scroll", "stopSteps"):
                if not self.scope or self.scope != packet.get("scope"):
                    continue
                if op == "stopSteps":
                    await self.stop_steps()
                elif index(packet.get("id")):
                    self.start(f"voice:{self.scope}:{packet['id']}", packet.get("direction"))
            else:
                update = frame(packet)
                if not update:
                    return
                await self.display(**update)

    async def receive(self):
        while line := await self.proc.stdout.readline():
            msg = json.loads(line)
            if not isinstance(msg, dict):
                return
            kind = msg.get("event")
            if kind == "prepare" and not self.kind and not self.managed:
                self.managed = True
                await self.tell("live", on=True)
                try:
                    build = asyncio.create_task(asyncio.to_thread(freefall_patch.ensure))
                    try:
                        async with asyncio.timeout(5):
                            await asyncio.shield(build)
                    except TimeoutError:
                        await self.tell("preparing")
                        await build
                    finally:
                        if not build.done():
                            build.cancel()
                except Exception:
                    await self.tell("error", reason="update")
                    return
                await self.display(op="launch")
            elif kind == "live" and self.managed and self.kind and isinstance(msg.get("on"), bool):
                await self.tell("live", on=msg["on"])
            elif kind in ("launched", "attached") and not self.kind:
                if not index(msg.get("pid")):
                    return
                self.app_pid = msg["pid"]
                self.brain = self.brain or Brain(self.app_pid)
                self.gate.enable(msg.get("previews"))
                self.auto = msg.get("auto") is True
                self.kind = kind
                if self.managed:
                    await self.tell(kind, pending=True)
                else:
                    await self.tell(kind)
            elif kind in ("cancel", "lost", "error", "unlink"):
                await self.tell(kind)
                return
            elif self.scope and self.scope == msg.get("scope") and index(msg.get("id")):
                key = msg["id"]
                if kind in ("interrupt", "endVoice"):
                    await self.tell(kind, id=key, scope=self.scope)
                    continue
                if key <= self.seen:
                    continue
                self.seen = key
                data = dict(id=key, scope=self.scope)
                if kind == "workspace" and self.managed and isinstance(msg.get("apps"), dict):
                    apps = {}
                    for group in ("front", "shared", "visible", "open"):
                        names = msg["apps"].get(group)
                        if isinstance(names, list):
                            apps[group] = [text(name, 40) for name in names[:8] if isinstance(name, str)]
                    await self.tell(kind, apps=apps, **data)
                elif kind == "receipt" and self.managed and msg.get("request") == self.last_request:
                    await self.tell(kind, request=self.last_request, status=text(msg.get("status"), 20), **data)
                elif kind == "enable":
                    self.gate.enable(msg.get("enabled"))
                    await self.step_status("ready" if self.gate.enabled else "off")
                elif kind == "decision":
                    self.gate.resolve(msg.get("nonce"), msg.get("approved"))
                elif kind == "emergency":
                    await self.stop_steps()
                elif kind == "scroll":
                    self.start(f"panel:{key}", msg.get("direction"))
                elif kind == "auto":
                    self.auto = msg.get("enabled") is True
                    await self.tell(kind, enabled=self.auto, **data)

    async def run(self):
        tasks = [asyncio.create_task(op()) for op in (self.receive, self.poll, self.done.wait)]
        try:
            await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
        finally:
            self.done.set()
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
            self.gate.enable(False)
            if self.step:
                await asyncio.gather(self.step, return_exceptions=True)
            self.proc.stdin.close()
            try:
                await asyncio.wait_for(self.proc.wait(), 4)
            except TimeoutError:
                self.proc.terminate()
                await self.proc.wait()

    async def serve(self, ws):
        previous = self.ws
        self.gate.revoke()
        self.sessions.clear()
        self.ws = ws
        self.scope = self.activity = None
        if self.running is None:
            self.running = asyncio.create_task(self.run())
        elif previous:
            await self.display(op="reset")
            await self.tell(self.kind)
            try:
                await previous.send(json.dumps({"event": "transfer"}))
            finally:
                await previous.close()
        reader = asyncio.create_task(self.from_desktop(ws))
        try:
            await asyncio.wait([self.running, reader], return_when=asyncio.FIRST_COMPLETED)
        finally:
            reader.cancel()
            await asyncio.gather(reader, return_exceptions=True)
            if self.ws is ws:
                self.done.set()
                await self.running
                self.ws = None


async def bridge(ws, proc):
    await Companion(proc).serve(ws)


_active = None


async def request(ws):
    """A tool asks for one review. Loss of its connection cancels that review."""
    status = "denied"
    try:
        raw = await asyncio.wait_for(ws.recv(), 3)
        data = json.loads(raw) if isinstance(raw, str) and len(raw) <= 1024 else None
        if (_active and isinstance(data, dict) and set(data) == {"session", "call", "direction"}
                and isinstance(data["session"], str) and isinstance(data["call"], str) and data["call"]):
            if data["direction"] is None:
                return await ws.send(json.dumps(await _active.read(data["session"])))
            action = asyncio.create_task(_active.tool(**data))
            closed = asyncio.create_task(ws.wait_closed())
            try:
                await asyncio.wait([action, closed], return_when=asyncio.FIRST_COMPLETED)
                if closed.done():
                    return
                status = action.result()
            finally:
                action.cancel()
                closed.cancel()
                await asyncio.gather(action, closed, return_exceptions=True)
    except (ValueError, TimeoutError):
        pass
    await ws.send(json.dumps(dict(status=status, text=RESULTS[status])))


async def connect(ws, follow=False):
    global _active
    if _slot.locked():
        return await ws.close(1008, "Freefall is connecting")
    async with _slot:
        if follow:
            current = _active
            if not current or not current.kind or current.done.is_set():
                return await ws.close(1008, "No active Freefall link")
        else:
            if _active:
                return await ws.close(1008, "Freefall is linked in another window")
            try:
                if not BRAIN.is_file() or not PANEL.is_file():
                    raise FileNotFoundError
                if ws.close_code is not None:
                    return
                proc = await asyncio.create_subprocess_exec(
                    str(PANEL), stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
                    env={"HOME": str(Path.home()), "PATH": "/usr/bin:/bin", "USER": os.getenv("USER", "")})
            except Exception:
                return await ws.close(1011, "Check Freefall and the local companion installation")
            current = _active = Companion(proc)
    try:
        await current.serve(ws)
    finally:
        if current is _active and current.done.is_set():
            _active = None


if __name__ == "__main__":
    asyncio.run(check_stock(simulate=True))
    print("Stock Freefall MCP returned an isolated simulation receipt.")
