"""Single-user, default-profile Live transport. No microphone or tool access."""

import asyncio
import hashlib
import hmac
import json
import os
import re
import secrets
import struct
from pathlib import Path

from websockets.asyncio.server import serve
from websockets.exceptions import ConnectionClosed

if __package__:
    from . import plugin_api as api
else:
    import plugin_api as api


HOME = Path.home() / ".hermes"
DATA = Path.home() / "Library/Application Support/Hermes/plugin-files/data/hermes-full-duplex"
HEADER = struct.Struct("!IIB")


async def authenticate(ws, key):
    # Prove both peers know the per-launch secret. Never put it in a URL.
    nonce = secrets.token_hex(32)
    await ws.send(nonce)
    salt, proof = json.loads(await ws.recv())
    if not re.fullmatch("[0-9a-f]{32}", salt):
        return False

    def sign(role):
        message = (role + ":" + nonce + salt).encode()
        return hmac.new(key.encode(), message, hashlib.sha256).hexdigest()

    if not hmac.compare_digest(proof, sign("client")):
        return False
    await ws.send(sign("server"))
    return True


def ready():
    api.require_enabled()
    if api.owner() != HOME:
        raise ValueError("Unexpected Hermes profile")
    return dict(profile="default", semantic=api.TURN_MODEL.is_file(), missing=[], mac=Path("/usr/bin/say").is_file(),
                predictive=api.LISTENER_MODEL.is_file(),
                nemotron=api.nemotron_ready(), speaker=api.SPEAKER_MODEL.is_file()
                and (api.VOICE_RUNTIME / "lib/sherpa_onnx").is_dir(),
                enrolled=api.voice_path().is_file(), reenroll=api.needs_enrollment())


async def session(ws, key):
    if ws.request.path != "/live":
        return await ws.close(1008)
    try:
        async with asyncio.timeout(5):
            if not await authenticate(ws, key):
                return await ws.close(1008)
    except (ConnectionClosed, ValueError, TypeError, TimeoutError):
        return await ws.close(1008)

    turn_id = None
    pending = set()

    async def respond(index, operation):
        try:
            result = {"id": index, "data": await operation}
        except api.HTTPException as exc:
            result = {"id": index, "error": str(exc.detail)}
        except Exception:
            result = {"id": index, "error": "Local voice request failed."}
        try:
            await ws.send(json.dumps(result))
        except ConnectionClosed:
            pass

    async def dispatch(action, data):
        nonlocal turn_id
        if action == "session.open" and data.get("profile") == "default":
            return await asyncio.to_thread(ready)
        if action == "turn.cancel":
            if turn_id and data.get("id") == turn_id:
                await release()
            return {}
        await asyncio.to_thread(api.require_enabled)
        if action == "session.warm":
            return await api.warm()
        if action == "turn.start" and data.get("asr") == "nemotron":
            result = await api.start(api.Start(**data))
            turn_id = result["id"]
            return result
        if action == "response.create":
            question = api.Question(**data)
            if question.native and not question.allow_delegate:
                return await asyncio.to_thread(api.reply, question)
        if action == "speech.create" and data.get("voice") == "mac":
            return await api.speak(api.Speech(**data))
        if action == "context.terms":
            return await asyncio.to_thread(api.chat_terms, api.TermRequest(**data))
        if action == "exchange.save":
            return await asyncio.to_thread(api.save_exchange, api.Exchange(**data))
        raise ValueError("Unsupported Live event")

    async def release():
        nonlocal turn_id
        turn = api.turns.get(turn_id)
        turn_id = None
        if turn:
            await turn.expire()

    try:
        async for frame in ws:
            if isinstance(frame, bytes):
                index, sequence, end = HEADER.unpack_from(frame)
                if not turn_id or end > 1:
                    break
                packet = api.Packet(id=turn_id, sequence=sequence, end=bool(end), audio="")
                await respond(index, api.feed_packet(packet, frame[HEADER.size:]))
                if end:
                    turn_id = None
                continue
            event = json.loads(frame)
            index, action, data = event["id"], event["type"], event["data"]
            if not isinstance(index, int) or not isinstance(data, dict):
                break
            # Keep turn operations ordered. A slow model must never block input.
            if action in ("response.create", "speech.create", "context.terms", "exchange.save"):
                if len(pending) >= 8:
                    await ws.send(json.dumps({"id": index, "error": "Live is busy."}))
                    continue
                task = asyncio.create_task(respond(index, dispatch(action, data)))
                pending.add(task)
                task.add_done_callback(pending.discard)
            else:
                await respond(index, dispatch(action, data))
    except (ConnectionClosed, KeyError, ValueError, TypeError, struct.error):
        pass
    finally:
        await release()
        if pending:
            await asyncio.gather(*pending, return_exceptions=True)


async def listen(key):
    return await serve(lambda ws: session(ws, key), "127.0.0.1", 0,
                       origins=["file://", "null"], compression=None,
                       max_size=65536, max_queue=8, close_timeout=2)


async def main():
    from dotenv import load_dotenv

    os.umask(0o077)
    os.environ["HERMES_HOME"] = str(HOME)
    load_dotenv(HOME / ".env", override=False)
    DATA.mkdir(mode=0o700, parents=True, exist_ok=True)
    key = secrets.token_hex(32)
    async with await listen(key) as server:
        port = server.sockets[0].getsockname()[1]
        tmp = DATA / ("live-" + secrets.token_hex(8))
        tmp.write_text(json.dumps(dict(port=port, key=key)))
        tmp.replace(DATA / "live.json")
        await server.serve_forever()


if __name__ == "__main__":
    asyncio.run(main())
