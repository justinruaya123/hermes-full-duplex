"""Opt-in Mac test of the managed Freefall client. No mic, capture or device actions."""
import asyncio
from pathlib import Path
import socket
import tempfile
from unittest.mock import patch

from dashboard import freefall_panel as panel, freefall_patch as build


def compile_fixture(work):
    adapt = build.adapt

    def test_entry(root):
        adapt(root)
        main = root / "FreefallApp/main.swift"
        fixture = Path(__file__).resolve().parents[1] / "tests/FreefallManagedTests.swift"
        prefix, marker, _ = main.read_text().partition("// MARK: - Entry")
        if not marker:
            raise ValueError("Freefall app entry point changed")
        main.write_text(prefix + fixture.read_text())

    app = work / "TestClient.app"
    with patch.object(build, "adapt", test_entry), \
            patch.object(build, "CLIENT_ID", "local.hermes.FreefallTest"):
        build.compile_copy(build.STOCK, app, build.identity(build.STOCK)[0])
    build.verify(app)
    return app / "Contents/MacOS/Freefall"


async def exercise(client, work):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    proc = await asyncio.create_subprocess_exec(
        client, work, f"ws://127.0.0.1:{port}/v1/session",
        stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
    )
    try:
        async with asyncio.timeout(55):
            proc.stdin.write(b"on\n")
            for expected in (b"off", b"on"):
                if await proc.stdout.readline() != b"hermes." + expected + b"\n":
                    raise RuntimeError("Missing or unexpected Live request")
                proc.stdin.write(expected + b"\n")
                if expected == b"off" and await panel.Brain(proc.pid).latest() is not None:
                    raise RuntimeError("Expected a fresh, empty Freefall session")
            if await proc.wait():
                raise RuntimeError(f"Managed client exited with code {proc.returncode}")
    finally:
        proc.stdin.close()
        if proc.returncode is None:
            proc.terminate()
            await proc.wait()
    print("Managed Qwen session verified. Live switched on, off and on with one speaker.")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as scratch:
        work = Path(scratch)
        asyncio.run(exercise(compile_fixture(work), work))
