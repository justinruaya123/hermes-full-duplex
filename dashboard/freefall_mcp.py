"""Bind stock Freefall's stdio server to one already linked macOS brain."""
import asyncio
import base64
import io
import json
import os
import stat
import sys
from pathlib import Path
from time import monotonic


async def control(path, pid, op, **args):
    limit = (16 if op == "observe" else 1) << 20
    reader, writer = await asyncio.open_unix_connection(str(path), limit=limit)
    try:
        # macOS SOL_LOCAL / LOCAL_PEERPID. Don't send the token to a replacement.
        if writer.get_extra_info("socket").getsockopt(0, 2) != pid:
            raise ConnectionError("Freefall session changed")
        key = path.with_suffix(".token")
        meta = key.lstat()
        if (not stat.S_ISREG(meta.st_mode) or meta.st_uid != os.getuid()
                or meta.st_mode & 0o077 or meta.st_size > 256):
            raise ConnectionError("Check Freefall control token")
        token = key.read_text(encoding="ascii").strip()
        if not token.isalnum() or len(token) < 32:
            raise ConnectionError("Invalid Freefall control token")
        writer.write(json.dumps(dict(op=op, token=token, **args)).encode() + b"\n")
        await writer.drain()
        reply = json.loads(await reader.readline())
        if not isinstance(reply, dict) or "value" not in reply or "error" in reply:
            raise ConnectionError("Freefall session unavailable")
        return reply["value"]
    finally:
        writer.close()


class Pinned:
    """No default endpoint, offline fallback, mode changes or arbitrary commands."""

    def __init__(self, path, pid):
        self.path, self.pid = path, pid
        self.used = self.in_flight = False
        self.target = self.seq = None
        self.valid_until = 0

    async def close(self):
        self.valid_until = 0

    async def call(self, op, **args):
        if op == "observe" and not args:
            from PIL import Image

            self.valid_until = 0
            data = await control(self.path, self.pid, op)
            mode = data["mode"]
            states = [{"state": t["state"]} for t in data["tasks"]]
            with Image.open(io.BytesIO(base64.b64decode(data["jpeg"], validate=True)),
                            formats=["JPEG"]) as image:
                target = (mode, image.width // 2, image.height // 2)
            if self.target and self.target != target:
                raise ValueError("Freefall target changed")
            seq = data["seq"]
            if type(seq) is not int or seq < 1 or (self.seq and seq < self.seq):
                raise ValueError("Invalid frame sequence")
            if (self.target and seq > self.seq and mode in ("background", "drive", "dry-run")
                    and all(row["state"] not in ("active", "queued") for row in states)):
                self.valid_until = monotonic() + 2
            self.target, self.seq = target, seq
            return dict(mode=mode, tasks=states, seq=data["seq"], jpeg=data["jpeg"])
        if op == "act" and not self.used and self.target and monotonic() < self.valid_until:
            _, x, y = self.target
            if args in ({"lines": [f"scroll {x} {y} 0 {dy}"]} for dy in (360, -360)):
                self.used = self.in_flight = True
                try:
                    return await control(self.path, self.pid, op, **args)
                finally:
                    self.in_flight = False
        if op == "stop" and not args and self.in_flight:
            self.in_flight = False
            return await control(self.path, self.pid, op)
        raise ValueError("No matching Freefall request")


if __name__ == "__main__":
    from freefall.mcp import build

    build(bridge=Pinned(Path(sys.argv[1]), int(sys.argv[2]))).run(transport="stdio")
