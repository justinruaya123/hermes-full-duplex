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
