# Voice and background trials

## R75 · Freefall context and short replies

1. Choose a local chat with a clear project, start the monitor and read the scope. Use **Dry-run** in Freefall and leave its memory on. Open a browser, return to Hermes and ask “Which browser do I have open?” Then bring a different app forward and ask what is in front.
2. Say “Switch to Brave Browser.” Compare the saved wording with “Keep it brief.” Use a short “Yes” only after a spoken clarification. A native tool approval still needs its own control.
3. Change local chats. The previous snapshot should disappear. Check that Private mode limits the app list to the shared app. Turn Freefall memory off and check that app-name hints disappear.

### Isolated Mac evidence

The local Nemotron worker decoded the same generated audio in 160 ms packets with and without the workspace vocabulary and phrase correction. Three macOS voices (Samantha, Daniel and Karen) each spoke five utterances. Ignoring case and punctuation, exact matches went from 13/15 to 14/15. “Switch to braid browser” was corrected with the full two-word application name in scope. One “Keep it brief” still became “Keep it brave” both ways. Stand-alone near matches are intentionally left alone. This was a small decoder replay without speaker verification, live microphone capture or click execution.

The managed client fixture exercised the app snapshot and memory controls. Routing tests used a simulated destination and checked that voice replies could not satisfy tool approvals. A separate synthetic Qwen request sent “Open brief” to the Freefall destination once. Further connection attempts timed out. A complete spoken computer-use trial remains open.

## R74 · Talk to Hermes with Freefall 0.6.0

1. Quit standalone Freefall. In a local default-profile chat with Full Duplex selected, click the monitor beside **Talk to Hermes**. Choose **Cancel** first. With voice initially off, neither app should start a call.
2. Click the monitor again. Review the displays and choose **Start**. Talk starts immediately. Review the managed client's screen-sharing disclosure before allowing Qwen 4 to receive screen content. Check for **Ready** and **Live · Talk to Hermes · Qwen 4**.
3. Toggle Live off in the managed client. Talk should hang up. Toggle Live on to restart the call. Click the monitor in Hermes again. The managed client should close and the call should continue. End the call in Hermes.
4. Repeat with an active call and an existing turn. Linking must reuse the call, preserve the turn and leave the microphone under Hermes control.

### Isolated Mac evidence

