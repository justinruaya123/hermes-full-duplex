# Use Full Duplex as a local voice model

**P5.2a–l · Developer preview.** Connect one local agent to `hermes-duplex` using the [OpenAI Realtime WebSocket events](https://developers.openai.com/api/docs/guides/realtime-conversations). The caller supplies microphone audio, plays the reply and owns its chat. The model can listen during playback. No OpenAI voice model, extra router or Freefall installation is required.

This implements an audio subset of Realtime. GPT-Live's WebRTC media, session delegation and commentary protocol are separate. Clients that require those features cannot use this endpoint unchanged. The existing Hermes Desktop call remains the recommended everyday path.

## Run it

Use a checkout of this branch and the Python environment of the Hermes voice helper. Complete the [Mac setup](../README.md#optional-local-live-service-on-macos), including **local Voice ID**, Smart Turn, Nemotron Streaming MLX, Kokoro Heart and PyAV. The plugin must be enabled in the local default profile. Stop any active Desktop call first. The two updated servers allow one active voice connection per local user in the same temporary directory. A second call is rejected. Running idle servers can still duplicate warm MLX workers. The preview does not install a service.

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

The optional [GPU recognizer](TITAN_ASR.md) is selected before server startup with `DUPLEX_ASR`. Use the model name advertised by the session for transcription settings. The speech output stays on this Mac.

## Optional local Nemotron settings

Set these independently **before starting the server**. Both default to off. They leave the Realtime wire format unchanged.

- `DUPLEX_TAGLISH=1` enables limited Taglish spelling help on the Mac. The underlying recognizer remains English.
- `DUPLEX_TAGLISH_CHECK=1` together with `DUPLEX_TAGLISH=1` adds a local pronunciation check on short, verified pauses with Nemotron. This requires faster-whisper and the cached multilingual `Systran/faster-whisper-base` model. Finalization never waits for a second decode.
- `DUPLEX_EARLY_REPLY=1` allows automatic turns to send provisional text and recent conversation to the configured Qwen provider during pauses. This can add one extra billable request per turn. Private drafts never issue tool calls. Speech waits for a verified final request with matching content and context. Manual commits use the ordinary reply path.

In Hermes Desktop use **Full Duplex → Help with Taglish spelling** or **Prepare answers during pauses** with local Nemotron. Early replies also require Voice ID, semantic turns, Qwen and Kokoro Heart. The [benchmarks](DUPLEX_BENCH.md#p53f-and-p53g) measure usable audio with the speaker muted.

## Project vocabulary and listening cues

Send a small vocabulary in an idle session. For example, this Python SDK call pins two names and an acronym.

```python
await call.session.update(session={"type": "realtime", "audio": {"input": {
    "transcription": {"model": "nemotron", "prompt": "Redis Cache, Bok Choy, ASR"}
}}})
```

Use at most 12 words across comma-separated entries. Up to two entries can be two-word names with both words capitalized. Each word in a pair needs 3–16 ASCII letters. Local Nemotron can bias the corresponding token sequence. A confirmed pair can also repair a fused name or a voicing error on the Mac. This adds no model call. Remote boosting also needs the operator’s [separate Titan opt-in](TITAN_ASR.md). Each starts with an ASCII letter and has 3–24 alphanumeric characters, or is a two-letter uppercase acronym. Instructions, paths and secret-like terms are rejected. Send an empty prompt to clear vocabulary. Pinned terms get priority. A completed exchange can contribute explicit spellings, acronyms, mixed-case names or names supported by both speakers. No chat import or extra model call. Use a new connection for a new project, since clearing vocabulary leaves conversation history intact. The local English pronunciation pass needs eSpeak NG. Clients should replace the displayed hypothesis with the completed transcript.

To opt in, install [Streaming Turn](PREDICTIVE_BACKCHANNELS.md) and set `DUPLEX_PREDICTIVE=1` before starting the server. Use automatic turns. Heart prepares “Hmm” and “Mm-hmm” asynchronously and rotates available clips. If the clip is still loading, the opportunity is skipped. A cue uses the normal audio events with `response.metadata.kind` set to `backchannel` and a null conversation ID. Keep sending speech and omit these responses from chat history and task routing. Drop any pending playback on cancellation. Task handoffs, replies and pauses take priority.

## Boundaries

- Only one non-browser client on `ws://127.0.0.1:8765/v1/realtime?model=hermes-duplex` with a dedicated Bearer token. No token in URLs. No exposed port by default. A new socket starts with no conversation history.
- Both directions use signed little-endian mono PCM16 at 24 kHz. Send 40 ms chunks at microphone speed. Input conversion retains filter history. The worker consumes 160 ms blocks at 16 kHz. Audio output is paced in 40 ms packets from validated phrases. This is phrase synthesis with streaming delivery. The caller must flush its playback queue when interrupted.
- Default automatic turn handling uses local speaker verification, Silero and Smart Turn. Manual mode requires a commit followed by response creation. Keep manual turns below 31 seconds. The final transcript replaces interim text. Acknowledgments and speech-only stops need no reply.
- The server accepts the model's fixed settings only. Unsupported options, instructions, media, arbitrary tools, stale response IDs and attempts to switch model are rejected. By default a job request reports `agent_delegation_required`. Only an opted-in host can dispatch work. The external agent owns approvals and actions. Never execute words from transcript deltas.
- Only the bounded voice session is provided to the selected Hermes talker, which may be remote. No Desktop chat reads or writes, enrollment changes, screen capture or file tools. Recognition is local unless the operator selects a private Titan endpoint. No replay after disconnect. Desktop-specific job steering, project vocabulary learning, predictive cues and audio-device controls remain in Desktop.
- The provider supports [client events](https://developers.openai.com/api/reference/resources/realtime/client-events/) for session update, input audio append, clear, manual commit, empty response creation and response cancellation. Its [server events](https://developers.openai.com/api/reference/resources/realtime/server-events/) cover session status, speech boundaries, transcripts, output item and content events, PCM deltas, completion, cancellation and errors. No full API conformance claim.

## Host handoff

**Operating instruction for a Live host**

> Answer the latest simple question directly, even while work is running. If the user asks for deeper work, hand Hermes the final request in the current project. Route a correction to its existing job. Keep listening. Mention a blocker or an important result once, in plain language, at the next pause. If the user says “Stop,” quiet the voice and leave work running. Require separate authorization for a device action. Only report success when the responsible system confirms it.

1. Enable exactly `[dashboard.realtime_provider.HANDOFF]` in `session.update.tools` before sending audio. The function is `delegate_to_agent` with a single `text` string. The default is voice-only. Keep credentials and scope out of model messages.
2. Wait for a completed response with one completed function call. Check its name, ID and exact argument text against the current verified final transcript. Ignore partial arguments. Bind the call to the current project and deduplicate **before** dispatch. Never use an ID supplied by the talker to choose a worker. A second work request while one is outstanding reports `handoff_busy`. Quick questions still work.
3. Run the host job asynchronously. Keep reading audio events. Return one `conversation.item.create` containing a `function_call_output` with that `call_id`. Its `output` string encodes JSON with exactly `state` and `text` (public text only, up to 1,500 characters). Supported states are `completed`, `failed`, `approval_required` and `cancelled`. For cancellation send empty text and omit response creation. Only the host can authorize or cancel work.
4. After `conversation.item.done`, request an empty `response.create` once. Automatic mode waits for any current verified input or reply. Spoken results are interruptible. A cancellation never replays a report. Reconnect on project change and discard late results. The worker remains the host’s responsibility.

## Freefall

[HermesVoice](../integrations/freefall_voice.py) adapts Freefall's [OpenAI backend](https://github.com/walidboulanouar/freefall/blob/fa158a33c32015ba89e0bc81e23e38678ca09824/src/freefall/live/openai.py) in a separate voice-only client. Instantiate it with the local token, call `await backend.connect("", [])`, feed `send_audio`, consume `events()` concurrently and always `await backend.close()`. The existing Freefall event parser handles playback matching, transcripts and cancellations.

The unmodified Freefall app cannot select this provider. Its [Swift picker](https://github.com/walidboulanouar/freefall/blob/fa158a33c32015ba89e0bc81e23e38678ca09824/app/Sources/FreefallCore/Protocol.swift#L158-L169) normalizes unknown providers to a default. Its [Python factory](https://github.com/walidboulanouar/freefall/blob/fa158a33c32015ba89e0bc81e23e38678ca09824/src/freefall/live/__init__.py) has a fixed registry and [LiveAgent](https://github.com/walidboulanouar/freefall/blob/fa158a33c32015ba89e0bc81e23e38678ca09824/src/freefall/live/agent.py) supplies system instructions and device tools. Do not enter a made-up vendor in the picker or repoint the app's OpenAI base URL. The Desktop bridge leaves the stock picker alone. Hermes owns the call.

### Mac Desktop companion

In **Settings → Plugins**, enable the Full Duplex Desktop plugin and the backend for your local profile. In **Settings → Voice → Conversation → Call Type**, select **Full Duplex**. Choose your microphone, output, talker and speech models there. On the integrated build, the composer has two adjacent controls.

| Control | What happens |
| --- | --- |
| **Talk to Hermes** | Join a new or running chat. When voice is active, the same button becomes **End voice conversation**. The square beside it still stops the running chat turn. Drafts, Send, Queue and Steer keep working. |
| **Freefall** (monitor) | Start Talk and link the managed client. An active call continues. Click the monitor again to close the managed client. The Live switch in Freefall can end or restart the Hermes call independently. |

While a turn runs, voice reads its current public progress from the same Desktop state used by GPT-Live. After the initial check-in, a changed progress sentence waits for at least 12 seconds of quiet and at least 20 seconds since the preceding routine update. Raw tool counts alone stay quiet. A result or a request for your input can take the next opening. Joining does not submit a prompt, restart the turn or replay earlier chat messages. **Stop** silences speech. **Stop task** requests cancellation of the active turn in this chat. Hanging up closes the microphone.

#### Bring a Freefall task into Hermes

1. Close the standalone Freefall app. In a local default-profile chat, click the monitor and review the display scope. Choose **Start**. Accept the managed client's own disclosure only if you want Qwen 4 through Hermes Hub to receive the specified screen and app content. The Live switch follows the Hermes microphone. An active call can continue while the engine connects.
2. Type or say “What’s my latest Freefall task, and what should I do next?” Hermes can read its user-created title and status. The selected Hermes provider can receive those fields. The connector excludes task notes, planner entries and screenshots. Saying “Import my Freefall task” instead appends an editable draft.
3. To get help when a linked task stalls, check **Suggest a next step when a task needs input** at connection time. A new transition to that state asks a tool-free side question in the originating chat. The suggestion cannot approve the request or act on the screen. Hermes can include tool definitions in its cached conversation prefix. Its side-question handler rejects tool calls before execution.
4. To test one scroll in a disposable target, enable **Allow local previews for individual scrolls** at connection time. Ask “Scroll down” with Voice ID on, or ask Hermes in chat to scroll down in Freefall. Review the marked point and current mode. **Cancel** sends nothing. **Allow once** applies to this one scroll, for up to 30 seconds. Dry-run mode reports a simulation. The connector never changes mode. If movement is uncertain, inspect the target before reconnecting. No automatic retry occurs.
5. Minimize Hermes during a call to show the small Mac caption panel. **Interrupt** silences the current speech. The phone ends voice. Restore Hermes to hide the mirror. Switching local chats clears the earlier caption and pending review. Say “Stop computer use” to revoke scroll previews or use the monitor to disconnect.

**Scope and recovery.** Both optional checkboxes start off. A changed display, terminated app or unavailable helper can require reconnecting. Desktop access stays with the local default profile. Selected remote projects can still use local voice. The monitor is hidden there. If the helper disconnects, use the monitor to retry. If the app updates, verify the provider integration and the MCP checks below.

#### Voice and desktop context

With Freefall memory enabled, a new link seeds the planner from the selected local chat, current work and application names. The connection dialog describes this sharing. The managed client checks app changes every two seconds. Private mode shares only its selected application. The helper uses public messages, skips tool rows and filters likely credentials. The session text budget is 720 characters. Freefall bounds its combined memory to 2,000 characters. This channel does not capture screen pixels. Freefall's own capture remains subject to its mode and permissions.

The talker uses that context to choose between a direct answer, Freefall computer use and a Hermes task. A desktop request uses the selected Freefall mode. Use **Dry-run** when testing. Only final words go into the request. A bare confirmation is bound to an audible question, never an approval prompt. The link is scoped to the current chat. Turning memory off removes contextual routing and app hints. Voice and explicit scroll review remain available.

#### Managed Freefall client

Install the upstream Mac release under `/Applications/Freefall.app`. Update that original as usual and quit it before linking. The monitor checks the installed version, app executable, patch code and Hermes Python path. On a change it downloads the matching public release tag from `walidboulanouar/freefall`, extracts Swift sources for three targets and builds them using the local Command Line Tools. The first build may take several minutes. A warm start needs no source download. An unsupported source layout, failed build or signature check leaves the stock app alone. If preparation fails, voice keeps working. Check the network and Command Line Tools before retrying.

The managed bundle lives in `~/.hermes/voice/freefall/Freefall for Hermes.app`. Its distinct identifier and local ad hoc signature may require its own screen or Accessibility permissions after a rebuild. It uses the matching upstream bundled Python engine and local safety checker. The private launcher reads the existing Hermes `hub-eeei` route for `Qwen/Qwen4-35B-A3B` with the configured HTTPS endpoint and `HERMES_HUB_INFERENCE_KEY`. Credentials go only to the planner subprocess. Keep the stock app's provider and automatic brain preference as you like. The managed copy starts its own loopback engine, so the old external launcher is unnecessary. The voice model and speech providers stay under **Hermes → Settings → Voice**.

#### Accessibility for Freefall for Hermes

Start Freefall from the Hermes monitor button. In the window that opens, choose **Settings → Privacy → Permissions** and click **Open** beside **Accessibility** once, even if System Settings already shows an enabled Freefall entry. The managed app skips stock onboarding. In Freefall 0.6.0 this in-app request allows it to check its own macOS grant.

If you want to allow control, enable the managed copy in **System Settings → Privacy & Security → Accessibility**. To select it explicitly, use **+**, press **⌘⇧G** and enter `~/.hermes/voice/freefall/Freefall for Hermes.app`. Leave the stock Freefall and Hermes entries alone. Reconnect from the monitor button to refresh the check. The connection dialog uses the last managed readiness report for guidance only. It can still show the previous failure until the next check.

#### Install and verify

Build the companion from the same checkout as the Desktop plugin. Install the Python package, manifest, dashboard modules and Desktop half together. Load the [matching Desktop provider patch](../integrations/hermes-desktop-c9943081db.patch) in the same Hermes revision. Restart the local voice helper between calls and reopen Desktop to load the new controls. Keep the existing profile and model choices. The checks expect the stock app at `/Applications/Freefall.app`.

On this Hermes revision the Desktop backend gets its default toolsets from the CLI configuration. The plugin registers `freefall_task` and `freefall_scroll` for that backend. A request still needs an authenticated local link, the focused session and a Hermes tool call ID. Neither tool can grant access. If the toolset is explicitly disabled, keep that choice or enable it in Hermes before testing. Reopen the local chat backend after changing tool registration. Recheck discovery after Desktop updates because the tool call ID API is internal.

```sh
mkdir -p "$HOME/.hermes/voice"
swiftc -swift-version 5 integrations/FreefallPanel.swift -o "$HOME/.hermes/voice/freefall-panel"
"$HERMES_PYTHON" -c 'from dashboard.freefall_patch import ensure; print(ensure())'  # optional prebuild
"$HERMES_PYTHON" dashboard/freefall_panel.py
"$HERMES_PYTHON" -m experiments.freefall_bridge
"$HERMES_PYTHON" -m experiments.freefall_scroll
tests/run_freefall_panel.sh
```

The first Python check requires an explicit simulated scroll receipt. The second reads the newest user task in a temporary profile and rejects an unrelated parent process. The third uses a stock Freefall server with a synthetic viewport and tests rejection, a single verified displacement and duplicate suppression. The Swift test draws only in memory. These checks do not grant screen access or send real device input. The companion uses the stock app's local control socket and one private MCP subprocess. It never registers a provider in the stock picker.

### Companion with Hermes

Use [HermesCompanion](../integrations/freefall_companion.py) in a separate client process with the plugin and stock Freefall source on its Python path. Keep stock Live off during this call. It uses the upstream Live backend and event parser without registering a vendor in the app.

```python
from integrations.freefall_companion import HermesCompanion, hermes_worker

# Run inside the client audio loop. Supply a dedicated local bearer and pinned model.
ask = hermes_worker(provider, model, on_result=save_public_result)
backend = HermesCompanion(token, ask, port=8765)
await backend.connect("", [])
try:
    # Concurrently feed backend.send_audio(pcm16_bytes, 24000).
    async for event in backend.events():
        await handle_event(event)  # one player, flush on interrupted
finally:
    await backend.close()
```

Supply an async `save_public_result(child_id, text)` for the current project. The host receives the full answer first. A marked, concise public finding becomes the voice update. Without the callback, the companion passes up to 1,500 characters for speech. `talker_failed`, `spoken_update_failed` and `speech_synthesis_failed` identify the failing stage. Never reissue a task just because speech failed.

The bundled callback starts an isolated tool-free Hermes child for each accepted request. It has no Desktop transcript or access to an existing Desktop job. A host that owns a job can supply its own async `ask(text)` callback and steer that handle, as in the [paired benchmark](../experiments/realtime_bench.py). For a project switch, close the old client before creating a new one.

**Device actions are off by default.** A qualified host may use `async with stock_scroll_actions(target, approve, executable=path) as actions` around the client and pass `actions=actions`. Supply the stock Freefall CLI path or let the adapter find the bundled Mac interpreter when no CLI is on PATH. This starts its MCP server over stdio in its own environment. The synchronous `target()` must return a fresh, consented `Target` or `None`. The async `approve(target, line)` must show the exact proposed operation and return a boolean. A separate host must supply this UI. Only a literal spoken scroll up or down can produce one center-of-frame scroll. No action is inferred from a worker's output. The approval expires in 30 seconds. The host rechecks the target immediately before sending. Freefall enforces its own mode and safety checks. There is no atomic target lock across processes. Keep this disabled outside a disposable target until P6 passes.

The adapter never requests the screen, changes Freefall's mode, launches the GUI, installs over it or quits it. A missing or incompatible server must fail closed. On an ambiguous receipt, inspect the target and reconcile before creating a new capability. The stock app's normal update mechanism is independent. Rerun the two-revision tests after updates.

## Verification

Run from this checkout with the voice helper's Python. Point `FREEFALL_CHECKOUT` at an unmodified source checkout and `DUPLEX_TEST_FREEFALL_SDK` at an isolated package directory containing that revision's MCP SDK and dependencies. The server tested here used MCP 1.30.0. Set up a separate directory with `uv pip install --target "$DUPLEX_TEST_FREEFALL_SDK" --python "$HERMES_PYTHON" "mcp==1.30.0"` for the recorded versions. Keep the Hermes environment on its installed MCP version. Without these paths the optional tests skip.

```sh
export PYTHONPATH="$FREEFALL_CHECKOUT/src"
"$HERMES_PYTHON" -m unittest discover -s tests -v
node --test tests/*.mjs
"$HERMES_PYTHON" -m experiments.realtime_overhead
```

**Silent replay.** Create a fresh local output folder. Set `WS_WRAPPER` to the absolute path of the Node `ws/wrapper.mjs` module. The harness reads the local model configuration and generates speech into files. It leaves the enrolled profile unchanged. Regular runs use the configured model accounts and may incur costs. The benchmark defaults are Qwen4-35B-A3B on the local `eeei` provider configuration and GPT-6.2 Sol via `openai-codex`. Specify the talker with `--provider` and `--model`. The repeated stop commands use a cached locally generated answer and skip worker launch.

```sh
replay=".review/replay-$(date +%s)"
"$HERMES_PYTHON" -m experiments.realtime_bench generate "$replay"
"$HERMES_PYTHON" -m experiments.realtime_bench native "$replay" --ws "$WS_WRAPPER"
"$HERMES_PYTHON" -m experiments.realtime_bench realtime "$replay"
"$HERMES_PYTHON" -m experiments.realtime_bench companion "$replay"
"$HERMES_PYTHON" -m experiments.realtime_bench native "$replay" --ws "$WS_WRAPPER" --stops 100
"$HERMES_PYTHON" -m experiments.realtime_bench realtime "$replay" --stops 100
```

[Mac measurements and limitations](DUPLEX_BENCH.md#p52b-and-p52c-matched-replay)
