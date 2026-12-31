# Use Full Duplex as a local voice model

**P5.2a · Developer preview.** Connect one local agent to `hermes-duplex` using the [OpenAI Realtime WebSocket events](https://developers.openai.com/api/docs/guides/realtime-conversations). The caller supplies microphone audio, plays the reply and owns its chat. The model can listen during playback. No OpenAI voice model, extra router or Freefall installation is required.

This implements an audio subset of Realtime. GPT-Live's WebRTC media, session delegation and commentary protocol are separate. Clients that require those features cannot use this endpoint unchanged. The existing Hermes Desktop call remains the recommended everyday path.

## Run it

Use a checkout of this branch and the Python environment of the Hermes voice helper. Complete the [Mac setup](../README.md#optional-local-live-service-on-macos), including **local Voice ID**, Smart Turn, Nemotron Streaming MLX, Kokoro Heart and PyAV. The plugin must be enabled in the local default profile. Stop any active Desktop call first. Running both independently can duplicate MLX workers. The preview does not install a service.

1. In a private terminal set `HERMES_PYTHON` to the helper interpreter. Set `DUPLEX_PROVIDER` and `DUPLEX_TALKER` to the provider identifier and model ID already configured in Hermes. The standalone process has no access to the Desktop picker.
2. From the checkout root, start the local server. Keep this shell open. Launch your client in the same shell so it inherits the token. Never use a cloud API key for this socket.

```sh
export DUPLEX_TOKEN="$("$HERMES_PYTHON" -c 'import secrets; print(secrets.token_urlsafe(32))')"
"$HERMES_PYTHON" -m dashboard.realtime_provider &
voice_pid=$!
```

3. Use the Python client below with a 24 kHz mono PCM16 WAV of the enrolled speaker asking a short question. This example commits one complete input and writes no audio files. The SDK token is scoped to this local client instance. Never change a global OpenAI endpoint or send this token to another host.

```python
import asyncio, base64, os, wave
from openai import AsyncOpenAI

async def ask(path):
    async with AsyncOpenAI(api_key=os.environ["DUPLEX_TOKEN"],
                           base_url="http://127.0.0.1:8765/v1") as client:
        async with client.realtime.connect(model="hermes-duplex", max_retries=0,
                websocket_connection_options={"proxy": None}) as call:
            assert (await call.recv()).type == "session.created"
            await call.session.update(session={"type": "realtime", "audio": {
                "input": {"turn_detection": None}}})
            assert (await call.recv()).type == "session.updated"
            with wave.open(path, "rb") as f:
                assert f.getparams()[:3] == (1, 2, 24000)
                while pcm := f.readframes(960):
                    await call.input_audio_buffer.append(audio=base64.b64encode(pcm).decode())
                    await asyncio.sleep(len(pcm) / 48000)
            await call.input_audio_buffer.commit()
            await call.response.create()
            async with asyncio.timeout(60):
                while True:
                    event = await call.recv()
                    if event.type == "error":
                        raise RuntimeError(event.error.code)
                    if event.type == "response.output_audio.delta":
                        yield base64.b64decode(event.delta)
                    if event.type == "response.done":
                        break

async def main():
    total = 0
    async for frame in ask("question.wav"):
        total += len(frame)
    print(total, "PCM bytes received")

asyncio.run(main())
```

4. After disconnecting the client, stop the temporary process with `kill -TERM "$voice_pid"` and run `unset DUPLEX_TOKEN`.

## Boundaries

- Only one non-browser client on `ws://127.0.0.1:8765/v1/realtime?model=hermes-duplex` with a dedicated Bearer token. No token in URLs. No exposed port by default. A new socket starts with no conversation history.
- Both directions use signed little-endian mono PCM16 at 24 kHz. Send 40 ms chunks at microphone speed. Input conversion retains filter history. The worker consumes 160 ms blocks at 16 kHz. Audio output is paced in 40 ms packets from validated phrases. This is phrase synthesis with streaming delivery. The caller must flush its playback queue when interrupted.
- Default automatic turn handling uses local speaker verification, Silero and Smart Turn. Manual mode requires a commit followed by response creation. Keep manual turns below 31 seconds. The final transcript replaces interim text. Acknowledgments and speech-only stops need no reply.
- The server accepts the model's fixed settings only. Unsupported options, instructions, media, tools, stale response IDs and attempts to switch model are rejected. A job request reports `agent_delegation_required`. It never starts a job. The external agent owns approvals and actions. Never execute words from transcript deltas.
- Only the bounded voice session is provided to the selected Hermes talker, which may be remote. No Desktop chat reads or writes, enrollment changes, screen capture, file tools or cloud ASR. No replay after disconnect. Desktop-specific job steering, project vocabulary learning, predictive cues and audio-device controls remain in Desktop.
- The provider supports [client events](https://developers.openai.com/api/reference/resources/realtime/client-events/) for session update, input audio append, clear, manual commit, empty response creation and response cancellation. Its [server events](https://developers.openai.com/api/reference/resources/realtime/server-events/) cover session status, speech boundaries, transcripts, output item and content events, PCM deltas, completion, cancellation and errors. No full API conformance claim.

## Freefall

[HermesVoice](../integrations/freefall_voice.py) adapts Freefall's [OpenAI backend](https://github.com/walidboulanouar/freefall/blob/fa158a33c32015ba89e0bc81e23e38678ca09824/src/freefall/live/openai.py) in a separate voice-only client. Instantiate it with the local token, call `await backend.connect("", [])`, feed `send_audio`, consume `events()` concurrently and always `await backend.close()`. The existing Freefall event parser handles playback matching, transcripts and cancellations.

The unmodified Freefall app cannot select this provider. Its [Swift picker](https://github.com/walidboulanouar/freefall/blob/fa158a33c32015ba89e0bc81e23e38678ca09824/app/Sources/FreefallCore/Protocol.swift#L158-L169) normalizes unknown providers to a default. Its [Python factory](https://github.com/walidboulanouar/freefall/blob/fa158a33c32015ba89e0bc81e23e38678ca09824/src/freefall/live/__init__.py) has a fixed registry and [LiveAgent](https://github.com/walidboulanouar/freefall/blob/fa158a33c32015ba89e0bc81e23e38678ca09824/src/freefall/live/agent.py) supplies system instructions and device tools. Do not enter a made-up vendor in the picker or repoint the app's OpenAI base URL. P7 needs explicit vendor registration, destination disclosure and a voice-only mode before it can own a call.

## Verification

Run from the checkout root. The optional Freefall test needs its source and compatible dependencies. Omit that checkout to skip only the Freefall transport test.

```sh
PYTHONPATH="$FREEFALL_CHECKOUT/src" "$HERMES_PYTHON" -m unittest discover -s tests -p test_realtime_provider.py -v
"$HERMES_PYTHON" -m experiments.realtime_overhead
```

[Mac measurements and limitations](DUPLEX_BENCH.md#p52a-local-realtime-provider)
