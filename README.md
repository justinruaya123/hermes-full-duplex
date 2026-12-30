# Hermes Full Duplex

> **P3–P7 development branch** · [Prepared features and checks](docs/P3-P7.md). Keep the installed [0.2.3 test build](https://github.com/justinruaya123/hermes-full-duplex/tree/6e7345aa59b05fb850f389385451761359f06695) for the first speakerphone trial. The branch adds acknowledgment recovery and confirmed steering. Wake verification, routing analysis, computer use and the Freefall companion are isolated experiments.

Talk to Hermes while it works. Interrupt a spoken answer without cancelling the job.

[Architecture](docs/ARCHITECTURE.md) · [Roadmap](ROADMAP.md) · [First usable release](https://github.com/justinruaya123/hermes-full-duplex/issues/3)

This is a Hermes Desktop plugin for Mac. Hermes owns tasks and playback. A separately configurable fast model handles conversation. Voice and background analysis run without computer use. The optional stock Freefall connection comes last.

## Review the design

Download [the standalone HTML](https://raw.githubusercontent.com/justinruaya123/hermes-full-duplex/main/docs/index.html) and open it locally. Use the comment controls beside each section, then **Export notes** to share Markdown. Notes stay in the browser until you export them. The Markdown file is the source of the architecture decisions.

## Voice and background analysis · 0.2.3

Open a local chat and select the waveform beside the composer. If the default Apple speech workers are missing and both offline alternatives are available, choose **Use once** for English Whisper and the macOS voice. This leaves your saved settings unchanged. Check where your audio and text will go, then choose **Start**. Speak, listen and interrupt. Choose the square to end capture. The first build stops when you change chat, profile or project. It has no speaker verification or idle pause yet. Use it in a quiet room and stop it when you finish.

### Try a background task

1. Say “In the background, write a guide to thirty vegetables. Give me two sentences about each one.” A longer job gives you time to test an interruption.
2. Check the recognized goal and the chat model, then choose **Run**. Only this click launches a child.
3. While it works, ask a question. Speak over the reply with “Wait, make it shorter.”
4. Use **View result** to read the worker’s response. **Cancel task** stops the job separately. Ending Live voice releases the microphone and leaves the job running.

The worker uses the owning chat’s selected model through a dedicated, tool-free Hermes parent. A restored tab can outlive its gateway session. If Hermes reports that session missing, review the same local profile’s model before choosing **Start**. The prompt identifies the proposed model, and **Run** confirms the worker separately. Permission errors and profile mismatches block startup. It can analyze what you supply in the request. It cannot open files, browse, operate devices or inspect your full chat. The foreground model gets recent voice turns, the interrupted draft for a correction, and bounded task status. The first marked finding appears quietly. Say “Stop talking” to quiet a reply without sending another question. If a task finishes during your question, Hermes can include the notice in the next spoken answer. Otherwise it waits for a quiet gap.

The task card is scoped to the current chat in this Desktop window. Returning to the chat resumes polling. It is not a durable message or a cross-restart task inbox. Save the result before dismissing the card or reloading the plugin. Up to 32 jobs are retained in memory by the backend, with completed entries eligible for expiry after an hour. The preview does not verify who is speaking. A sustained loud sound may cut off a reply.

### Install

Use a current Hermes Desktop build with unified plugin support. Start in a disposable profile.

```sh
hermes plugins install justinruaya123/hermes-full-duplex --enable
```

If the waveform is missing, open **Hermes Market → Plugins → Plugin options → Reload local plugins**, then check the **Desktop** switch on the Full Duplex card. The backend needs the plugin enabled in the active profile. Use **Settings → Plugins → Full Duplex** to choose a conversation model and recognizer. The list uses the Hermes model catalog. The main agent keeps its own selection. Playback follows Hermes by default. On Mac you can explicitly choose **Local Whisper · English** and **macOS system voice** here if the configured workers are missing. This leaves the agent’s global speech settings alone. To turn off the backend, run `hermes plugins disable hermes-full-duplex` and disable its Desktop contribution in Plugins.

| Recognition | Setup and boundaries |
| --- | --- |
| Hermes | Default. Uses the profile’s configured transcription provider on a completed turn and the configured voice for replies. Check those providers’ privacy settings. |
| Local Whisper | Optional offline recognition with a cached Systran faster-whisper-base checkpoint and faster-whisper in the backend. English decoding on CPU. No automatic downloads. |
| Deepgram | Requires `DEEPGRAM_API_KEY` in that profile and a compatible WebSocket client (tested with websockets 15). Streams 16 kHz mono PCM to Nova-3 with English and Tagalog language hints. Only finalized segments are used for conversation. No real Taglish accuracy results yet. |
| Local Parakeet | Experimental Apple Silicon path. Requires an importable [parakeet-mlx](https://github.com/senstella/parakeet-mlx) in the backend runtime and [English TDT v2 weights](https://huggingface.co/mlx-community/parakeet-tdt-0.6b-v2) as `config.json` and `model.safetensors` under the profile’s `models/parakeet-tdt-0.6b-v2/`. The streaming wrapper loads existing local weights per turn. No automatic downloads or fallback. Inference and performance on hardware are unverified. Text and synthesis still use the selected providers. |

### Vocabulary and privacy

Deepgram can receive up to 12 names or identifiers from recent recognized speech and fully played replies. The plugin ranks them by frequency and recency over 12 turns. It keeps terms in memory per connection, profile and working directory, falling back to the chat when there is no project directory. Chats sharing a working directory may share these terms. This heuristic can select unintended words and miss lowercase jargon. Turn off hints for sensitive projects or use **Clear project terms**. Local acoustic rescoring remains an experiment in [R43](docs/ARCHITECTURE.md#r43--speech-recognition-and-project-vocabulary).

The preview sends audio through the authenticated Desktop plugin channel. No raw audio or transcript is deliberately archived by the plugin. Hermes and providers have their own retention settings. The macOS voice sends text to the system speech utility via standard input and plays the temporary WAV through the same Desktop scheduler. The host's internal audio, client and subagent interfaces can change between releases. Check compatibility before upgrading.

## Verification

Run the Python checks with the Hermes environment and the JavaScript checks with Node 22 or later.

```sh
python -m unittest discover -s tests -v
node --test tests/*.mjs
```

The WebSocket test uses a loopback fixture. See [voice trials](docs/VOICE_TRIALS.md) for provider and concurrency checks. Unit tests alone cannot establish acoustic accuracy, provider reliability or speaker isolation.
