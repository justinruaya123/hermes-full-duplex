# Hermes Full Duplex

Talk to Hermes while it works. Interrupt a spoken answer without cancelling the job.

[Architecture](docs/ARCHITECTURE.md) · [Roadmap](ROADMAP.md) · [First usable release](https://github.com/justinruaya123/hermes-full-duplex/issues/3)

This is a Hermes Desktop plugin for Mac. Hermes owns tasks and playback. A separately configurable fast model handles conversation. The voice preview does not enable computer use. The optional stock Freefall connection comes last.

## Review the design

Download [the standalone HTML](https://raw.githubusercontent.com/justinruaya123/hermes-full-duplex/main/docs/index.html) and open it locally. Use the comment controls beside each section, then **Export notes** to share Markdown. Notes stay in the browser until you export them. The Markdown file is the source of the architecture decisions.

## Voice preview · 0.1.0

Open a local chat and select the waveform beside the composer. Check where your audio and text will go, then choose **Start**. Speak, listen and interrupt. Choose the square to end capture. The first build stops when you change chat, profile or project. It has no speaker verification or idle pause yet. Use it in a quiet room and stop it when you finish.

The conversation stays in the current voice session. The talker receives up to six recent voice messages and your new turn. It has no tools, screen access, file access, durable chat history or subagent connection. A sustained loud sound can cut off a reply. The first release still needs a real speakerphone trial with a running job.

### Install

Use a current Hermes Desktop build with unified plugin support. Start in a disposable profile.

```sh
hermes plugins install justinruaya123/hermes-full-duplex --enable
```

Rescan in **Capabilities → Plugins** if the control has not appeared. The backend needs the plugin enabled in the active profile. Use **Settings → Plugins → Full Duplex** to choose a conversation model and recognizer. The list uses the Hermes model catalog. The main agent keeps its own selection. Change playback in Hermes speech settings. To turn off the backend, run `hermes plugins disable hermes-full-duplex` and disable its Desktop contribution in Plugins.

| Recognition | Setup and boundaries |
| --- | --- |
| Hermes | Default. Uses the profile’s configured transcription provider on a completed turn and the configured voice for replies. Check those providers’ privacy settings. |
| Deepgram | Requires `DEEPGRAM_API_KEY` in that profile and a compatible WebSocket client (tested with websockets 15). Streams 16 kHz mono PCM to Nova-3 with English and Tagalog language hints. The plugin receives only finalized segments for conversation. No real Taglish accuracy results yet. |
| Local Parakeet | Experimental Apple Silicon path. Requires an importable [parakeet-mlx](https://github.com/senstella/parakeet-mlx) in the backend runtime and [English TDT v2 weights](https://huggingface.co/mlx-community/parakeet-tdt-0.6b-v2) as `config.json` and `model.safetensors` under the profile’s `models/parakeet-tdt-0.6b-v2/`. The streaming wrapper loads existing local weights per turn. No automatic downloads or fallback. Inference and performance on hardware are unverified. Text and synthesis still use the selected providers. |

### Vocabulary and privacy

Deepgram can receive up to 12 names or identifiers from recent recognized speech and fully played replies. The plugin ranks them by frequency and recency over 12 turns. It keeps terms in memory per connection, profile and working directory, falling back to the chat when there is no project directory. Chats sharing a working directory may share these terms. This heuristic can select unintended words and miss lowercase jargon. Turn off hints for sensitive projects or use **Clear project terms**. Local acoustic rescoring remains an experiment in [R43](docs/ARCHITECTURE.md#r43--speech-recognition-and-project-vocabulary).

The preview sends audio through the authenticated Desktop plugin channel. No raw audio or transcript is deliberately archived by the plugin. Hermes and providers have their own retention settings. The host's internal audio and auxiliary client interfaces can change between releases. Check compatibility before upgrading.

## Verification

Run the Python checks with the Hermes environment and the JavaScript checks with Node 22 or later.

```sh
python -m unittest discover -s tests -v
node --test tests/*.mjs
```

The WebSocket test uses a loopback fixture. The tests do not establish acoustic accuracy, provider reliability, speaker isolation, or background task support.
