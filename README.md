# Hermes Full Duplex

Talk to Hermes while it works. Interrupt a spoken answer without cancelling the job.

[Architecture](docs/ARCHITECTURE.md) · [Roadmap](ROADMAP.md) · [First usable release](https://github.com/justinruaya123/hermes-full-duplex/issues/3)

This is a Hermes Desktop plugin for Mac. Hermes owns tasks and playback. A separately configurable fast model handles conversation. Voice and background analysis run without computer use. The optional [Freefall bridge](docs/REALTIME_PROVIDER.md#bring-a-freefall-task-into-hermes) lets Hermes help with the current Freefall task in chat and mirrors voice controls while Hermes is minimized.

## Review the design

Download [the standalone HTML](https://raw.githubusercontent.com/justinruaya123/hermes-full-duplex/main/docs/index.html) and open it locally. Use the comment controls beside each section, then **Export notes** to share Markdown. Notes stay in the browser until you export them. The Markdown file is the source of the architecture decisions.

## Voice and background analysis · 0.3.0

On the integrated Mac build, enable Full Duplex in **Settings → Plugins**, then open **Settings → Voice → Conversation → Call Type → Full Duplex**. Select **Microphone** and **Audio output** independently. Both default to the system device. Device changes apply to the next call. Under the same selector choose the conversation model, recognition, playback and Voice ID. For this Mac use the saved talker, local Nemotron and Kokoro Heart.

**Talk to Hermes** works in a new chat, while typing a draft and during a running turn. Join mid-turn to hear where the task stands, changed progress at a pause and the final result. The same button becomes a red phone to end voice. The square still stops the running chat turn. Dictation, Send, Queue, Steer and the subagent roster stay in place.

The **Freefall** monitor beside Talk starts or reuses the Hermes call and opens **Freefall for Hermes**. Its Live switch controls that call. The planner uses Qwen 4 through Hermes Hub. Closing Freefall keeps the call going. Update the original app in Applications as usual. The [managed client](docs/REALTIME_PROVIDER.md#managed-freefall-client) checks that version each time you link. Optional suggestions and one-step scroll previews start off.

The [combined Desktop patch](integrations/hermes-desktop-c9943081db.patch) targets Hermes `c9943081db`. Apply it from the Hermes source root with `git apply --check` first, then `git apply`, and build Desktop using that checkout's build instructions. It adds the provider slot, Voice settings and streaming transcript together. An unmodified Desktop or an update without this slot still uses its built-in engines. Check **Settings → Plugins → Full Duplex** for a missing integration warning. The earlier patches for `a6a7059` are historical and do not stack with this one.

**What stays local.** On another connected device's project, select the chat and click Talk to Hermes there. The default Mac helper must be available with a pinned talker, local streaming recognition and Heart or macOS speech. Only final words go to the selected device's native composer. Its public replies, decisions and subagent updates feed the same speaker. The plugin never sends microphone frames to that device or looks up remote IDs in the Mac's local chat database. A switch of device or profile ends capture. Start a new call on the destination. Changing chats on one device and profile keeps capture open.

Live words appear in the thread with Hermes's microphone, localized “You said” label and waveform. Drafts update in place and disappear when the turn is retired. The existing exchange writer still saves local conversational answers, and Hermes owns submitted work. An acknowledgment never becomes a second request.

### Live with Hermes chat

Choose the talker in **Settings → Plugins → Full Duplex → Conversation model**. The current chat sets the working model. One voice answers quick questions and summarizes public updates asynchronously. A question requiring project details, tools or history goes to the active Hermes chat. Only finalized speech may be sent. A spoken request uses normal chat permissions and may invoke tools. Keep your preferred approval policy enabled in Hermes.

1. Ask “What did we decide in this chat?” Check that the question appears in the selected conversation.
2. Say “In the background, write twelve short riddles about fruit.” Check that your exact words appear once. The parent decides whether to reply, steer existing work or launch a child. A submitted request alone does not prove a child started. Check the native subagent list.
3. While that runs, ask “Why does the Moon have phases?” Interrupt with “Wait, make it shorter.” Ending voice does not cancel the job.
4. Switch chats in the same local profile. The original conversation keeps the work. Its inner edge lights up on activity. When you pause, Live names the source chat and summarizes its public reply. The configured talker receives a separate request for that summary. The new conversation stays separate. The answer, requested decision and approval controls stay in the owning chat.

The plugin uses the addressed Desktop composer. Hermes can steer or queue a message in a busy chat. Typed drafts stay in place. The plugin never accepts an approval or executes a spoken slash command. A failed handoff is shown locally and is never retried as a second task. Native child availability depends on the chat’s active model and tool configuration.

**What you hear.** Live varies short acknowledgments by request, such as “I’ll compare them” or “I’ll start a draft.” A fast result can replace the acknowledgment. Simple answers can play immediately. The same talker turns a structured result into a sentence or two while you keep talking. A child finishing alone is silent. Live waits for public text from the parent. The original result, code and equations stay in chat. Quick exchanges save your final words and the complete generated reply to the owning local chat. Interrupting clears the live block and leaves the complete answer in chat without a timing label. An acknowledgment means the composer accepted your words. Check the native roster for actual execution.

**Backchannels.** Say “Mm-hmm” or “Okay” to keep listening. “Okay, but make it shorter” still interrupts. A long pause after “Can you tell me about…” can get an “Mm-hmm” while the talker keeps your fragment in context. A fast answer goes straight to the point. A longer wait can get “Let me think” or “Hmm” on a follow-up. “Let me check on that” means the selected chat accepted the question. Short cues stay out of the transcript. A pinned macOS output prepares five fixed phrases locally in memory once the microphone is open.

**Stopping during Live.** Say “Stop” to silence the current audio. Say “Stop task” or “Cancel this turn” to interrupt the selected chat’s foreground turn and hold its queue. Live stays on. Separately running background children retain their own controls. A short stop may need a brief pause for Voice ID. “Stop talking” also holds announcements until your next request.

### Corrections and timing

[Test a live call during background work and rate each turn](docs/live-check.html). The sheet runs locally in a browser.

Nemotron processes a packet every 160 ms during steady speech and decodes the verified opening immediately. Provisional words can change. Only a final turn can enter chat or start work. Configure these options in **Settings → Plugins → Full Duplex**.

- **Use semantic turn detection** is on by default for Nemotron when the local Smart Turn checkpoint is installed. With Voice ID enabled, local listening can finish after 320 ms of quiet. An incomplete comparison gets at least 768 ms, and an unresolved hold gets 1,280 ms. Other paths retain the 448 ms and 1,280 ms waits. Resuming speech invalidates the old decision. Turning this off gives a fixed 704 ms pause. Installations without the model retain the optional caption-based **Adjust pause length to the sentence** setting.
- **Help with Taglish spelling** applies a small local spelling pass to mixed captions and gives ambiguous Filipino connectors more time. Nemotron still uses English recognition. Leave this off for English-only use.
- **Check Taglish pronunciation** is an additional opt-in under Taglish spelling. It requires Voice ID, semantic turns and cached multilingual Whisper Base (faster-whisper). It checks short phrases locally during pauses. Only ready results can refine final words. Names and mixed speech can still be misheard.
- **Prepare answers during pauses** is opt-in for local Nemotron with Voice ID, semantic turns, Qwen and Kokoro Heart. This sends provisional words and recent chat context to your configured talker and can add one extra paid request per turn. The voice waits for the verified final request. [Results, costs and limitations](docs/DUPLEX_BENCH.md#p53f-and-p53g).
- **Pause after inactivity** requires Voice ID. The mic and local speech checks stay active. Say “Hey Hermes” followed by your request to resume. End Live to close the mic.

**First words** in Voice timings measures detected onset to the first streaming caption for routed turns that have one. A final-only transcript has no first-words sample. Endpoint and ASR tail measure the quiet wait and final decoding separately.

Say “Include delivery” while a comparison runs. Hermes receives those exact words. If the child finishes before the change can be verified, check the original chat. After a spoken question from that thread finishes, a short “yes” or “no” can answer it for 30 seconds. Switching chats clears the question. Approvals stay in native Hermes controls.

The additional build, review and test shortcuts in **Settings → Plugins → Full Duplex** are off by default. Enabling them lets clear commands skip the Qwen routing call and reach the same Hermes composer. After using Live, expand **Voice timings** in that window for local medians. The window retains up to 256 timing records in memory without prompts or recordings. See the [P4 and P5 verification notes](docs/VOICE_TRIALS.md#p4-and-p5-on-mac).

### Install

Use a current Hermes Desktop build with unified plugin support. Start in a disposable profile.

```sh
hermes plugins install justinruaya123/hermes-full-duplex --enable
```

After installing the matching Desktop integration, open **Hermes Market → Plugins → Plugin options → Reload local plugins**, then check the **Desktop** switch on the Full Duplex card. The backend needs the plugin enabled in the active profile. Use **Settings → Plugins → Full Duplex** to choose **Conversation model**, **Background agent**, recognition and playback separately. The two model choices are saved per profile. The two selectors show the model and provider for each role. Settings use the Hermes model catalog. Live uses a saved provider and model directly. If the provider rejects the selection, choose a working model in Settings. Inheriting the current chat model still requires a gateway lookup. The main agent keeps its own selection. Playback follows Hermes by default. On Mac you can explicitly choose **Local Whisper · English** and **macOS system voice** here if the configured workers are missing. This leaves the agent’s global speech settings alone. To turn off the backend, run `hermes plugins disable hermes-full-duplex` and disable its Desktop contribution in Plugins.

#### Experimental voice isolation

Local Nemotron can run [Scicom 22M Agent INT8](https://huggingface.co/Scicom-intl/voice-isolator-cpu) alongside CAM++ Voice ID. It is off by default. The [overlap trials](docs/DUPLEX_BENCH.md#p53l-through-p53o) include false accepts. Keep checking the final wording before relying on commands in a shared room.

For the optional model, use the same Hermes Python with ONNX Runtime and NumPy. Run the following from this checkout or the installed plugin directory.

```sh
"$HERMES_PYTHON" dashboard/isolation.py
```

The installer verifies the pinned Scicom runner and three model files in `~/.hermes/voice/scicom-c22-vbjp`. No downloads occur during a call. Update the Desktop plugin and backend together, then reload the helper before using the feature.

In **Voice → Full Duplex**, choose local Nemotron. Under **Voice ID**, select **Set up voice isolation** or check **Isolate my voice** during first enrollment. Read the three phrases and the independent check. The old profile stays intact until verification succeeds. Two speaker templates stay on the Mac in the current profile. No recordings are saved. Use **Turn off isolation** to keep CAM++ only, or **Delete Voice ID** to remove both. Realtime uses the same default-profile enrollment on the next local turn. Switching to a remote recognizer does not carry this filter over.

#### Local semantic turn detection

Download [Smart Turn v3.2 CPU](https://huggingface.co/pipecat-ai/smart-turn-v3/blob/f766f81d3cfdf7737ac64aad813d91bbfd56bf93/smart-turn-v3.2-cpu.onnx) and verify SHA-256 `2bb026316b14a660486a75b1733cd3fbab8c2fd0314dc9af7be49f8cca967e4f` before placing it at `~/.hermes/voice/smart-turn-v3.2-cpu.onnx`. Restart Live. Nemotron already requires ONNX Runtime and faster-whisper. The detector runs on the CPU with up to eight seconds of audio in memory. It adds no network request or second speech recognizer. The Listening meter waits for accepted speech. A rejected sound alone cannot show a Voice ID mismatch.

With Voice ID on, local Nemotron can decode words while the echo check is still pending. During listening, Smart Turn uses shorter waits for confident endings and leaves more time for unfinished phrases. You can still see provisional words change. Hermes acts only on the verified final transcript. See the [pause and answer measurements](docs/DUPLEX_BENCH.md#p53b-and-p53c).

Kokoro Heart keeps up to eight short, validated answer clips in memory until the connection closes. If Hermes gives the exact same answer again, the voice can reuse its audio. The talker still answers every turn in the current conversation.

#### Optional local Live service on macOS

For the default local profile, select a specific conversation model, **Nemotron** and either **Kokoro Heart · MLX** or **macOS system voice**. Use the Hermes Python environment with Python 3.11+ and websockets 15. Set `HERMES_PYTHON` to the absolute path of the Python executable in the active Hermes environment. Run the following after installing this build and setting up Nemotron.

```sh
"$HERMES_PYTHON" -B ~/.hermes/plugins/hermes-full-duplex/dashboard/live_service.py enable
```

The user LaunchAgent `local.hermes.full-duplex` starts at login. It opens no microphone. Click Talk to Hermes in a local chat to start. While the gateway is down, local audio, Voice ID and quick replies in the selected chat can continue if the configured talker provider is reachable. Task submission and status updates need the gateway. Retry an unsent task yourself after reconnecting. If the helper itself disconnects, capture stops. Start a new call when it recovers.

Run the same command with `disable` to unload and remove the service before uninstalling. Run `enable` again after updating the helper or changing provider environment variables. Heart requires this service. Other speech combinations retain the existing gateway routes when the service is absent.

### Kokoro Heart on Apple silicon

In **Settings → Plugins → Full Duplex**, keep the saved conversation model and Nemotron. Choose **Kokoro Heart · MLX** under **Playback**. The helper uses one isolated process per call. Desktop warms it with a short local “Hmm” while opening the session. First use can take several seconds. The speaker plays only scheduled responses. End the call to release Heart. Switch Playback back to **macOS system voice** for the lighter option.

The tested layout is `~/.hermes/voice/kokoro-heart/`. Use a dedicated arm64 Python 3.12 environment at `env/bin/python` with kokoro-mlx 0.1.4, MLX 0.33.0, Misaki 0.9.4 and en_core_web_sm 3.8.0. Keep the English small pipeline free of the optional spacy-curated-transformers plugin. Copy `config.json`, `kokoro-v1_0.safetensors` and `voices/af_heart.safetensors` from [Kokoro 82M BF16](https://huggingface.co/mlx-community/Kokoro-82M-bf16/tree/a71e4d38b236d968966a2002c4c895dbd12b1c3c) under `model/`. Install `dashboard/heart_voice.py` alongside the matching helper. The worker uses local files and offline inference. It never selects another voice on failure.

With **Correct project terms locally** enabled, the renderer matches spoken initials and split names against local project terms as captions arrive. An explicit question like “What does em el ex mean?” can introduce a new abbreviation. The renderer also reconciles split names and spelled abbreviations with a validated answer after playback starts. It can fix a limited math homophone in a matching expression. The first answer may still misinterpret the transcription. Native task handoffs never receive this second pass.

### Optional low-latency macOS WAV output

On the local helper, use the same Hermes Python environment as the LaunchAgent. P5.1 was tested on arm64 Python 3.14 with PyAV and NumPy present. Install the optional AVFoundation binding separately from the managed Hermes environment.

```sh
"$HERMES_PYTHON" -c 'import av, numpy'
uv pip install --python "$HERMES_PYTHON" --only-binary=:all: --target "$HOME/.hermes/voice/mac-speech/lib" pyobjc-framework-AVFoundation==13.1
```

The next Live connection detects that directory. The renderer starts on first WAV demand and is released on disconnect. It never owns playback. Remove the directory from that location to select the original system WAV generator on a new connection. A configured renderer failure surfaces as an error. Default Web Speech and REST synthesis are unchanged. Update the Nemotron worker and plugin API together and reload the helper and gateway before starting a turn. See the [timing report](docs/DUPLEX_BENCH.md).

### Recognition options

| Recognition | Setup and boundaries |
| --- | --- |
| Hermes | Uses the profile’s configured transcription provider on a completed turn and the configured voice for replies. Check those providers’ privacy settings. |
| Local Whisper | Optional offline recognition with a cached Systran faster-whisper-base checkpoint and faster-whisper in the backend. English decoding on CPU. No automatic downloads. |
| Deepgram | Cloud Nova-3 with English and Tagalog hints. Use the default Mac profile with the Live helper, a saved talker and Heart or macOS speech. The helper checks the profile credential first, then the current Mac account’s login Keychain service `DEEPGRAM_API_KEY`. Live shows interim results and submits only finalized text. |
| [SCL-Titan](docs/TITAN_ASR.md) | Optional remote GPU recognition. Use **Check Mac and Titan** in Full Duplex settings for an optional recommendation, then choose the recognizer yourself. The default profile requires local Voice ID, the Live helper and an authenticated endpoint. After verification the buffered onset and ongoing turn audio leave the Mac. Sending up to eight names and phrases requires a separate opt-in. |
| Nemotron streaming · English only | Default for the Mac's default profile unless you saved another choice. Offline MLX worker with Silero speech detection. Use the [local setup and timings](docs/VOICE_TRIALS.md#nemotron-streaming-on-apple-silicon). Live warms the model when a call starts. If decoding falls behind, the next turn uses larger chunks. The first caption may appear later. Short corrections may return only final text. No Tagalog support or automatic switch to a cloud provider. |
| Local Parakeet | Experimental Apple Silicon path. Requires an importable [parakeet-mlx](https://github.com/senstella/parakeet-mlx) in the backend runtime and [English TDT v2 weights](https://huggingface.co/mlx-community/parakeet-tdt-0.6b-v2) as `config.json` and `model.safetensors` under the profile’s `models/parakeet-tdt-0.6b-v2/`. The streaming wrapper loads existing local weights per turn. No automatic downloads or fallback. Inference and performance on hardware are unverified. Text and synthesis still use the selected providers. |

### Voice ID on Mac · P3 test build

On the integrated build use **Settings → Voice → Conversation → Full Duplex → Voice ID**. Sit where you normally speak, keep the speakers quiet and record each displayed phrase when Listening appears. Three samples form a reference. A separate fourth sample checks the match. Each recording lasts about 4.5 seconds. Cancel or leave settings to discard unfinished samples. To remove the reference choose **Delete Voice ID**. Voice ID works with both Nemotron and Deepgram on the Mac helper. Other recognizers require removing the reference.

The plugin sends enrollment clips through the local Desktop bridge to the local gateway and keeps them in memory during enrollment. It saves a model identifier, the 512-value CAM++ template and, only with isolation enabled, a 256-value Scicom template in `full-duplex-voice-v1.json` in the profile home, with owner-only permissions. Anyone with access to your Mac account or backups might read it. Voice ID checks speaker ownership. The optional isolation filter can reduce overlapping voices. Neither feature can reliably exclude all other speakers, detect replays or authorize sensitive actions. Once a turn passes, the configured conversational provider may receive its final text.

Install [sherpa-onnx 2.0.4](https://pypi.org/project/sherpa-onnx/2.0.4/) and the matching core wheel for the gateway Python in `~/.hermes/voice/speaker-id/lib`. Install [3D-Speaker CAM++](https://github.com/k2-fsa/sherpa-onnx/releases/tag/speaker-recongition-models) at `~/.hermes/voice/speaker-id/3dspeaker_speech_campplus_sv_en_voxceleb_16k.onnx` with SHA-256 `98daf9bcf1c8abf3db374fec4c27a5eda7c58705bb3f180d057b085a72a88bb5`. The verifier runs on CPU. The plugin downloads nothing. Older WeSpeaker templates block recognition until you replace them by recording the four phrases or explicitly delete Voice ID.

### Background voices and connection drops

With Voice ID on, Desktop checks for the enrolled speaker and keeps checking during longer requests. A sustained speaker change discards the unfinished request. The call stays open and any background job keeps running. If a single utterance reaches about 30 seconds, repeat it in shorter parts. Voice ID can confuse similar voices and cannot separate equally loud conversations. Move closer to the microphone or reduce the competing audio.

Local Nemotron and Heart do not need an internet connection for recognition and synthesis. A network-hosted talker or a remote chat still needs its connection. If the talker connection fails, the call returns to listening. Repeat your request when the connection returns.

### Live captions

During a Full Duplex call, look immediately above the call controls. The microphone row shows **You said** and updates as words are recognized. The waveform row shows the spoken reply. Both stay in the active composer as the task log grows, then clear when listening resumes. Only committed turns go into chat history.

The waveform animates with microphone input. The local Hermes command provider named `mlx_stt` can produce provisional captions by transcribing bounded snapshots while you speak. Only one preview runs at a time. Slow previews reduce the update rate. The complete utterance is transcribed separately. Only the final text can reach conversation or propose a task. This is incremental transcription over a batch recognizer. Nemotron keeps one decoder session for a turn and emits provisional words as audio arrives. A cancelled session is discarded. Other providers retain their existing final transcript behavior.

### Vocabulary and privacy

With Nemotron, Live keeps up to 12 spelling hints in the selected chat. A public Hermes answer can teach the next turn even if your first attempt came out wrong. The first guess alone does not earn a place. Live also uses explicit spellings and terms repeated in fully played answers. Other chats in the same folder keep separate local hints. **Clear project terms** clears the active hints. Opening the chat again can reload terms from its saved messages.

To teach an English name, say or type **“I meant Parakeet, not Paragate.”** Use the intended name first. If speech keeps getting the name wrong, type the correction in the owning chat and reopen Live to load its saved history. For a spelling alone, try **“It is spelled Parakeet.”** A later “Compare Hermes and Peregate” can then be resolved using Hermes as the topic clue. A first guess alone, a tool result, or a name in a different chat cannot teach that pronunciation.

With local Nemotron and eSpeak NG, up to four corrections can guide spelling. This uses the written correction and approximate English sounds. It adds no recordings, voiceprints or model training. A Realtime caller supplies its own context through pinned terms and completed exchanges. Use a fresh session for a different project. See [the paired history benchmark](docs/DUPLEX_BENCH.md#p52q-and-p52r).

With the Mac helper and Homebrew eSpeak NG installed, Live compares English pronunciations locally after decoding. For example, if Hermes has used “Bok Choy”, “Bok Choi” can become “Bok Choy”. Without a nearby topic clue, an isolated homophone like “beats” stays as recognized. The helper uses the pronunciation library only. Heart remains the speaker. Without that library, spelling, casing, split-name and initials correction still work. Disable local correction under Full Duplex settings. The vocabulary is never added to the model prompt or sent to Deepgram. The resulting transcript still follows the selected conversation provider settings.

**Local acoustic bias.** Install `tokenizers` in the helper runtime. A maximum of six names from the selected chat can receive a small score bonus while Nemotron decodes each token. Eligible terms include recognized product names, mixed-case identifiers and current-session explicit spellings. The helper checks the checkpoint tokenizer against its vocabulary. The existing spelling pass remains available for other terms. Disable local project correction to disable both passes.

**Deepgram.** Selecting this provider sends audio over a paid connection after the local speech gate accepts the start of a turn. Enrolled Voice ID also checks that start. Other sounds in the accepted audio can still reach the provider. The separate setting to send up to twelve recent project terms defaults off. It can include spellings from chat replies and corrections. Clear terms or disable the option before discussing sensitive projects. A chat switch retires the previous connection before the next upload.

The optional Mac helper receives audio over an authenticated loopback socket. Other configurations use the Desktop plugin routes. The plugin saves committed exchanges in the owning Hermes chat. It does not archive raw microphone audio. Hermes and providers have their own retention settings. The macOS voice uses a local English system voice through Desktop when available. Otherwise the system speech utility generates a temporary WAV. Both use the same playback scheduler. The host's internal audio, client and subagent interfaces can change between releases. Check compatibility before upgrading.

## Use Full Duplex from another agent

The [local Realtime provider preview](docs/REALTIME_PROVIDER.md) lets a client send speech and receive transcripts and interruptible audio through the OpenAI Python SDK. The optional [Freefall companion](docs/REALTIME_PROVIDER.md#companion-with-hermes) uses the same endpoint for hard-task handoff and supports a separately approved MCP scroll. The stock app remains unchanged. The preview runs only when explicitly launched from this checkout. No Desktop change is required.

## Verification

Run the Python checks with the Hermes environment and the JavaScript checks with Node 22 or later.

```sh
python -m unittest discover -s tests -v
node --test tests/*.mjs
```

The WebSocket test uses a loopback fixture. See [voice trials](docs/VOICE_TRIALS.md) for provider and concurrency checks. Unit tests alone cannot establish acoustic accuracy, provider reliability or speaker isolation.