- The production builder compiled and signed a separate client against the installed [0.6.0 release](https://github.com/walidboulanouar/freefall/releases/tag/v0.6.0). One cached lookup including signature verification took 997 ms. This excludes call startup, engine connection and inference.
- A disposable client connected to an owned 0.6.0 brain in dry-run mode. It reported the Qwen 4 planner, local safety checks and disabled Freefall speech recognition. The native panel test relayed Live on, off and on using simulated Hermes call state. The managed engine exited on disconnect.
- A separate Qwen vision request identified the color in a generated blue image in 1.263 s (one sample). No personal screen, microphone or device action was used. First-run permissions and acoustic behavior still need a human trial.
- Run `python -m experiments.freefall_managed` from the checkout with the Hermes helper Python, Command Line Tools, an installed release and the configured provider. It downloads matching sources, compiles the [test entry point](../tests/FreefallManagedTests.swift) in a temporary bundle and verifies the session and Live controls. This can take several minutes.

## 0.3.0 · Join a turn and link Freefall

The following results predate R74. Use the steps above for the current monitor and Live switch.

Mac, Hermes Desktop `c9943081db` with the [provider patch](../integrations/hermes-desktop-c9943081db.patch). The packaged app used disposable profiles, its real local chat backend, a silent input stream, local Kokoro Heart synthesis and muted playback. Native controls were exercised in the actual renderer. No personal chat history, microphone recording, screen capture or physical scroll was required.

### Reproduce in Hermes

1. Select **Full Duplex** in **Settings → Voice → Conversation → Call Type**. In a new local chat, type “Use one background subagent to compare three rail itineraries. Show me the best option and why. Use no files or external tools.”
2. While the square is visible, click **Talk to Hermes**. Leave Freefall off. Expect a short check-in. Ask “How’s it going?” The existing turn and its clickable subagent should stay in the thread. Check that the progress line reflects this job.
3. During the spoken answer, say “Stop.” Speech should stop. To end voice, click the red phone. The square belongs to the chat turn. The queued draft, steering controls and background work should remain available.
4. Try a second run. Join after the parent responds while the child is still active. Wait for the final answer. No extra prompt should appear on your behalf.
5. Once linked using R74, ask “What’s my latest Freefall task?” Minimize Hermes while it speaks. Check the caption panel and **Interrupt**, restore Hermes, then unlink. Disconnecting the companion should leave the call up. [Scope, suggestions and scroll reviews](REALTIME_PROVIDER.md#bring-a-freefall-task-into-hermes) have separate controls.

### Packaged acceptance evidence

| Scenario | Observed |
| --- | --- |
| Fresh chat, unsent draft, busy turn and restored idle chat | Exactly one Talk control and one adjacent monitor. Entering a call replaces Talk with a hangup control. The square remains available while the turn runs. |
| Join during a held answer | One capture, one check-in and one final playback. A completion during microphone startup won the race and played once on its own. |
| Public commentary between tool calls | “I checked the routes” followed by “I checked the times.” No replay during the unchanged interval. The private reasoning fixture stayed out of synthesis. Ending voice before the result left the turn running. |
| Join during native delegation | The parent reported “I’m checking both routes.” Its repeated check-in was suppressed. The second playback was the delegated answer, “Blue is faster by 9 minutes.” |
| Join after the parent released the turn | The existing child roster produced one background check-in. The same calculation returned once. Neither the raw child goal nor a previous reply was read aloud. |
| Freefall launched or attached, both engines | A native task request received only title and status. One declined scroll sent zero commands. One accepted review sent a single scroll whose direction was verified against the synthetic viewport. Unlink requested a quit only for the owned process. |
| Optional help when a task needs input | An active task changed to `needs_input`. A single native side question returned “Check the arrival time first.” once. A second run deliberately requested `freefall_task` from the side question. Hermes denied it before dispatch, no action reached Freefall and only the final suggestion played. |
| Minimize, restore and disconnect | The panel followed Speaking and Listening while minimized and hid on restore. Terminating the linked fixture mid-turn left the call active through final playback on each engine. |

**Evidence boundary.** The two delegation runs used the native `delegate_task` lifecycle with a scripted parent and an isolated provider adapter. The child request used GPT-6.2 Sol for one fixed, tool-free arithmetic question. The parent relayed its actual answer. The other chat scenarios used a scripted provider. Audio counts are completed playback events, excluding synthesized warmup clips. These runs check routing, delivery and lifecycle. They do not measure acoustic interruption, recognition accuracy, unrestricted model routing or end-to-end latency.

The Freefall checks covered the installed 0.4.0 engine and upstream 0.6.0 source at `fa158a3` in the bundled Python runtime. The control socket, MCP protocol and engine ran locally. A disposable Mac application stood in for the GUI, with synthetic images, consent decisions and targets. The production companion has no automatic approval path. Keep the signed app onboarding, real user permissions, focus and physical movement checks open until observed on the target versions.

### Regression checks

Run the Python and JavaScript suites from the [README](../README.md#verification) and the [companion checks](REALTIME_PROVIDER.md#install-and-verify). For the composer integration, copy [hermes-controls.test.tsx](../integrations/hermes-controls.test.tsx) next to `portal/` in the patched Desktop composer directory under a `.test.tsx` name. Point `REAL_PLUGIN` at the absolute path of this checkout’s `desktop/plugin.js` and run that test with Desktop’s Vitest installation. The combined patch also contains host coverage.

The local checks passed 394 Python tests, 264 JavaScript tests and 135 focused Desktop tests with zero skipped. The Swift harness also passed. Hermes plugin validation passed with a warning about internal Hermes imports, including the tool-call identity API. Recheck those APIs and the native provider slot when updating Desktop.

## 0.2.0 · Earlier voice and background trials

## What works

Two timed runs used the actual Desktop plugin code in Chromium with an in-memory Desktop SDK bridge. Generated English speech went through Web Audio, the plugin’s detector, local faster-whisper base, the selected real Hermes model client and local macOS synthesis. A real Hermes parent launched an inference-only leaf. A bridge supplied the chat ID and model selection and invoked the backend handlers directly. These are integration trials. The bridge did not simulate transcripts, model output, child events or generated audio. There was no Freefall dependency.

| Observation | First trial | Follow-up trial |
| --- | ---: | ---: |
| Child running | 52.29 s | 20.24 s |
| First public finding observed | 66.44 s | 23.26 s |
| First foreground playback | 69.78 s | 28.56 s |
| Injected correction to browser pause | 75.7 ms | 92 ms |
| Correction playback finished, same child running | 88.34 s | 45.06 s |
| Child completed | 140.82 s | 55.03 s |
| Spoken completion notices | 1 | 1 |

Times in seconds start at harness launch and include setup. The two tasks differed in length. These observations are not percentiles. The worker was writing a guide while the foreground answered a question about the Moon. The first trial revealed a 16,000-character display limit and a correction that changed details. The follow-up included the interrupted draft as unplayed context, retained the original facts and returned 7,001 characters. A regression test now checks a 21,000-character result. The plugin preserves the full summary supplied by Hermes. The host may impose its own limit.

A separate confirmed comparison produced the correct $4 difference between four $6 tickets and a $20 pass. A separate live cancellation test observed the same child move through running, stopping and cancelled. No tool execution was requested. No live credentials, recordings or private tasks are part of the fixtures.

## What remains open

The built-in microphone returned 16 kHz mono samples. The MacBook Air speakers were selected but muted at zero output. Two spoken calibration phrases produced no matching recognized words. The mute state was preserved. Neither echo rejection nor acoustic barge-in has passed. The configured Apple speech workers were absent on the test machine. The explicit local alternatives were used for the digital trials. No automatic fallback is permitted.

### Mac speakerphone acceptance

1. Confirm that the selected microphone and speakers are built in and audible. Use a quiet room. Select available recognition and playback providers in Full Duplex settings.
2. Start Live voice in a local chat. Ask for a background comparison long enough for two voice exchanges. Verify the goal before choosing Run.
3. Ask a separate question. Interrupt the spoken answer with “Wait, make it shorter.” Check that the original playback stays silent and the correction keeps the same facts.
4. Observe an intermediate finding while the worker is running. Confirm the same child is still running after the follow-up, then verify its output and one completion notice at a quiet gap.
5. Stop Live voice during a different task. Check that capture ends while the job continues. Use Cancel task separately and verify a cancelled state. Repeat with speaker-only audio as a negative control.
6. Record acoustic onset to silence, end of speech to first audible reply, false stops and missed speech. Repeat under load. Report English and Taglish separately with a recognizer qualified for each.

## 0.2.1 · First-run and concurrency checks

A third digital trial used the default provider settings with the Apple speech workers absent. **Use once** offered cached English Whisper and the macOS system voice. The synthetic microphone was still closed before **Start**. The browser output was muted. This trial used the same Desktop SDK fixture and real inference path as above.

The child started at 22.20 seconds and reported its first finding at 24.47 seconds. The injected correction paused browser playback in 78.1 ms. The shorter answer finished at 46.01 seconds with the original child still running. At 56.22 seconds the child returned a 6,873-character guide. The player completed one notice. Timing starts at harness launch. The 78.1 ms observation measures browser pause only.

The automated suite also exercises two temporary Hermes profile homes, a mismatched route, a chat switch during synthesis, cancellation during an in-flight progress check, and the case where a completion joins an answer. A spoken stop holds announcements until the next question. A reply at the host's length limit leaves the announcement for a separate quiet gap. The last two conditions were tested separately after the digital trial. The installed multi-profile Desktop check and live acoustic trial remain open.

## 0.2.3 · Restored Desktop chat

Desktop returned a missing-session error for a restored tab after a gateway change. The plugin now asks for the catalog through the focused chat’s exact local connection. Only a missing session permits a second catalog request to the same profile. A profile mismatch, invalid parameters and a permission refusal each stop the check. The alternative model is identified before Start.

On the Mac, the installed composer reached **Use once**, then displayed the profile model, text destination, local English recognition and macOS synthesis choices. Cancel returned Live voice to off. This check ended before capture. The digital voice and child measurements above used a different model and do not qualify the profile model or live audio.

## Local trial after 0.2.3 · MLX Whisper Large v3 Turbo

The default Hermes profile used its local `mlx_stt` command provider with one cached Turbo checkpoint. Full Duplex used the macOS system voice. A generated English WAV passed through the plugin’s Hermes transcription route with an exact text match. The standalone worker reused one process for two turns and exited on release. These measurements used an M2 Mac under substantial memory and disk pressure.

With the MacBook Air microphone and speakers selected, a five-second speaker-to-mic calibration yielded no matching words. During the user’s Desktop trial the recognizer returned two transcripts after 13.9 and 16.6 seconds. A new start received HTTP 409 while the second transcription was still running. The renderer now sends up to 40 frames per packet for the turn-based Hermes provider and retries only the specific busy-turn refusal. Stop and revision changes invalidate pending retries. Other recognition paths keep their previous packet sizes.

In a separate backend check, a tool-free Hermes child was running at 102.5 seconds. The foreground model answered at 103.8 seconds. macOS synthesis timed out before the correction could be tested. The same child produced a finding and completed with 8,338 characters at 164.1 seconds. Times start at diagnostic launch. Audible interruption with a concurrent worker remains an open acceptance check.

### Independent background agent

A separate backend run selected Qwen for conversation and GPT-6.2 Sol via the Codex subscription for the tool-free child. The child was running at 6.3 seconds. Qwen returned a two-sentence answer at 7.5 seconds and a shorter correction at 11.1 seconds. The test synthesized the first 120 characters of each response into WAV without playback. The same child was still running at 13.3 seconds and returned 3,026 characters at 28.3 seconds. This isolates the model routing and preserves the acoustic interruption check for Desktop.

### One-click and preview checks

Desktop subsequently logged a macOS speech timeout, a 40-second recognition timeout and another busy-turn refusal. The local update removes the routine Start step and uses a live microphone meter, provisional MLX captions and the recognized question while waiting for the reply. Shortening the MLX window to eight seconds produced a repeated phrase on a generated sample. With a ten-second window, the worker transcribed the same test WAV correctly in 3.41 and 2.98 seconds after loading. These are worker measurements. Partial vegetable-guide samples changed the requested quantity, which is why only final recognition can propose a task and Run remains explicit.

### Speech gating on the test Mac

The local MLX command worker now verifies speech using the existing Hermes Silero v6 ONNX asset on CPU. This is local worker configuration, outside the public plugin. A fresh installation needs its own speech-aware provider. The renderer qualifies a potential local interruption across three 32 ms frames. The audio-level check can quiet playback before speech is confirmed. Speaker identity, nearby speech and acoustic echo remain open.

Using the plugin’s Hermes recognizer on generated test audio, silence, broadband noise, a steady hum, repeated clicks and fan-like noise all returned empty text. The correction and task request returned usable transcripts in 2.67 and 3.00 seconds. These are file-based tests. Only an acoustic test can establish behavior under live speaker playback.

### Nemotron streaming on Apple Silicon

The test Mac used a dedicated Python 3.14 environment at `~/.hermes/voice/nemotron/env` with `mlx-speech==0.6.0`, `mlx==0.32.4` and `mlx-metal==0.32.4`. To replicate, create that environment, install the three packages with dependencies, and place the complete [community int8 conversion](https://huggingface.co/appautomaton/nemotron-3.5-asr-streaming-0.6b-int8-mlx/tree/de9c8563472a2459054fb931b9d9e73affb601a9) directly in `~/.hermes/voice/nemotron/model/`. Verify the model.safetensors SHA-256 against the published file. The gateway needs NumPy, faster-whisper with its Silero ONNX asset, and ONNX Runtime. Restart the gateway after installing the plugin backend, reload the Desktop plugin, then select **Nemotron streaming · English only** in Full Duplex settings. This choice leaves the global Hermes speech provider alone.

This early build sent 320 ms packets of 16 kHz mono PCM. A rolling second of audio is checked locally for four of five 32 ms frames scoring at least 0.7 for speech. After detection, buffered audio and new packets enter one streaming session. The worker discards the session after finalization and can reuse the loaded model for 120 seconds. Cancellation discards the worker. A sound can still quiet playback before the speech check. This gate cannot identify the speaker.

On a generated 3.76 s background request, unpaced decoder compute took 12.04, 5.23, 4.20 and 2.88 s at 160, 320, 560 and 1,120 ms respectively in an initial sweep. All four got the final sentence right. The prototype uses 1,120 ms for throughput. In the paced 560 ms trial, first words appeared at 1.39–1.45 s, with final text 2.61–2.71 s after the input ended.

In a separate paced run using the pinned runtime and plugin handlers, the first 1,120 ms request produced a caption 4.16 s from onset and final text 2.72 s after the last sample. Repeating it warm gave 1.68 s and 0.63 s respectively. Both produced three provisional captions. The 1.24 s correction “Wait, make it shorter” returned correct final text without a preview. Silence, broadband noise, clicks, hum and fan-like audio produced neither captions nor final words. These are individual file replays, excluding microphone endpointing, conversation and playback. They establish neither live acoustic performance nor a ranking against Kyutai or Parakeet.

The same replay against the installed plugin files after moving the worker to its final location emitted first words at 1.54 and 1.51 s, with final text 0.41 and 0.35 s after input. The banana question and correction ended with 0.36 and 0.70 s of recognition lag. All five non-speech inputs stayed empty. The spread across runs makes a single latency guarantee premature.

### P3 local Voice ID trial

P2 on the built-in microphone and speakers failed the user test. Desk noise and acoustic echo interrupted synthesis. The renderer had cancelled playback before the Python speech gate could reject noise. P3 keeps Nemotron playback active through energy-only candidates and fences stale speaker decisions by turn and chat.

The CPU verifier used the published WeSpeaker English VoxCeleb ResNet34 LM ONNX weights. A disposable profile received the three Fangjun enrollment files and a fourth Fangjun confirmation file from the [sherpa-onnx release](https://github.com/k2-fsa/sherpa-onnx/releases/tag/speaker-recongition-models). Pairwise training scores ranged from 0.61 to 0.66. The separate check scored 0.62 at 960 ms. The candidate threshold is 0.42. These few recordings do not calibrate a population error rate.

In one direct handler test, enrollment took 2.31 s. Replaying the confirmation as 320 ms packets emitted a speaker match after 960 ms of input and 208 ms of computation. Two different speakers, generated macOS speech and clicks produced no match in the first 1.6 s. Deletion left the profile empty. These runs did not test live acoustic overlap. Earlier checks with severe system load took multiple seconds. Try the same desk tap, speaker-only reply, shorter correction and background task after enrollment. Check missed short utterances and how often nearby speakers cause a false interruption.

A separate trial of the installed plugin used four generated English samples in a temporary profile and a fifth clip for recognition. The first two 320 ms packets produced no text. Packet three confirmed the voice, packet four returned “Wait, make it” and the final packet returned “Wait, make it shorter.” The test deleted its template. No user enrollment or speakerphone test is implied by that result.

### P3 maintained speaker verifier

On the M2 MacBook Air we compared three CPU models with sherpa-onnx 2.0.4 and two inference threads. The built-in microphone delivered 28.54 s of usable input in a timed 32 s check. Nine speech segments were separated by pauses. The first three created an independent temporary reference for each model. Six additional phrases tested a match. The negative controls were three other speakers from the sherpa-onnx release and five generated English clips. We held the similarity threshold at 0.42. No recordings or benchmark templates were saved. This is a small local comparison with one target speaker.

| Model | Median / p95 verification | User accepted | Other clips accepted |
| --- | ---: | ---: | ---: |
| 3D-Speaker CAM++ | 22 / 23 ms | 5 of 6 | 0 of 8 |
| WeSpeaker CAM++ LM | 51 / 61 ms | 5 of 6 | 0 of 8 |
| WeSpeaker ResNet34 LM | 140 / 351 ms | 5 of 6 | 0 of 8 |

Timings cover warm embedding extraction and comparison across 13 eligible windows, excluding capture and model load. The original 18-frame speech gate excluded the shortest phrase on all three paths. 3D-Speaker took about 0.99 s from the start of a trimmed sample to the first match in a 320 ms packet replay, including 0.96 s of buffered audio. This is an estimate, excluding Desktop transport and audible stopping time. Matching the code-switched sample tests the speaker only. Nemotron is still configured for English.

The selected build now allows a speaker check at 12 high-confidence Silero frames (384 ms), while still requiring four strong frames out of five and the same independent Voice ID threshold. A separate replay with this build accepted the fixture speaker, rejected two other speakers, generated speech and clicks, and delivered the correct correction through Nemotron. The original microphone comparison cannot be rescored because its audio was discarded. Retest short phrases and simultaneous speaker output live after a fresh four-phrase enrollment.

The installed post-change route also rejected 12 complete negative recordings streamed in 320 ms packets to a disposable fixture profile. Silence, broadband noise, clicks, fan-like audio, hum, five generated macOS speech clips and two other speakers all produced no speaker match or text. The decoder stayed unloaded. This covers digital playback and does not measure echo returning through the room.

## P3 local integration · 2026-12-30

Hermes Desktop [routes Live delegations through the composer](https://github.com/NousResearch/hermes-agent/blob/ce83d7d1db9ca569cdf5137d5a94a560175f9f4e/apps/desktop/src/app/chat/composer/hooks/use-composer-voice.ts). That path runs a new prompt. Full Duplex already has a confirmed, separately configured Hermes subagent. Its completed answer goes straight to the local Hermes transcript with an [in-place SDK refresh](https://github.com/NousResearch/hermes-agent/blob/ce83d7d1db9ca569cdf5137d5a94a560175f9f4e/apps/desktop/src/sdk/index.ts). No new prompt or vendor Live session is needed.

Following [Desktop Live’s prewarm pattern](https://github.com/NousResearch/hermes-agent/blob/ce83d7d1db9ca569cdf5137d5a94a560175f9f4e/apps/desktop/src/app/chat/composer/hooks/use-voice-live-prewarm.ts), start loading local weights on Live activation once mic access is granted. Send no PCM during warmup. The normal speech and Voice ID checks still precede decoding.

On the M2 Mac, four runs paced the same synthetic “Wait, make it shorter” clip with 700 ms trailing silence into the plugin API, with a fresh MLX process each time. Time from clip start to correct final text was 4.518 s cold, 3.288 s prewarmed, 3.249 s prewarmed and 3.871 s cold. The two-run means differ by 0.926 s. This excludes Desktop transport, the talker and playback.

A separate provider check launched a tool-free GPT-6.2 Sol child. Qwen answered a recognized correction while that child was running. The watcher wrote one confirmed goal and one attributed answer containing the entire 2,515-character result in a temporary Hermes session. A second progress read returned the same result. This check used synthetic speech and did not play audio. The fallback macOS WAV renderer took 10.18 s and 7.34 s. The normal Desktop player uses local speech synthesis directly when available.

### Automatic delegation and project spellings

The follow-up build removes the Run proposal. Across four real Qwen calls the talker answered a banana question and a two-sentence Moon question, requested missing drafts, and returned the handoff signal for a 20-vegetable guide (0.73 s for the routing response). In a fresh integration run, the installed plugin received the intended text directly after a microphone trial misheard “write” as “rate”. The real Sol child reached running in 36.26 s and finished 66.46 s after dispatch began, including setup. The writer saved the final request and all 4,929 answer characters in Voice test setup, including item 20. This path exercised the installed backend outside the Desktop renderer.

A local synthetic Samantha clip produced “We use deep gram and MLX with” as a partial and “We use deep gram and MLX with Hermes.” at finalization. Given the three canonical terms, the renderer restored “Deepgram” in both. This is a single spelling check. The project vocabulary does not resolve ambiguous verbs. End-to-end microphone interruption with the automatic router still needs a live pass.

Desktop verification after reconnect used **Reload** on the Voice test setup tab. The native conversation timeline showed the guide request, and the assistant message displayed the Sol attribution, carrots at item 1 and beets at item 20. That manual reload verified chat persistence. The in-place refresh callback is covered separately by an SDK test.

## Native chat and single talker · December 30, 2026

The earlier Mac trial in **Voice test setup** reached the selected thread. The parent answered “Beets” and “Sweet potatoes” on consecutive turns. The user saw a native subagent. For the vegetable website, the recorded tool calls showed a launch followed by steering, and the asynchronous result was delivered to the chat. That build prefixed task instructions and announced a generic child event. It did not establish reliable spoken answers.

The revised build sends the final transcript verbatim. A child lifecycle event carries activity state. The selected chat’s public text supplies the spoken result. Desktop tests simulate the composer, event stream, transcript recovery and audio player. They cover a quick answer during a pending summary, stale summaries after a correction or project switch, backchannels, interruption, missed replies, input priority and cross-window isolation.

The configured Qwen model received five text requests through the Python reply handler. The website report became a spoken description of the 20-vegetable offline site. The equation had both roots, the log explained why the server failed to start, a quick sum returned four, and the website request routed to chat. Wall time was 25.26 seconds on the first request and 0.15–0.31 seconds for the next four under variable host load. These are individual handler timings. They exclude recognition and speech playback.

A second check loaded the installed Desktop module and the installed Python handler together. A simulated composer and public chat events exercised the real Qwen provider. Capturing the words destined for playback confirmed a direct answer, one original website request, one acknowledgment and three short reports. The equation came through as “The equation x squared equals four has two solutions, positive two and negative two.” This check used no microphone, speakers or real task execution.

**Repeat on the Mac.** Ask for a short comparison in the background. Check the original transcript and the parent’s actual decision. While work is running, ask a simple question, say “mm-hmm” and then “Wait, make it shorter.” Verify that only the correction ends playback. Check the spoken summary against the public result, the owner glow and the surviving job. Repeat with an approval pending and with a different project selected. Acoustic acceptance for this revision remains open.

## P4 and P5 on Mac

Desktop build `b7c66ff` and backend `9185e48`, Hermes Desktop `a6a7059`. The installed plugin and Desktop files match the tested source. The isolated suites passed 92 JavaScript and 50 Python tests with zero skips. Desktop showed Qwen as talker, Nemotron English recognition, local term correction, Voice ID and macOS playback. The optional additional shortcuts were off.

**P4 evidence.** The installed Desktop module and Python handler produced a real Qwen response to a disposable question. A simulated word boundary and interruption wrote exactly one user row and one complete assistant row with a marker to a temporary Hermes store. No second prompt was sent. Two separate process launches recorded 2.924 s and 20.585 s to the first complete Qwen answer. These include client initialization under uncontrolled load. Neither used a real microphone or speaker. Other tests used event fixtures for a stale completion, an unanswered decision, a short answer after a chat switch, and a late playback callback. A separate store test held the real conversation lease and verified the refusal, release and subsequent save.

The composer confirms that the addressed surface claimed the words. It cannot establish that a particular child consumed them. The current code uses available turn and child IDs and warns on a possible miss. A public question must finish playback before a short answer can return to the same chat for up to 30 seconds. Only native controls can grant approvals. The queue holds up to 24 saves in memory and retries explicit busy refusals for about five minutes per exchange. Quit, profile change or prolonged contention can prevent a save. Strict proof of steering, assistant-authored suggestions, busy-chat refresh and physical word alignment remain open.

**P5 evidence.** One synthetic set of 32 text prompts was evaluated twice, alternating policy order per case. The reference calls the configured Qwen talker on every case. The candidate first applies the Desktop routing helper including its optional shortcuts. The reference differs from the installed defaults, which already send obvious project and background requests straight to Hermes. Each scored prompt requested only a destination. The provider received the prompt without its label. No work was submitted. No worker was launched by the probe. Other machine activity was uncontrolled.

| Language | Policy | Correct routes | Errors | Median correct decision |
| --- | --- | ---: | ---: | ---: |
| English | Talker | 22/24 | 2 | 140.0 ms |
| English | Direct rules plus talker | 23/24 | 1 | 131.4 ms |
| Taglish | Talker | 8/8 | 0 | 128.8 ms |
| Taglish | Direct rules plus talker | 8/8 | 0 | 126.4 ms |

First handler call 2.214 s. No request failures. Python process peak resident memory was about 193 MiB, excluding Node, Desktop and model hosting. Both policies sent a simple version control question to chat. The model-only run also routed a general testing question there. Model variability may explain the difference. Each policy has fewer than 100 correct results per language, so p95 is withheld. This is a routing smoke test. It provides no acoustic, answer-quality or Taglish recognition evidence.

**Repeat the probe** from the checkout with Node available, the Hermes Python environment and an explicitly configured provider. The provider receives the synthetic prompts in `experiments/route_cases.tsv`. Use anonymous setup labels. The report contains numeric case IDs and metrics.

```sh
python -m experiments.route_probe "$PROVIDER" "$MODEL" --setup mac1 > /tmp/duplex-routing.jsonl
python -m experiments.routes < /tmp/duplex-routing.jsonl
```

**Next controlled run.** Use new held-out prompts in both languages, paired by case, startup and worker load. Compare current defaults against the opt-in switch directly. Test ASR and playback on built-in speakers and mic. Record a genuine correction, an unrelated backchannel, a lost steering race and an approval. The default local detector waits for 22 quiet frames of 512 samples at 16 kHz, nominally 704 ms. Compare the optional adaptive wait against hesitation and false endpoint rates before changing the default. The settings report measures the last loud frame to the first quick playback callback, excluding acknowledgment and mixed notices. It cannot prove audible playback or a native task’s end-to-end delay.

## P3–P5 · First words on Apple Silicon

[Run the spoken rehearsal](live-check.html) in a local test chat. Compare the first turn with a repeat. Record the actual words that arrived late or disappeared. Check interruption separately from first caption speed.

### What changed

Use five 32 ms frames per steady packet instead of ten. Initial audio includes pre-roll. As soon as Silero and the local speaker check pass, the accumulated prefix enters the same streaming decoder as later packets. Previously a positive match returned before decoding and needed another packet. The installed model supports several right contexts. The two warm direct-handler trials with context (56, 6) had medians of 741 and 733 ms. The intervening (56, 3) trial had a median of 841 ms. Each used the same five clips. The build uses (56, 6). No additional recognizer or decision model runs.

### Desktop code and local handler replay

Replay generated 16 kHz mono English samples through the actual Desktop frame handler in Node at 512 samples per 32 ms, with local IPC to the Python start and chunk handlers. Use a disposable synthetic speaker reference and the real Silero, CAM++ and Nemotron models. Replace the host state and the final answer callback. This measures elapsed time from clip start to the first nonempty caption callback. It excludes the Desktop network bridge, UI paint, microphone, speaker path and answer generation. The in-app First words metric instead starts when the detector declares speech. It excludes turns with no early caption. Neither metric measures audible latency.

| Clip | Prior build fc66646 | Revised build |
| --- | ---: | ---: |
| First turn after worker launch, days in a week | 1,510 ms | 1,524 ms |
| Wait, make it shorter | 1,400 ms | 1,343 ms |
| Banana | 1,397 ms | 723 ms |
| Days in a week | 1,380 ms | 740 ms |
| Vegetable guide | 1,377 ms | 726 ms |
| Moon explanation | 1,793 ms | 726 ms |
| Median of five warm turns | 1,397 ms | 726 ms |

Final words matched the previous build on all six turns after ignoring case and punctuation. This comparison used a single synthetic voice and reused some enrollment material. It cannot establish word error rate, speaker accuracy or GPT-Live parity. The warm median quiet wait was 704 ms in both runs. Median final decode after the wait was 104 ms before and 87 ms after. The short interruption and initial model load need more work.

A repeat with the installed files during gateway startup measured 737 ms warm median and a 3,109 ms worst warm caption. Additional high-load attempts included a 503 and an expired turn. In the latter, a decoder response arrived after 18 seconds. The 15-second idle timer ran during decoding. The fix disarms it during processing and rearms it after each nonfinal packet. A regression test checks both states and cleanup. A separate run of the installed handlers with an artificial 16-second first decode accepted the final packet and released the turn after 16.06 seconds. The worker read timeout is still 20 seconds. A busy Mac can still miss turns. One failure remains unexplained. Do not infer a reliable p95 from these runs.

### Loaded Mac after the timer fix

A final replay with the installed files and the gateway running completed five of six clips. The first caption took 6.37 seconds on the initial question. The short correction produced only a final transcript. The four other warm captions arrived after 2.62 to 3.83 seconds. Five final transcripts arrived 8.17 to 22.13 seconds after clip start. The last clip exceeded the separate 20-second worker read limit and returned a 503. No in-flight turn expired as idle. The bridge was synthetic and the system was heavily loaded. The one-minute system load average reached 115.77 near the failure with roughly 1.2 GB disk free. These conditions do not identify a single cause. No user apps were stopped. The busy-Mac acceptance check remains open.

### Acceptance

Run the same prompts once with default settings and once with only sentence-dependent pauses enabled. Compare the caption, silence, recognition tail, routing and first useful playback in the same window. Keep the full native result and task history for inspecting steering. Record false interruptions, ignored corrections and duplicate or missed notices. Real built-in audio, a concurrent native child, non-owner speech and Taglish remain separate checks. Nemotron in this build uses English. A bilingual acoustic comparison needs a supported recognizer.

## P3–P5 · Local voice session and a disconnected gateway

The local Mac test used the actual Desktop frame handler in Node, a simulated local profile registry, a disabled REST client and no catalog. A real loopback WebSocket connected to the Python helper. The local Silero gate, temporary synthetic Voice ID and Nemotron processed six paced English samples. All six produced captions and a correct final transcript after normalizing punctuation and case. The cold first caption took 1,647 ms. The five warm times were 1,356, 728, 734, 713 and 711 ms. The 728 ms median was similar to 720 ms on a separate direct-handler run. This comparison does not establish a faster time to first words.

A separate transport test replaced the decoder with a no-op. The same 160 ms of PCM went through the shared packet handler on localhost. Two passes per transport, 110 timed requests per pass after ten warm-ups, used persistent HTTP and WebSocket connections in REST / WS / WS / REST order. JSON with base64 used 6,906 application bytes per packet and measured 4.93 and 6.59 ms median round trip. Binary used 5,129 bytes and measured 0.51 and 0.50 ms. This isolates transport overhead and excludes Desktop IPC, inference, playback and acoustic latency.

The installed helper opened five sessions in 216, 5, 2, 2 and 2 ms through a test client with a stub registry and disabled gateway calls. The configured Qwen provider answered and macOS synthesized audio. The production gateway stayed up. In the physical test the Hermes process opened the socket, reached Listening, and saved a transcribed microphone check. The talker narrated how to respond. That trial failed the spoken-answer check.

The follow-up build requests a strict response object from Qwen, validates the single public field and refuses drafts and truncated output. A nine-request provider replay covered repeated audio checks, color, contextual follow-up, native handoff, a technical summary and a correction. The handoff was checked as a route, without starting real work. Repeat the acoustic test and native work test after activation.

### Native Call Type on the local Desktop build

The installed Desktop checkout and original packaged stamp were both at a6a705983d. The host patch passed 96 targeted tests in eight files. The plugin passed 62 Python and 111 JavaScript tests. The staged bundle passed signature checks and mounted in an isolated test profile with simulated startup. After installation, the original profile reopened Voice test setup. The Voice options menu identified Full Duplex, the Call Type dropdown showed it as selected alongside the stock choices, and the composer showed one Talk to Hermes button. The separate listening and speaking fields still describe the stock chained engine. Full Duplex uses its plugin settings.

A post-install Node check drove the installed provider through its real socket and Qwen endpoint. The test set the Desktop gateway flag to closed while a reply was in flight. Both the color question and its follow-up were answered. The offline action never reached the simulated composer. Restoring the gateway flag did not replay it. An explicit retry reached the simulated composer once. The production gateway remained online. A separate no-REST check returned “Yes, I can hear you.” and synthesized local audio without playback.

### Full Duplex audio devices

The Call Type extension passed 51 targeted host tests. The plugin passed 62 Python and 120 JavaScript tests. The isolated Mac renderer enumerated both built-in and Bluetooth devices and accepted a silent player routed to MacBook Air Speakers while JBL was the system default. The installed settings showed both menus on System default after restart. No microphone recording or audible playback was used for this check.

### D9 · Smart Turn and tap rejection

Local M2 MacBook Air, Smart Turn v3.2 CPU, single-thread ONNX Runtime. The initial six synthesized phrases separated three complete turns and three unfinished phrases. Across 44 scores on 11 clips at four release lengths, feature extraction and inference took 44.6 ms median and 46.7 ms p95. These are classifier timings. Speech synthesis and model answer time are separate.

A paced WebSocket replay used synthesized English speech, a temporary speaker reference, Silero, CAM++, Nemotron and the Desktop controller. The first replay split the Moon explanation on a stale pause. Requiring fresh evidence after a speech restart kept the complete sentence in the repeat. The banana question with and without an injected decaying impulse reached the endpoint after 448 ms each. Three unfinished phrases waited 1,280 ms. The combined question resumed after a pause and committed once. A further replay used four simulated taps in each of Listening and Speaking. It produced zero positive meter readings, hints, submitted turns, ducks or playback stops. “Wait, make it shorter” triggered one playback stop and one committed correction. The player was instrumented and silent. This test did not exercise room echo or the user's microphone.

For an acoustic check, tap twice during Listening. Say “Can you tell me about” and pause for about three quarters of a second before “why the Moon has phases?” Tap during playback and then say “Wait, make it shorter.” Check that the question stays together and that only the spoken correction cuts in.

### D9 · Backchannel replay

A local WebSocket replay used temporary enrollment, final text inputs, a real Qwen talker and macOS speech. The player was silent and timed from generated WAV data. The chat writer was instrumented. Five fixed local cues prepared in 5.70 s total on the pinned output route. An unfinished clause triggered a listening cue without a saved exchange. After a continuation, a follow-up with 970 ms of injected model delay started “Hmm” at 652 ms and started its actual answer at 2,852 ms. The next quick answer had no filler. Three answers produced three save calls and the cues produced none. These timings exclude microphone capture, recognition and room acoustics.

Test aloud in one chat. Pause after “Can you tell me about…” for about a second and a half, then say “why leaves change color?” During the answer say “Mm-hmm.” Then ask “And what about evergreens?” and try “Okay, but make it shorter.” Check that a listener sound keeps playback alive, a correction cuts in and filler stays out of chat. A quick answer should skip the optional waiting cue.
