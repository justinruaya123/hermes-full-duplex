# Hermes Full Duplex

Talk to Hermes while it works. Interrupt a spoken answer without cancelling the job.

[Architecture](docs/ARCHITECTURE.md) · [Roadmap](ROADMAP.md) · [First usable release](https://github.com/justinruaya123/hermes-full-duplex/issues/3)

This is a Hermes Desktop plugin for Mac. Hermes owns tasks and playback. A separately configurable fast model handles conversation. Voice and background analysis run without computer use. The optional stock Freefall connection comes last.

## Review the design

Download [the standalone HTML](https://raw.githubusercontent.com/justinruaya123/hermes-full-duplex/main/docs/index.html) and open it locally. Use the comment controls beside each section, then **Export notes** to share Markdown. Notes stay in the browser until you export them. The Markdown file is the source of the architecture decisions.

## Voice and background analysis · 0.2.3

Open a local chat and select **Live** beside the composer. The adjacent circular waveform opens Hermes Desktop’s separate Talk mode. If the default Apple speech workers are missing and both offline alternatives are available, choose **Use once** for English Whisper and the macOS voice. This leaves your saved settings unchanged. The waveform requests microphone access after validating the configured routes. No additional Start button is needed. Check **Settings → Plugins → Full Duplex** for model and audio destinations before enabling the microphone. Speak, listen and interrupt. Choose the square to end capture. The first build stops when you change chat, profile or project. This P3 build offers optional speaker matching with Nemotron. Idle pause remains experimental. Use it in a quiet room and stop it when you finish.

### Try a background task

1. Say “In the background, write a guide to thirty vegetables. Give me two sentences about each one.” A longer job gives you time to test an interruption.
2. The job starts automatically. Look for the model, goal and **Cancel task** beside the composer.
3. While it works, ask a question. Speak over the reply with “Wait, make it shorter.”
4. Read the full answer in the owning Hermes chat. **View result** also opens a selectable copy. **Cancel task** stops the job separately. Ending Live voice releases the microphone and leaves the job running.

The worker uses **Background agent** in Full Duplex settings. It inherits the owning chat’s model by default. Explicit background commands start immediately on final speech. For other requests, the conversation model can hand off a question that needs a deeper answer in the same call. Hermes sends the finalized request to the selected tool-free worker. Only one child can be active per chat. A restored tab can outlive its gateway session. Unset model choices can use the same profile’s model when the live session is missing. Explicit model selections remain pinned. Permission errors and profile mismatches block startup. It can analyze what you supply in the request. It cannot open files, browse, operate devices or inspect your full chat. The foreground model gets recent voice turns, the interrupted draft for a correction, and bounded task status. The first marked finding appears quietly. Say “Stop talking” to quiet a reply without sending another question. If a task finishes during your question, Hermes can include the notice in the next spoken answer. Otherwise it waits for a quiet gap.

A successful child writes the final goal and full, model-labeled reply to the original saved local chat, even after you end Live or switch chats. Desktop refreshes that chat in place. If the chat is unsaved, closed to writes or unavailable, copy the answer from **View result** before dismissing the card. Running status and cancellation live in the original window. Status checks reconnect with backoff and never launch a second task. Up to 32 jobs are retained in memory by the backend, with completed entries eligible for expiry after an hour. Outside the Nemotron path, a sustained loud sound may cut off a reply.

### Install

Use a current Hermes Desktop build with unified plugin support. Start in a disposable profile.

```sh
hermes plugins install justinruaya123/hermes-full-duplex --enable
```

If the waveform is missing, open **Hermes Market → Plugins → Plugin options → Reload local plugins**, then check the **Desktop** switch on the Full Duplex card. The backend needs the plugin enabled in the active profile. Use **Settings → Plugins → Full Duplex** to choose **Conversation model**, **Background agent**, recognition and playback separately. The two model choices are saved per profile. The two selectors show the model and provider for each role. A saved choice that disappears from the catalog must be reselected. The list uses the Hermes model catalog. The main agent keeps its own selection. Playback follows Hermes by default. On Mac you can explicitly choose **Local Whisper · English** and **macOS system voice** here if the configured workers are missing. This leaves the agent’s global speech settings alone. To turn off the backend, run `hermes plugins disable hermes-full-duplex` and disable its Desktop contribution in Plugins.

| Recognition | Setup and boundaries |
| --- | --- |
| Hermes | Default. Uses the profile’s configured transcription provider on a completed turn and the configured voice for replies. Check those providers’ privacy settings. |
| Local Whisper | Optional offline recognition with a cached Systran faster-whisper-base checkpoint and faster-whisper in the backend. English decoding on CPU. No automatic downloads. |
| Deepgram | Requires `DEEPGRAM_API_KEY` in that profile and a compatible WebSocket client (tested with websockets 15). Streams 16 kHz mono PCM to Nova-3 with English and Tagalog language hints. Only finalized segments are used for conversation. No real Taglish accuracy results yet. |
| Nemotron streaming · English only | Offline Apple Silicon MLX worker with Silero speech detection. Use the [local setup and timings](docs/VOICE_TRIALS.md#nemotron-streaming-on-apple-silicon). The first turn loads the model. Short corrections may return only final text. No Tagalog support or automatic switch to a cloud provider. |
| Local Parakeet | Experimental Apple Silicon path. Requires an importable [parakeet-mlx](https://github.com/senstella/parakeet-mlx) in the backend runtime and [English TDT v2 weights](https://huggingface.co/mlx-community/parakeet-tdt-0.6b-v2) as `config.json` and `model.safetensors` under the profile’s `models/parakeet-tdt-0.6b-v2/`. The streaming wrapper loads existing local weights per turn. No automatic downloads or fallback. Inference and performance on hardware are unverified. Text and synthesis still use the selected providers. |

### Voice ID on Mac · P3 test build

Use **Settings → Plugins → Full Duplex → Nemotron streaming → Voice ID**. Sit where you normally speak, keep the speakers quiet and record each displayed phrase when Listening appears. Three samples form a reference. A separate fourth sample checks the match. Each recording lasts about 4.5 seconds. Cancel or leave settings to discard unfinished samples. To remove the reference choose **Delete Voice ID**. This also lets you switch recognizers again.

The plugin sends enrollment clips through the local Desktop bridge to the local gateway and keeps them in memory during enrollment. It saves only a model identifier and 512-number biometric template as `full-duplex-voice-v1.json` in the profile home, with owner-only permissions. Anyone with access to your Mac account or backups might read it. This feature filters turn starts. It cannot separate simultaneous speakers, detect replays or authorize sensitive actions. Once a turn passes, the configured conversational provider may receive its final text.

Install [sherpa-onnx 2.0.4](https://pypi.org/project/sherpa-onnx/2.0.4/) and the matching core wheel for the gateway Python in `~/.hermes/voice/speaker-id/lib`. Install [3D-Speaker CAM++](https://github.com/k2-fsa/sherpa-onnx/releases/tag/speaker-recongition-models) at `~/.hermes/voice/speaker-id/3dspeaker_speech_campplus_sv_en_voxceleb_16k.onnx` with SHA-256 `98daf9bcf1c8abf3db374fec4c27a5eda7c58705bb3f180d057b085a72a88bb5`. The verifier runs on CPU. The plugin downloads nothing. Older WeSpeaker templates block recognition until you replace them by recording the four phrases or explicitly delete Voice ID.

### Live captions

The waveform animates with microphone input. The local Hermes command provider named `mlx_stt` can produce provisional captions by transcribing bounded snapshots while you speak. Only one preview runs at a time. Slow previews reduce the update rate. The complete utterance is transcribed separately. Only the final text can reach conversation or propose a task. This is incremental transcription over a batch recognizer. Nemotron keeps one decoder session for a turn and emits provisional words as audio arrives. A cancelled session is discarded. Other providers retain their existing final transcript behavior.

### Vocabulary and privacy

With Nemotron, local correction uses up to 12 spellings from the last 10 saved messages at Live activation and up to 12 recent project terms learned during conversation. It applies to revisable captions and final text. It joins split terms, restores casing and checks unambiguous single-letter substitutions in long words. This corrects text after decoding. It cannot reliably resolve arbitrary homophones or unknown words. Disable local correction in Full Duplex settings. Stored chat terms are never passed to Deepgram.

Deepgram can receive up to 12 names or identifiers from recent recognized speech and fully played replies. The plugin ranks them by frequency and recency over 12 turns. It keeps terms in memory per connection, profile and working directory, falling back to the chat when there is no project directory. Chats sharing a working directory may share these terms. This heuristic can select unintended words and miss lowercase jargon. Turn off hints for sensitive projects or use **Clear project terms**. Local acoustic rescoring remains an experiment in [R43](docs/ARCHITECTURE.md#r43--speech-recognition-and-project-vocabulary).

The preview sends audio through the authenticated Desktop plugin channel. No raw audio or transcript is deliberately archived by the plugin. Hermes and providers have their own retention settings. The macOS voice uses a local English system voice through Desktop when available. Otherwise the system speech utility generates a temporary WAV. Both use the same playback scheduler. The host's internal audio, client and subagent interfaces can change between releases. Check compatibility before upgrading.

## Verification

Run the Python checks with the Hermes environment and the JavaScript checks with Node 22 or later.

```sh
python -m unittest discover -s tests -v
node --test tests/*.mjs
```

The WebSocket test uses a loopback fixture. See [voice trials](docs/VOICE_TRIALS.md) for provider and concurrency checks. Unit tests alone cannot establish acoustic accuracy, provider reliability or speaker isolation.
