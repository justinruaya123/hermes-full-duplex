"""Read a real stock Freefall task in a disposable home without launching the GUI."""
import asyncio
import os
import tempfile
from pathlib import Path

from dashboard.freefall_panel import BRAIN, read_task

# Use the installed brain's own task store, control server, and wire format.
# This process substitutes for its GUI parent. No capture or inference runs.
SERVER = """
import asyncio, sys
from freefall.server import Hub, Session, _start_unix_control, socket_path
from freefall.config import load_config

async def main():
    config = load_config()
    hub = Hub(config)
    async with await _start_unix_control(hub, socket_path(8766)):
        session = Session(config)
        hub.sessions.add(session)
        task = session.tasks.add('Compare these two options')
        session.user_tasks.add(task.id)
        session.tasks.add('Internal planner step')
        print('ready', flush=True)
        await asyncio.to_thread(sys.stdin.readline)

asyncio.run(main())
"""


async def main():
    with tempfile.TemporaryDirectory(dir="/tmp") as home:
        proc = await asyncio.create_subprocess_exec(
            str(BRAIN), "-IB", "-c", SERVER, env={"HOME": home, "PATH": "/usr/bin:/bin"},
            stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE)
        try:
            if await asyncio.wait_for(proc.stdout.readline(), 12) != b"ready\n":
                raise RuntimeError("Freefall test server failed to start")
            root = Path(home) / ".freefall"
            task = await read_task(os.getpid(), root)
            if task != {"status": "active", "title": "Compare these two options"}:
                raise RuntimeError("Unexpected task preview")
            try:
                await read_task(os.getppid(), root)
            except ConnectionError:
                print("Stock task read passed. Unlinked parent rejected.")
            else:
                raise RuntimeError("Unlinked parent accepted")
        finally:
            proc.stdin.close()
            try:
                await asyncio.wait_for(proc.wait(), 5)
            except TimeoutError:
                proc.kill()
                await proc.wait()


if __name__ == "__main__":
    asyncio.run(main())
