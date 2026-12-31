"""Optional Freefall LiveBackend for a standalone, explicitly voice-only caller."""
import asyncio
import json

from freefall.live.openai import OpenAIRealtimeBackend
from freefall.providers.base import ProviderError
from websockets.asyncio.client import connect


class HermesVoice(OpenAIRealtimeBackend):
    """Reuse Freefall's PCM conversion, echo filter, captions and cancellation."""

    def __init__(self, token, port=8765):
        super().__init__("hermes-duplex", api_key=token, speak=True, transcribe="nemotron",
                         base_url=f"ws://127.0.0.1:{int(port)}/v1")
        self.name = "hermes:hermes-duplex"

    async def connect(self, system, tools):
        if self._ws or system or tools:
            raise ProviderError("Use an idle, voice-only session without tools or instructions.")
        self._cm = connect(self.url(), additional_headers={"Authorization": "Bearer " + self._key},
                           proxy=None, compression=None, open_timeout=5, close_timeout=1)
        self._ws = await self._cm.__aenter__()
        try:
            async with asyncio.timeout(5):
                data = json.loads(await self._ws.recv())
                if data["type"] != "session.created" or data["session"]["model"] != self.model:
                    raise ProviderError("Wrong local voice model.")
        except BaseException:
            await self.close()
            raise

    async def send_frame(self, frame, note=""):
        return False

    async def send_text(self, text):
        raise ProviderError("Voice-only provider.")

    async def send_tool_result(self, call_id, name, result):
        raise ProviderError("No tool channel on this provider.")

    async def close(self):
        try:
            await super().close()
        finally:
            if self._playback:
                self._playback.clear()
