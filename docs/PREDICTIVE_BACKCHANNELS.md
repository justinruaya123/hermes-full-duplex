# D9 · Predictive listener experiment

**Recommendation.** Trial [Streaming Turn v0.7](https://huggingface.co/jptaylor/streaming-turn) alongside Smart Turn for longer English turns. Keep it off by default until a live speaker test. This is an experimental public checkpoint. Its author reports that the cue never fired in six short bot sessions. It predicts a time to show attention, with no knowledge of whether the speaker asked a question or authorized a task.

## Alternatives

| Model | What it predicts | Fit here |
| --- | --- | --- |
| [Streaming Turn v0.7](https://huggingface.co/jptaylor/streaming-turn) | Listener opportunity in the next half second plus expected future voice activity | 4.2M parameters, 17.8 MB ONNX, runs in the current Python environment |
| [MaAI BC](https://github.com/MaAI-Kyoto/MaAI/blob/main/readme/vap_bc.md) and [BC Type v3](https://github.com/MaAI-Kyoto/MaAI/blob/main/readme/vap_bc_type.md) | Timing, with additional reaction types for BC Type | Worth revisiting with a synchronized playback reference. The older timing documentation lists English but is inconsistent on language support. The published v3 type results use Japanese. |
| [Pipecat backchannel detector](https://huggingface.co/pipecat-ai/backchannel-detector) | Whether a person speaking over a bot wants the floor | Small candidate for distinguishing a listener response from a correction during playback. It solves the opposite direction. |

## Signal path

```mermaid
flowchart LR
    Gate[Silero and enrolled speaker] --> Lead[Align decoder prefix]
    Lead --> ASR[Nemotron]
    Gate --> ST[Smart Turn]
    Gate --> Prefix[Align first verified listener packet]
    Prefix --> BC[Streaming Turn worker]
    ST --> End[End of turn]
    ASR --> Text[Final transcript]
    End --> Talker[Existing talker]
    Text --> Talker
    BC -. fresh opportunity .-> Cache[Ready listening clip]
    Cache --> Voice[Single speaker]
    Talker --> Voice
    End -. cancel ongoing cue .-> Voice
```

One per-turn worker processes verified 16 kHz PCM in 640-sample steps. It preserves leftovers between 512-sample input frames. It only runs for user-led turns with no recent playback. The bot input assumes a quiet listener throughout that turn, using a saturated time-since-stop field. The upstream code link was unavailable during this test, so that input mapping remains an assumption. The checkpoint and model card were accessible.

P5.2d keeps the two consecutive 40 ms frames at cue probability ≥0.45. After three seconds of uninterrupted model context it also accepts three consecutive frames at ≥0.35. After five seconds, P5.2k used a rolling mean of at least 0.28 across five frames. [P5.2t](#p52t) updates this threshold. Each score must be at least 0.20. The previous P5.2g rule required all five to reach 0.28. Each qualifying frame still requires future speech ≥0.92. The softer threshold is an experimental local choice. A dropped packet resets that context. Both paths discard predictions older than 200 ms. It limits suggestions to one per turn and at least 15 seconds apart within a voice session. The predictor never owns an endpoint. A busy worker skips a packet, discards the stale prediction and resets its recurrent state before the next clean packet. The playback echo guard still applies. The extra 4.2 second exclusion has been removed. Desktop receives fresh opportunities with normal audio packets. Realtime can also wake the event consumer when the prediction finishes after decoding. A changed turn, advanced audio clock or queued input supersedes this callback. The client checks that the same verified turn is still in progress, with no pending update or active speaker. The listener alternates “Hmm” and “Mm-hmm” when both are cached. The first cue remains available if the alternative fails. It never waits for synthesis. End of turn cuts remaining cue audio.

In the P5.2k synthetic comparison, development clips with a proposal rose from 4/24 to 8/24. The separate voices and passages from the earlier holdout rose from 1/12 to 3/12. All 24 short controls stayed quiet in both runs. This repeated holdout provides a regression check. Perceived timing requires a new listening test.

Only a fresh predictor decision can trigger a listening sound during speech. Both paths prepare “Hmm” and “Mm-hmm” locally. These clips convey attention without claiming that Hermes understood, agreed or took action.

After a turn, the native client can fill a wait longer than 1.1 seconds with a cached “Hmm” for a question, follow-up or direct request. Skip a repeat, an empty cache, new speech or a pending update. A ready reply cancels an unplayed cue. A playing cue keeps the single speaker until it ends. The talker uses the same request to answer, clarify, shorten or acknowledge a preference. Accepted task handoffs keep their existing short receipts. This adds no sentiment classifier or second model call. A listening test is still needed to judge naturalness.

## P5.2t

The local experiment now accepts five consecutive 40 ms predictions with a mean of at least 0.25 after five seconds. Every frame still needs at least 0.20 cue probability and 0.92 predicted future speech. If the latter drops before the end of a packet, cancel any earlier opportunity in that packet. The shorter, stronger paths are unchanged. Both clients can use only cached neutral audio and still apply their own playback and turn checks.

The [model replay](p52st-listener.csv) counts opportunities. The [loaded comparison](DUPLEX_BENCH.md#p52s-and-p52t) measures the client emitting audio. The technical explanation demonstrates sensitivity to onset alignment. On the original synthetic PCM the five-frame average peaked at 0.269. With the 96 ms of leading silence omitted by the simulated native onset detector, no five-frame window cleared both floors after five seconds. Keep the verification gate intact. Do not treat every long passage as requiring a sound.

## Measurements on the M2 MacBook Air

16 GB, arm64, ONNX Runtime 1.32.0 CPU, one inference thread. These are local replays. No live microphone test was performed.

* On the first six minutes of both channels of [Open Yap 1K](https://huggingface.co/datasets/TheAgenticDataCompany/open-yap-1k) preview `conv_04692967d40e` from The Agentic Data Company, 18,000 continuous steps took 0.937 ms median and 1.030 ms p95 per 40 ms. Treating each channel as a separate speaker is a timing probe. The corpus overlaps model training sources and this sample has no independent ground truth here.
* With Silero segmentation, per-turn resets and the frequency limit, the local replay produced six candidate times across 57 segments on channel one and zero across 23 segments on channel two. The 2,015 packets took 4.027 ms median, 4.934 ms p95 per 160 ms. These are proposed opportunities, not audible responses or an accuracy score.
* In 12 alternating pairs of paced, synthesized English replays over the local WebSocket with temporary synthetic enrollment, CAM++, Nemotron, Smart Turn and the Desktop controller, all transcripts and completion decisions matched. The model proposed no cue in the short tests. Excluded one warm-up. This measures the incremental cost of enabling prediction and excludes playback and answer generation.

| Paired change with prediction enabled | Median | Range |
| --- | ---: | ---: |
| First caption | +5 ms | −18 to +51 ms |
| End of turn | 0 ms | −1 to +1 ms |
| Final transcript | −0.5 ms | −12 to +21 ms |

## Reproduce the model timing probe

Download only [the pinned CPU graph](https://huggingface.co/jptaylor/streaming-turn/resolve/e09dd34d7f989fd1d0982aba5e3664a04fa71c68/streaming-turn-v0.7/streaming-turn-fp32.onnx). The loader checks SHA-256 `821140348c2f1f69e8ae06090beab53e22d1d6363645746e37a3863feb66bf83`. Run from the plugin checkout with the Hermes Python environment and a 16 kHz PCM16 WAV. No recording, transcription or playback occurs.

```sh
"$HERMES_PYTHON" -B -m experiments.listener conversation.wav --model streaming-turn-fp32.onnx
```

To trial the branch, place the graph at `~/.hermes/voice/streaming-turn-v0.7.onnx` and load the matching plugin and local helper. Select Nemotron, Voice ID, Smart Turn, macOS speech or Kokoro Heart, and **Predictive listening**. Leave that option off to use the prior behavior.

For a live comparison, explain a familiar project for 15–25 seconds. Vary the speed and add a pause without yielding the floor. Then ask a short follow-up. Repeat with a desk tap and the built-in speakers. Check for a cue at the wrong time, missing words, acoustic echo, early endpoints and whether the cue felt helpful. Evaluate Taglish separately. The checkpoint is English-only.

## P5.2u

Desktop retains ten 32 ms frames at onset, including the three that confirm speech. That can leave 224 ms of leading context. A continuous Realtime session can carry extra quiet audio from the preceding flush. Either shift changes which samples fall into a 40 ms prediction.

On the listener worker, check only the first verified packet in 8 ms blocks. A clean onset requires two adjacent active blocks with RMS at least 64 in PCM16 units, preceded by quiet blocks with RMS at most 16. For onsets between 192 and 480 ms, target 320 ms. Pad at most 128 ms or remove up to 160 ms of digital zeros. Keep noisy or ambiguous prefixes. Charge added padding against the model age so it cannot open the softer gates early. A packet gap still discards stale state and does not start a second alignment.

In the [offset replay](p52uv-listener.csv), 36 clips each had 224 and 440 ms of leading silence. Compare each score sequence to the same clip at 320 ms. Across 72 comparisons, exact sequence matches at four decimal places rose from 0 to 60. The 36 short controls stayed silent. Of 18 longer clips at each offset, agreement with the reference on whether a cue was proposed went from 14 to 12 at 224 ms and 16 to 17 at 440 ms. Identical model predictions can still produce different cues because a later frame in the same packet can withdraw an opportunity. Keep that safeguard. A synthetic reference offset does not establish when a person would welcome a cue.
