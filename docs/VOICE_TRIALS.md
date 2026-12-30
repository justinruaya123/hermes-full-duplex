# Voice and background trials · 0.2.0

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
