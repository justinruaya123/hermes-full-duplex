# Mac duplex benchmark · 1 January 2027

[Scorecard](duplex-bench.html) · [Roadmap](../ROADMAP.md) · [Predictive model](PREDICTIVE_BACKCHANNELS.md) · [Earlier trials](VOICE_TRIALS.md)

Original runtime `1282500` on an M2 MacBook Air, 16 GB. The integrated Desktop profile has Voice ID, Nemotron streaming English, Smart Turn v3.2, Streaming Turn v0.7, Qwen4-35B-A3B and macOS speech enabled. Prediction remains opt-in. No Freefall. No microphone capture or room playback in these measurements.

## P5.1 · Response latency on the same Mac

**Current result.** All five prediction-enabled replays produced correct spoken answers through the silent playback callback. Three warm replies took 779–840 ms. Two first replies took 1.89 and 2.00 seconds. No live mic, speakers, native chat writing or subagent ran in these tests. The result applies to the loopback WAV path. Desktop's Web Speech path for system default output is unchanged and requires a separate acoustic measurement.

### Isolating the delay

The earlier 15.918 s warm median occurred under substantial machine load. A clean rerun on the same code at `8140d03` returned a 1.987 s warm median before optimization. The exact source of the system slowdown remains unresolved. Slow packets had prevented serial processing from keeping up with the incoming stream. One previously logged packet took 2.156 s and the text for an earlier question arrived during the next trial. The second warm-up decode on the earlier run took 8.680 s versus 208 ms in the fresh baseline.

The persistent bottleneck was the system WAV route. Invoking `/usr/bin/say` independently on the same short phrase took 1.52 and 1.49 s. The previous route spawned it for every utterance and wrote each WAV to a temporary directory. The optimized local WebSocket uses one AVFoundation renderer per connection, started on demand. It returns in-memory 16 kHz mono PCM16 WAV. Desktop retains all playback and interruption control. The pinned output in predictive mode prepares only the one eligible cue. The browser and unaccelerated REST output remain available.

The first invocation after installing the isolated wheels took 6.24 s to prepare audio. Subsequent fresh processes took 841–889 ms in the paired test. After deployment, a direct installed-service check generated three WAVs in 811, 29 and 31 ms. A local Whisper base check recovered the expected words from all six independent synthesized samples, allowing numeric formatting. These are synthesis and round-trip intelligibility probes. Speaker quality, acoustic latency and echo remain open.

### Paired short questions

Same paced English clips and synthetic enrollment as the earlier run below. Two fresh helpers each received a color question. The second then received week, color and week. The baseline used the second sequence only. Warm median improvement was 60.4%. Cold means a newly started helper with the usual session warm request, without a system cache purge.

| Milliseconds | First caption | Endpoint | ASR tail | Talker | WAV preparation | Total |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Baseline first | 1540 | 448 | 59 | 1932 | 1560 | 3999 |
| Baseline warm median | 619 | 448 | 121 | 179 | 1236 | 1987 |
| P5.1 A1 · color | 1579 | 448 | 84 | 577 | 889 | 1998 |
| P5.1 B1 · color | 746 | 448 | 86 | 513 | 841 | 1888 |
| P5.1 B2 · week | 714 | 448 | 118 | 180 | 41 | 787 |
| P5.1 B3 · color | 748 | 448 | 82 | 251 | 60 | 840 |
| P5.1 B4 · week | 715 | 448 | 114 | 175 | 42 | 779 |
| P5.1 warm median | 715 | 448 | 114 | 180 | 42 | 787 |

First caption starts at detected onset. Total starts at the controller's estimated last voiced frame. Warm first captions regressed by 96 ms on these three repeats. One cold recognition request took 917 ms with 896 ms of incoming audio accumulated while waiting. The next batch caught up. Across the 54 warm packets, median round trip was 42.5 ms and the maximum was 116 ms. No p95 claim.

### Recurrence under system load

The same four-turn script ran again during a later load spike. One-minute load averaged 59.66 at launch and reached 91.73 during the trial. A Python control sum over ten million integers went from 76 ms under lighter load to 3.13 s, then 409 ms as load eased. This points to system-wide scheduling or throughput pressure. It does not identify a specific process or establish thermal throttling. Low Power Mode was off and the OS reported fair thermal state in a spot check. The spike coincided with a separate headless layout check, and continued after that process exited.

| Loaded replay | Turn close | ASR tail | Talker | WAV | Total |
| --- | ---: | ---: | ---: | ---: | ---: |
| First color question | 699 ms | 11852 ms | 7434 ms | 6638 ms | 26.62 s |
| Week | 2368 ms | 3932 ms | 233 ms | 123 ms | 6.66 s |
| Color | 480 ms | 691 ms | 273 ms | 263 ms | 1.71 s |
| Week | 1408 ms | 1847 ms | 193 ms | 72 ms | 3.52 s |

All four answers were correct. The warm median total rose to 3.52 s. On the first question a 640 ms packet took 8.78 s to return and the next batch carried 1.28 s of audio. That round trip includes gate verification, initialization and decoding. The trace cannot assign all of it to MLX. Keep this condition separate from the lighter-load median. P5.1 still needs a sustained-load check with the native client.

### P5.1g · Resource pressure and a native background run

On the 16 GB M2 MacBook Air, the kernel's thermal power budget reached its lowest observed value at 00:44:25 and 01:17:59. The second minimum preceded the layout check by 26 seconds. These values describe power policy, not a temperature measurement. The log does not establish which process triggered the drop.

With the built-in input and output selected, a real background child ran for 77 seconds. It returned 60 riddles to its parent. The local voice workers started in the last few seconds. Desktop displayed a gateway closure, followed by a local gateway ticket timeout and an eight-second roster connection timeout. The parent eventually saved the result. Three quick voice exchanges were written within one second after the parent answer. Those timestamps measure deferred saves, not acoustic latency. A fourth question went to the native chat. The first run did not establish successful interruption during child execution.

The 65 four-second samples around the call showed a maximum one-minute load of 78.4, 88 runnable or uninterruptible processes at peak and no new swap-outs. Memory pressure rose during the call. A spot check reported 5.9 GB of compressed memory and a 1.35 GB Nemotron worker footprint with 748 MB compressed. WindowServer used a median 79% of one core. Desktop rendering, remote display, the voice helper and other applications were also active. A small CPU control took up to 442 ms compared with a median of 6 ms during setup. No process was isolated as the sole cause. Avoid running build checks or a second ASR model during acoustic trials.

### P5.1h · Qwen and phrase preparation

One isolated process took 8,495 ms to import the provider module and 7,661 ms to resolve the first client under load. Subsequent client resolution took 25–36 ms and returned distinct client objects. Four streaming requests reached the first content delta in 91–266 ms. The endpoint supplied no prompt cache counts. This measures client setup and response timing. It cannot establish server-side cache behavior.

A separate eight-request loopback check used the configured Qwen provider, fixed questions and the real macOS WAV renderer. Within each question the order was stream, batch, batch, stream. Timing starts with the committed question and ends when the first playable WAV is available. No microphone, audio device playback or native tool execution was timed here.

| Question | Whole answer, ms | Phrase preparation, ms |
| --- | --- | --- |
| Color, one word | 387, 249 | 8,563 cold, 717 warm |
| Moon, two sentences | 1,011, 1,177 | 723, 593 |

In the Moon trials the lead was 62 characters and 3.4 seconds long. The remainder was ready in 338 and 224 ms. Output lengths varied. These are individual samples. The first call included starting a new renderer without a warmed cue. It does not represent a typical warm turn. Do not infer a p95 or universal speedup from this trial.

The pinned Mac route can prepare one local phrase from the structured Qwen stream. The full envelope must validate before any playback. A rejected response, a route marker or a changed prefix cannot release prepared audio. Short responses take one clip. A long response keeps punctuation and uses at most two clips, one output sink, one interruption receipt and one chat write. The in-call client cache holds one provider/model pair and resets on failure or socket teardown. Other providers keep their previous request format.

A separate installed-service check deliberately skipped Desktop's usual warm request. The first connection took 1,218 ms for setup and a further 15,802 ms through the first WAV. Reconnecting took 33 ms plus 3,432 ms. After moving code imports to the enabled helper's startup and restarting it, a new connection took 14 ms plus 2,054 ms. The three runs used the same question without microphone input. Different system load and OS caches limit the comparison. Loading code early costs memory. The helper occupied approximately 206 MiB RSS after preloading, before the model request. No local speech model or TTS process starts on login. No cloud inference is requested by preloading.

### P5.1i · Streaming recognition and local voices

On the same M2 Air with 16 GB, keep Nemotron for now. Parakeet was quicker on 15 of 23 paired captions, with a median paired lead of 180 ms. It missed “mhm yeah” entirely. Neither recognizer revised an earlier prefix during these short turns. The chat must handle corrections independently.

| Recognizer | Nonempty | First text p50 / p95 | Final delay p50 / p95 | Word edits / 182 | Exact clips |
| --- | ---: | ---: | ---: | ---: | ---: |
| Nemotron Streaming, MLX | 24/24 | 1194 / 1838 ms | 108 / 138 ms | 12 (6.6%) | 16 |
| Parakeet Realtime EOU 120M v1, INT8 CPU | 23/24 | 1013 / 1650 ms | 67 / 76 ms | 15 (8.2%) | 15 |

This is a recognizer replay. It excludes the microphone, echo cancellation, voice matching, transport, endpoint decision and talker. Each engine received one warm-up and the same 24 English clips from the local Full-Duplex-Bench suite. Take the first six contexts and six interruptions from v1_interrupt and the first six overlaps each from v15_backchannel and v15_interruption. Play signed 16 kHz mono PCM in paced 160 ms packets, ending with 448 ms of silence. Measure first nonempty text from clip start, excluding missing captions from that percentile only. Measure final delay beyond the common padding. Score lowercase alphanumeric words after dropping apostrophes. Count missing utterances as deletions. These small, correlated samples cannot establish a population ranking or Taglish accuracy.

Nemotron used the installed English stream with attention context (56, 3). [NVIDIA Parakeet Realtime EOU](https://huggingface.co/nvidia/parakeet_realtime_eou_120m-v1) used the [Talat split export](https://huggingface.co/talatapp/parakeet-realtime-eou-120m-onnx-split) at b874261b, two CPU threads, greedy RNN-T and persistent encoder and decoder state. Advance 5,120 samples per 10,080-sample window and decode four new encoder positions. The other four overlap the next window. The earlier overlapping TDT v3 experiment is separate. The replay used a shared close time, ignoring EOU as a stop signal.

| Text to complete WAV, ms | macOS | Kokoro Heart | Kokoro George |
| --- | ---: | ---: | ---: |
| First Hmm. after load | 651 | 3163 | 4504 |
| Hmm. | 23 | 152 | 189 |
| Yellow. | 24 | 157 | 168 |
| The Moon reflects sunlight. | 31 | 218 | 278 |
| As it moves around Earth, we see different parts of its sunlit side. | 44 | 409 | 456 |
| I found the problem. Do you want me to change it? | 42 | 320 | 353 |
| Peak process RSS, MiB | 136 | 766 | 757 |

After the first synthesis, each row shows the median of three renders per phrase, with the same sentence order for each voice. Measured the existing in-process AVFoundation renderer and [kokoro-mlx](https://github.com/gabrimatic/kokoro-mlx) 0.1.4 with [Kokoro 82M BF16](https://huggingface.co/mlx-community/Kokoro-82M-bf16) at a71e4d38 and 24 kHz output. Each engine ran independently with local files. Model initialization, sound device latency and acoustic playback are excluded. Heart was the faster Kokoro voice. Its warm Moon sentence took an additional 187 ms. “Hmm” lasts 1.32 s with Heart and 0.20 s on macOS, so a direct swap would change conversational timing. No listening preference was inferred.

#### Installed chat and listener checks

Using the installed WebSocket helper, the same two-sentence Moon question reached Qwen four times. On the first request of two independent connections, validated preview / first playable WAV took 821 / 1,402 and 1,022 / 1,658 ms. Reusing the second connection took 718 / 719 and 553 / 554 ms. Every preview matched the prepared phrase. These times begin after ASR, exclude device playback, and illustrate why the block may update nearly instantly with warm audio.

The real plugin in a mounted Desktop test replaced the provisional line, kept the composer free of duplicate text and removed the line across chat changes and stops. The listener replay at three synthetic reading speeds produced no mid-speech cue across 352 packets. A slow-answer acknowledgment is a separate timing policy. Verify acoustic timing with natural speech and the onboard speakers before attributing an improvement to the predictor.

### P5.1j and P5.1k · Heart and local transcript reconciliation

M2 Air, 16 GB. The default local profile used Nemotron, the configured Qwen talker and Heart MLX. Voice ID, semantic turn detection and predictive listening were enabled. The renderer kept its existing chat owner and output device.

**Worker check.** The first isolated process exceeded 20 seconds. After a direct render, two new processes produced their first short cue in 2.44 and 3.09 seconds. One process at the installed path rendered six consecutive 24 kHz WAVs. “Yellow” took 187 ms and “The Moon reflects sunlight” took 238 ms. Trimming the outer noise floor and increasing speed only for the fixed cue gave a 546 ms “Hmm” instead of the original 1.32 seconds.

**Installed socket check.** Starting Nemotron and the Heart cue together took 6.09 seconds. They warm while the desktop opens the microphone. The following four text requests used the live helper and actual Qwen provider. Timings start with a completed question, excluding ASR, speaker playback and any injected user delays.

| Prompt | First approved phrase | First WAV | First clip length | Remaining synthesis |
| --- | ---: | ---: | ---: | ---: |
| Moon, two sentences | 988 ms | 2,006 ms | 5,673 ms | 2,711 ms |
| Banana color | One clip | 786 ms | 658 ms | — |
| Rainbow, two sentences | 560 ms | 1,604 ms | 4,137 ms | 1,396 ms |
| Apple abbreviation | One clip | 1,363 ms | 2,058 ms | — |

The next clip was ready within the first clip's duration in both split cases. Session and machine load affect the results. These are separate from the earlier macOS runs and cannot establish equal end-to-end latency.

**Initial correction boundary.** The first P5.1k revision runs once on the first playback event for an eligible direct reply. There is no additional completion call, schema field or prompt change. Replaying four small text pairs 2,500 times each in Node after 100 warm-ups took 0.0033 ms median and 0.0063 ms p95 per reconciliation. These are function timings. The installed provider did not yield a correction for the ambiguous “em el ex” example. A conservative match can leave a recognition error in place. No correction is used to authorize, trigger or redirect execution.

**Acoustic feedback.** The operator reported that Heart sounded good and the interruption worked on the live call. This is qualitative feedback. No microphone audio was archived and the test did not measure interruption latency.

#### P5.1k follow-up · Before routing and after switching chats

The revised local matcher runs on provisional and final text. Four text fixtures repeated 2,500 times after 100 warm-ups with 12 project spellings measured 0.041 ms median and 0.226 ms p95 per final check in Node. This includes the full local vocabulary pass. There is no second model call for correction. The existing talker instruction now distinguishes unclear speech from a need to investigate. A text replay of the garbled vegetable request prompted a question about cauliflower. The intended edit remains unknown.

In the preceding Desktop window, three idle quick turns had a median ASR tail of 4,682 ms and a median decision time of 328 ms. Only two had first playback measurements, with a median 2,095 ms from the last detected speech frame. Five idle chat handoffs had a 773 ms median ASR tail and two busy handoffs had a 92 ms median tail. The groups are small and the measurements have different denominators. Do not add the medians or infer a cause from this sample.

**Installed helper replay.** Simulated a native child completing in Garden after focus moved, with foreground speech active. The installed Qwen and Heart pipeline waited for quiet and produced one WAV naming Garden and describing the change in vegetable order. The duplicate event produced no second WAV. Foreground history stayed empty and the activity indicator cleared. Cold warm-up took 7,404 ms. The first summary and 7,865 ms of audio took 5,473 ms to prepare. Playback was intercepted and the gateway events were simulated. A real native job, mic and speaker check remains separate.

### P5.1l · Nemotron finalization and switching chats

**Timing definitions.** In Full Duplex → Voice timings, ASR tail runs from the Desktop endpoint decision until the final transcript reaches the talker. Queue runs from that endpoint to dispatch of the final packet and includes earlier work still in flight. Final decode measures the final worker request in the helper, including worker acquisition and pipe time. Verification, transport and renderer scheduling can account for additional delay. These are overlapping measurements. Compare individual counts before drawing conclusions from medians. The old 4,682 ms median came from just three turns and had no such breakdown.

**M2 Air, 16 GB, English, fixed input.** The two worker runs used the same local Nemotron 3.5 checkpoint, attention context (56, 3), signed PCM16 at 16 kHz, 160 ms packets and 448 ms trailing silence. One warm-up was excluded. The 24 scored clips produced identical text in both runs with 12 errors over 182 normalized reference words (6.59% WER). The microbenchmark sends the same audio as fast as the worker accepts it. A separate cancellation test sent a partial clip, abandoned it, then decoded the same different short clip with fresh state three times.

| Worker measurement | Previous | Updated |
|---|---:|---:|
| Last packet median, 24 clips | 79.4 ms | 82.0 ms |
| Last packet p95, 24 clips | 92.1 ms | 93.9 ms |
| Cancel through next short result, median of three | 495 ms | 180 ms |

**Paced pipeline.** Six turns per run with three synthetic speech clips, temporary synthetic Voice ID, Smart Turn, predictive listening, the socket and concurrent Heart cue preparation. No model generation or physical playback. The old tail was 42–85 ms, the new tail 44–108 ms. The first caption on the first turn moved from 1,864 to 1,076 ms in a single cold pair. Both runs returned the same six transcripts. The weight reuse gain concerns switching during speech. Ordinary warm decode showed no improvement. The historical observation has no component trace. The new counters reproduced a similar delay under load.

#### Native task, focus changes and load

One real Hermes background subagent in **Check voice latency** worked from 03:49:48 to 03:50:14 local time. The native roster showed one running child across a switch to **Voice test setup** and back. The parent posted its public result at 03:50:42, 28 seconds after the child ended. During the job a separate paced audio replay on the same Mac recorded six ASR tails of 80, 74, 95, 99, 86 and 97 ms. The active job and Desktop switches were real. Recognition used the isolated socket, synthetic speech and temporary synthetic enrollment. Talk to Hermes was off in Desktop.

The first silent replay of the parent's 4,321-character public report through the installed talker attributed nine missing riddles to the author because it saw a prefix only. After keeping the beginning and end, the installed helper returned one summary with the correct count of 36 and the final animal, blue whale. No text entered the destination history. One cold Heart cue failed under load. Its successful retry took 11.67 seconds to prepare with the recognizer, followed by 6.87 seconds to summarize and synthesize. This is separate from live microphone, physical playback and real event delivery.

#### Reproducing a slow endpoint

The Mac reached a one-minute load average of 58.3 during a subsequent resource spike. Desktop rendering, Spotlight workers and Metal compilation were active in different samples. No single process was isolated as the cause. One 3,298 ms tail split into 1,114 ms waiting for earlier work and 2,179 ms in the final decoder call. After serializing duplicate model initialization, another run still produced a 4,561 ms tail. It included 1,392 ms of queued work and 3,167 ms for the last 1,184 ms of audio. Incoming audio accumulated because packet processing could take longer than the audio itself. The final call also had to decode this backlog. Removing concurrent Heart initialization alone left a 2,842 ms median tail across six turns.

#### Adaptive decoding under load

The worker can choose a larger window between turns when it falls behind. The comparison used the same six paced utterances in the same order. The two stress runs excluded concurrent Heart warm-up. Machine load varied between runs, so the 60% median reduction is an observation on this Mac, not a guaranteed speedup.

| ASR tail under load | Median | Range |
|---|---:|---:|
| Fixed 320 ms | 2,842 ms | 1,971–3,908 ms |
| Adaptive 320 or 1,120 ms | 1,125.5 ms | 779–1,588 ms |

All six normalized transcripts matched. Larger chunks can delay first captions. To check recognition independently, we forced each window on the same local English Full-Duplex-Bench clips. The original 24 clips had 12 versus 13 errors over 182 words. Another 12 clips had 9 versus 7 errors over 85 words. Both holdout runs produced complete text before a fixed-size percentile calculation failed. We rescored the saved text and excluded holdout timing. Across 267 words the short window had 21 errors (7.87% WER) and the longer one had 20 (7.49%). Individual wording differed, including “going to” versus “gonna”. This small sample cannot establish equivalent accuracy for other speakers or vocabulary.

**Installed trial.** A second native child ran from 04:01:30 to 04:02:01. Desktop switched to **Voice test setup** while it was working. The parent posted “40 — Clock, Doormat.” in **Check voice latency** at 04:02:05. With Heart cue preparation enabled, the parallel isolated replay measured 1,386, 469, 389, 349, 626 and 1,957 ms from endpoint to transcript (547.5 ms median). All six transcripts retained the expected words. These timings cover the ASR path only. Talk to Hermes was off. Verify the enrolled speaker, physical interruption and one spoken completion after a switch in a live call.

### P5.1m · Concurrent speech, steering and stop controls

- **Loopback regression.** With one decode held open, a new synthesis call used to time out at the one-second test deadline. Speech and a talker response now both complete before releasing that decode. The cancellation reply follows the audio reply. These are controlled workers over a real socket.
- **Renderer regression.** A 2.5-second simulated microphone check used to expire the receipt. A current steering receipt now plays once. Both observed vegetable errors were replayed as text against preceding edits, alongside unchanged ordinary-language examples.
- **Installed synthesis.** A simulated busy composer accepted the skill instruction once. The installed Heart helper returned a 725 ms “Got it” clip within 296 ms in one warm trial. A simulated public completion on that same turn produced a 1,168 ms clip and Live returned to Listening. Silent playback harness, no physical speaker timing.
- **Local recognition.** With a temporary synthetic Samantha enrollment, “Stop” had eight voiced 32 ms frames. It missed the ordinary twelve-frame gate. The playback-only check accepted the command and rejected Daniel and Karen saying “Stop”. With packetized audio including 320 ms of leading silence, ducking became eligible after 960 ms of audio. The ordinary path recognized “Stop task” and “change that to a vegetable”, with “Uh” rendered as “Ah”. The skill name appeared as “UIPro Max”. An isolated comparison of longer clips at the ordinary verification threshold also accepted Karen saying “Stop talking” and “Change that to vegetable”. Speaker matching remains fallible. No operator recording or enrollment change.
- **Still open.** Measure actual speech onset to quiet, actual interruption of a native foreground turn, accepted steering during a running job and delivery over the Mac speakers. Verify the enrolled speaker and competing speech separately.

### P5.1n · Chat vocabulary and pronunciation

On the M2 Air, macOS Samantha, Daniel and Karen generated 15 English sentences each for development and another 12 each for a follow-up. A local Nemotron MLX worker received 16 kHz PCM in 160 ms packets. The prior renderer and the new helper plus renderer scored identical decoded words with supplied topic lists capped at twelve. These lists represented known chat terms, so the table measures the correction pass under relevant context. It does not measure automatic learning success or recognition of the enrolled speaker.

| Speech | Reference words | Prior errors | Updated errors | Fully correct clips before and after |
|---|---:|---:|---:|---:|
| Synthetic development, 45 clips | 240 | 47 | 40 | 17 → 22 |
| Synthetic follow-up, 36 clips | 252 | 22 | 20 | 20 → 22 |
| Existing Full-Duplex-Bench control transcripts, 36 clips | 267 | 21 | 21 | 23 → 23 |

Word scoring ignores punctuation and case. The changes included “beads and radishes” becoming “Beets and Radishes” and “Bokchoi and broccoli” becoming “Bok Choy and Broccoli”. “Bag Choi” was only partially fixed to “Bag Choy”. The control transcripts used the prior fixed small-window output. The sample is too small to bound general error rates or Taglish performance.

**Overhead.** Across 486 in-process measurements, median per-turn pronunciation index setup was 0.147 ms and the first hypothesis check took 0.013 ms median, 0.102 ms p95. Existing and updated renderer p95 across 5,160 caption passes was 0.030 and 0.031 ms respectively. An independent paced comparison used the same six short clips with temporary synthetic enrollment, Smart Turn, predictive listening, concurrent Heart preparation and loopback transport. First words from onset measured 760 versus 763.5 ms median. Endpoint to transcript measured 49 versus 46 ms. All six transcripts matched. This is a small timing control without physical playback or a talker request.

**Installed check.** The running helper returned twelve terms for Voice test setup, including Bok, Choy, Kale and Cauliflower. It accepted the vocabulary on a Voice ID turn and released it without microphone input. Renderer tests cover native answer injection, rejected unconfirmed guesses, literal spelling corrections and isolation across chats sharing a folder. Verify acoustic results with the enrolled speaker separately.

### P5.1o · Nemotron acoustic bias and Nova-3

**Decision.** Keep P5.1n in Live. Test a short list of confirmed product names next. Broad boosting increased mistakes on ordinary speech. The local probe changes joint acoustic and prediction scores before greedy token selection. It leaves model weights, the installed worker, voice identity, playback and the chat untouched.

**Why this approach.** [Nemotron 3.5 Streaming](https://huggingface.co/nvidia/nemotron-3.5-asr-streaming-0.6b) uses an RNN-T decoder. Its installed MLX runtime exposes joint logits inside each streaming session. [NeMo GPU-PB](https://docs.nvidia.com/nemo-framework/user-guide/latest/nemotoolkit/asr/asr_customization/word_boosting.html) and [TurboBias 2.0](https://arxiv.org/abs/2608.21343) motivated a small token-prefix table. We wrote an independent MLX probe. [Streaming CTC word spotting](https://arxiv.org/abs/2605.18222) needs CTC outputs which this build does not expose. Adding a second encoder or replaying audio would change the latency comparison. Neither was tested.

**Local setup.** M2 Air, 16 GB, mlx-speech 0.6.0, MLX 0.32.4. Fixed English US, attention context (56, 3), mono PCM16 at 16 kHz, 160 ms packets, fresh stream per clip and warm model. All 13,087 tokenizer entries matched the model vocabulary. For each hint we compiled the original case and lowercase token paths before timing. At each step the matching prefix selects a vector of additive logit offsets. The blank and isolated whitespace receive no bonus. An increased token can still beat a blank. With the two topic lists, the names probe uses about 0.25 or 0.80 MiB of float32 vectors per list, excluding MLX overhead. No further inference call.

We reused P5.1n's two lists of 12 keywords and three macOS voices. The narrower trial used only Redis, Hermes, Kokoro, Parakeet, Nemotron or Safari when present, while text correction still saw the full list. This is a manually selected vocabulary experiment. Automatic name selection remains untested. Each local final went through the project's eSpeak spelling check and Desktop vocabulary correction with a fresh chat state. Deepgram used the plugin's Nova-3 multilingual URL, English and Tagalog [language hints](https://developers.deepgram.com/docs/nova-3-language-prompting) and the same 12 [keyterms](https://developers.deepgram.com/docs/keyterm) per clip. Only regenerated synthetic test audio that matched the local PCM byte for byte was eligible for upload.

| Decoder and entry / continuation bonus | Dev errors / 240 words | Follow-up errors / 252 | Target hits / 45 | Extra terms | Unrelated errors / 267 |
|---|---:|---:|---:|---:|---:|
| Current local | 40 | 20 | 29 | 0 | 21 |
| All terms, 0 / 1.6 | 38 | 21 | 29 | 2 | 21 |
| All terms, 0.45 / 1.6 | 39 | — | — | — | — |
| All terms, 0.8 / 2.4 | 36 | 21 | 29 | 3 | 20 |
| Names only, 0.8 / 4 | 35 | 17 | 32 | 0 | 20 |
| Deepgram Nova-3 | — | 3 | 42 | 0 | — |

WER counts insertions, deletions and substitutions ignoring case and punctuation. Context counts compare the occurrences of listed words in each clip, including duplicates. The 45 development and 36 follow-up clips contain 15 and 12 sentences repeated by three voices. The 36 unrelated Full-Duplex-Bench clips stayed local. Each local variant inserted zero listed terms in those controls. The middle setting was screened on development only. We chose the narrower list after seeing broad boosting mishear “beats” as “beets” in the follow-up set. Treat that set as exploratory.

All three additional follow-up hits came from one name, Kokoro. Redis still failed in “Tell me where I can find the Redis cache.” In one development clip, repairing Parakeet lost the adjacent Nemotron. On a separate 12-clip check with new sentences, names-only recognized 7/7 listed words against 4/7 for current Live. Errors fell from 4/68 to 0/68. This small check included “Redis logs”, a bird, ordinary homophones and “Stop talking for a moment.” No actions were dispatched.

**Latency.** [Matched transcripts and times](p51o-results.csv) cover 36 clips and 94.57 seconds of synthetic audio. These values are milliseconds at the recognizer boundary. Each local pair alternated order and received the identical PCM in real time. The initial unpaced sweep was used for accuracy only. The Mac slowed during that sweep, so comparing its separate batches would be misleading. Nova-3 used a fresh session for each clip. Part of the local run overlapped the cloud test. The results are descriptive, with too few clips to certify tail latency.

| Recognizer | WER | Exact clips | First nonempty text, median / p95 | Final after last packet, median / p95 |
|---|---:|---:|---:|---:|
| Current Nemotron and P5.1n | 7.94% | 22/36 | 1187.0 / 1503.8 | 99.0 / 122.2 |
| Nemotron with selected names | 6.75% | 25/36 | 1186.5 / 1509.3 | 102.2 / 126.2 |
| Deepgram Nova-3 with keyterms | 1.19% | 33/36 | 1308 / 1333 | 194 / 214 |

The first clock starts at the beginning of PCM, including 320 ms of leading silence. The final clock starts at the scheduled last sample, after 448 ms of explicit trailing silence. The local clock ends at the decoder result. Nova ends when the plugin receives completion metadata. Both exclude VAD, speaker verification, display, postprocessing, the talker and TTS. Recognition time is distinct from time to first useful spoken answer. Prefix preparation occurred before streaming. The probe used no microphone and did not test Taglish, user enrollment or a live task.

Across matched utterances, the median change from adding selected names was -0.2 ms to first text and +2.9 ms to finalization. Names-only finalized later on 26 of 36 clips. In the separate 12-clip check, current and names-only median first text was 1184 and 1182 ms, respectively. Finalization was 90 and 95 ms. No latency guarantee follows from this sample.

**Cloud implications.** The separate WebSocket handshake took 532 ms median and 606 ms p95. Including the handshake, the first nonempty text took 1839 ms median. The probe saw interim words on all 36 clips. The installed Deepgram connector accumulates finalized segments and returns text on close. These interim times describe the service, not visible captions. If cloud speech is selected explicitly, open the connection earlier and forward revisable interim text before judging the UI. Keep dispatch final-only. Nova's three misses were “Redis Cash”, “Radish Cache” and “Kikora”. The one-time key was entered privately and discarded. No profile credential was installed.

**Reproduce from the plugin root.** Use a new private directory for each run. The helper Python needs the plugin dependencies, tokenizers and websockets. Local scoring needs Node and eSpeak NG. Model execution uses the existing Nemotron environment. The Nova command is optional, requires a private Terminal and incurs API usage. The controls use the original local P5.1 and P5.1l manifests adjacent to the run directory, with the duplicated warm-up entry removed. No control recordings ship in this repository.

```sh
mkdir -p .review
run=$(mktemp -d .review/bias.XXXXXX)
mlx="$HOME/.hermes/voice/nemotron/env/bin/python"
"$HERMES_PYTHON" -m experiments.acoustic_bias prepare "$run"
"$mlx" -m experiments.acoustic_bias local "$run" dev base 0+1.6 0.45+1.6 0.8+2.4 names:0.8+4 > "$run/dev.jsonl"
"$mlx" -m experiments.acoustic_bias local "$run" test base 0+1.6 0.8+2.4 names:0.8+4 > "$run/test.jsonl"
"$mlx" -m experiments.acoustic_bias paced "$run" fresh base names:0.8+4 > "$run/fresh.jsonl"
"$mlx" -m experiments.acoustic_bias paced "$run" test base names:0.8+4 > "$run/paired.jsonl"
"$HERMES_PYTHON" -m experiments.acoustic_score "$run"/{dev,test,fresh,paired}.jsonl
"$HERMES_PYTHON" -m experiments.acoustic_cloud "$run"
```

### P5.1p and P5.1q

**Silent Mac replay, December 31, 2026.** Nemotron Streaming MLX remains the default. The alternative is Nova-3 multilingual with cloud vocabulary off. Both used one Qwen4-35B-A3B talker and Kokoro Heart MLX. [Turn data](p51pq-results.csv) includes errors, final words and UTC times. These are two runs of the same four English clips per provider plus one other-speaker clip per run. No population accuracy or percentile estimate follows from this sample.

- Used the installed renderer's frame loop with a test host and an isolated copy of the installed helper process. The synthetic speaker reference lived only in that process. No microphone or speaker was opened. The installed service separately passed silence rejection on both routes with the existing enrollment.
- Generated Samantha input with the same 16 kHz mono PCM utility used above. Three reference lines plus a held-out fourth supplied Voice ID. Fed 512 samples every 32 ms with the original 320 ms lead-in and 448 ms trailing silence. The other-speaker challenge used Daniel asking for the capital of France. Smart Turn and predictive listening were enabled. The player validated 24 kHz WAVs and simulated their duration in memory.
- Started real GPT-6.2 Sol subagents in Hermes Desktop. Session records put the first child at 23:01:23–23:02:28 UTC and the second at 23:06:24–23:08:20 UTC. Both clickable completion cards and the parent answers appeared in chat. Only Nemotron’s interruption overlapped the first child. Both interruptions overlapped the second. The isolated voice host suppressed chat writes and task dispatch. This verifies concurrent load only. Voice-triggered steering, cross-chat notification delivery, echo and physical input/output latency remain open.

| Run | Recognizer | First partial for “Wait” | Playback cut | Final command to first replacement WAV | Last ASR packet across four turns |
| --- | --- | ---: | ---: | ---: | ---: |
| A | Nemotron | 2,263 ms | 2,268 ms | 9,914 ms | 357–777 ms |
| A | Nova-3 | 1,510 ms | 1,510 ms | 11,212 ms | 265–309 ms |
| B | Nemotron | 2,485 ms | 2,486 ms | 2,382 ms | 129–409 ms |
| B | Nova-3 | 1,512 ms | 1,514 ms | 2,111 ms | 190–202 ms |

Partial and cut times start at the beginning of the padded correction, right after the first Moon WAV starts. A cut means the player paused. Volume can fall sooner. Last packet time measures the worker exchange for Nemotron and the final flush for Nova. It excludes earlier capture, endpoint detection and talker latency. Replacement time includes the talker and synthesis. It ends when the first validated WAV reaches the simulated player.

In both runs each recognizer interrupted once, returned to listening and answered “Seven days” on the follow-up. All four other-speaker clips were rejected. Nova heard “white banana” for “ripe banana” in A and replied “White.” The other three banana turns returned “Yellow.” No predictive backchannel was observed in these short turns.

Two preliminary cold starts failed with a Heart synthesis error under the original 20-second budget. B allows 35 seconds for a cold worker and keeps only one sentence queued beyond the first phrase. A queued the whole remainder. B also reversed provider order, changed prompt order and ran under lighter load. The faster replacements cannot be attributed to the playback change alone.

**Boundary regression after B.** An extra short-command probe exposed a lost “Stop” on Nova. Its text appeared in the next utterance. A timestamp trace also showed a final marker at 2.560 seconds with 2.683375 seconds submitted. The helper now drains a one-packet turn immediately. Multi-packet reuse requires complete timing coverage and committed text. Unconfirmed boundaries are drained and retired. Two loopback regressions failed before the fix and passed afterward. A and B above predate that fix.

**Installed code after the fix.** Replayed a standalone “Stop” over the Moon answer, followed by two direct ASR probes using the same synthetic speaker. The following measurements were taken after both native jobs had completed. The local name list included Kokoro, Hermes and Nemotron. Cloud hints stayed off.

| Recognizer | First reduction to 6% | Playback cut | “Can you try Kokoro with Hermes?” | “Change that to a vegetable.” |
| --- | ---: | ---: | --- | --- |
| Nemotron | 912 ms | 2,824 ms | Correct | “Changed that to a vegetable.” |
| Nova-3 | 925 ms | 1,930 ms | “Can you try Kikora with Hermes?” | Correct |

Both returned to listening and the next transcripts contained no “Stop”. The duck and cut timers include the 320 ms lead-in. The simulated volume change measures a player command only. In the Nemotron run the next clip started at reduced volume before the verified stop completed. Immediate full silence remains an open performance target. No edit rule was added for “Changed” because that could corrupt a valid past-tense statement.

One additional Nova replay after the fix cut the Moon answer at 1,669 ms, produced the first replacement WAV 4,142 ms after the correction was final, answered “Seven days” and rejected Daniel. It again misheard “ripe” as “white” on the banana question. The boundary repair does not address this recognition error.

### P5.2a local Realtime provider

**December 31, 2026 · MacBook Air.** In an isolated process the OpenAI Python SDK 2.54.0 connected to a temporary loopback port using a generated bearer token. Samantha speech from the P5.1p replay was resampled to 24 kHz and sent at 40 ms intervals. An isolated synthetic voice reference was held in memory. The renderer consumed PCM silently. Used real local Nemotron, Smart Turn, the configured Qwen4-35B-A3B talker and Heart. No Desktop connection, hardware capture, paid OpenAI voice session, native job, screen or action.

| SDK trial | Clip start to ASR final | ASR final to first PCM | Observed |
| --- | ---: | ---: | --- |
| First question | 4,420 ms | 4,177 ms | Yellow |
| Follow-up | 3,920 ms | 498 ms | Seven days |
| Moon explanation | 4,518 ms | 1,825 ms | Spoken Stop cancelled output |

The correction began with the first Moon audio. The cancelled response ended 1,578 ms later, including the clip's 320 ms lead-in. This is a socket event, with no measurement of physical silence. Timing includes client scheduling. The voice worker started cold on the first question. These three observations cannot establish parity with the Desktop path.

The optional client adapter opened its own authenticated socket with Freefall source at `fa158a33`. Its standard parser returned a final question, “Seven days.”, 47,692 bytes of speech and a completed turn. Tested with an empty system instruction and tool list. Stock app discovery and computer use were outside this trial.

**Encoding and dispatch only.** The [microbenchmark](../experiments/realtime_overhead.py) alternated 1,000 pairs after 50 warm-ups. Per 160 ms of silence, the existing binary header and sink measured 0.0008 ms median and 0.0010 ms p95. Four 40 ms Realtime input messages including JSON, Base64, parsing, session dispatch and stateful PyAV conversion took 0.0789 ms median and 0.0934 ms p95. The test excludes sockets, capture, queue waits, playback, model work and speaker verification. It does not measure end-to-end overhead. A stalled decoder test independently checks that an explicit cancel can pass a queued packet.

### P5.2b and P5.2c matched replay

**December 31, 2026 · MacBook Air, worktree based on e43666c.** The [paired harness](../experiments/realtime_bench.py) generated one set of 16 kHz Samantha clips and a Daniel negative control. The native path exercised [Desktop's controller](../experiments/realtime_native.mjs) over its binary helper with a simulated player and host. The OpenAI Python SDK sent the same clips through the local Realtime server after band-limited conversion to 24 kHz. Both used Nemotron Streaming MLX, Smart Turn, an in-memory synthetic speaker reference, Qwen4-35B-A3B and Kokoro Heart. The Mac microphone and speakers stayed out of the test. Each fresh helper rendered “Hmm” before the first question. Native helper readiness took 3,402 ms, Realtime took 4,179 ms. Startup paths differ and this is one sample each.

**Last paired run.** Milliseconds from the start of each clip including 320 ms of lead-in. Native first audio means a validated WAV reached the simulated player. Realtime means the SDK received its first PCM. Neither measures acoustic onset. One observation per scenario, native first, separate worker and provider calls. Compare timing direction cautiously.

| Input | Native first partial / final / first audio | Realtime first partial / final / first audio |
| --- | ---: | ---: |
| Banana, just the color | 1,253 / 3,454 / 3,909 | 1,150 / 3,610 / 4,097 |
| Moon explanation | 1,244 / 4,468 / 5,278 | 1,042 / 4,451 / 5,281 |
| Stop over the first sentence | Cut 1,656 | Cancelled 1,205 |
| Days in a week after Stop | 1,276 / 3,824 / 4,513 | 1,254 / 3,873 / 4,509 |
| Other speaker | Rejected | Rejected |
| Update the task. Use vegetables instead of fruit. | 1,236 / 3,884 / submitted 3,884 | 1,142 / 4,078 / submitted 4,079 |
| Result available to first update audio | 534 | 635 |

The quick answers were “Yellow” and “Seven days”. The real Hermes lifecycle launched one GPT-6.2 Sol child per path. Its only fixture was a read-only in-memory brief that held a tool boundary open until steering. The harness connected native submission or the completed SDK function call to the same child handle. Both returned **Vegetables: carrots, broccoli, spinach** and each path rendered one result. Native also rendered a receipt. This establishes live steering under controlled overlap. It does not measure a continuously decoding worker, Desktop gateway delivery or UI rendering. The other-speaker check ran between answers, so it cannot measure false cutoffs during playback.

**Failures found and corrected.** In the first run the native path tried to delegate the week question, and Realtime answered the previous Moon question. An explicit speech stop now removes the open request from the talker's transient history. The first Realtime banana final was 4,459 ms. A resampler fragment was scored as a whole silence frame. Keeping incomplete Silero frames across feeds changed the isolated endpoint from 4,320 to 3,520 ms without changing pause thresholds. The final full run measured 3,610 ms. The task correction still needed one extra decoder packet on Realtime. The initial pilot also caught an unexpected Hermes tool-search wrapper. The benchmark now checks the underlying allowlist before starting inference.

**Repeated stop only.** Each path played a cached Heart clip and received identical paced “Stop!” audio through the real speaker verifier and Nemotron decoder. After one warm-up per path, both recognized and cancelled all 100 attempts. Native ran first. [Raw timings](p52b-stops.csv) are milliseconds, sequential within each condition. The p95 uses nearest rank. A task and talker were absent from these repeats.

| Measured event | Native median / p95 | Realtime median / p95 |
| --- | ---: | ---: |
| Clip start to provisional reduction or hold | 923 / 928 | 1,071 / 1,074 |
| Clip start to confirmed cut | 1,658 / 1,673 | 1,272.5 / 1,286 |
| Provisional reduction or hold to cut | 736 / 754 | 203 / 214 |
| Final transcript to cut | 0 / 1 | 0 / 1 |

Native lowered the simulated volume to 6% earlier. Realtime held outgoing packets during the final decode and confirmed the cut earlier. The client must still flush buffered PCM when cancelled. The 320 ms lead-in is included. These values do not establish time to silence at the ear, full-turn p95, speaker rejection rates or GPT-Live parity.

**External companion.** The stock Freefall Live event parser, streaming speech stack and real tool-free Hermes worker completed a separate synthetic three-riddle task. Nemotron transcribed “write” as “Raide” in the initial run. Hermes inferred the requested task and the single synthesized summary named pineapple, strawberry and grape. This is a successful handoff with an ASR error. One repeat failed with a generic voice provider error after handoff. A diagnostic rerun succeeded, so the underlying cause remains unconfirmed. The companion now reports failures by stage, passes the full result to a host callback first, and uses a designated short finding directly when available. On the subsequent run the host received all three riddles and Heart returned 143,488 PCM bytes for “The answers are banana, pineapple, and watermelon.” The ASR error persisted.

**Verification.** 164 Python and 198 Node tests passed with no skips. The 11 companion tests ran against `97f98bf4` and `fa158a33`. The stdio test used Freefall's MCP server and parser with an inert device bridge. No real click, scroll, screen, stock GUI, app update or acoustic capture was tested.

### P5.2d context and listener replay

Replayed the same synthetic English PCM on this Mac at speech rate with temporary Samantha enrollment, Nemotron, Smart Turn and a warmed Heart cue. Baseline `258e9a0` used the same probe. The native run uses the Desktop controller with simulated playback. Realtime uses a loopback socket and receives actual PCM. The probe stops at committed input and suppresses the talker, jobs, playback and chat writes. [Per-clip transcripts and times](p52d-results.csv) use milliseconds from clip start, including the same 320 ms leading silence.

| Path | Project terms before → after | Median first partial | Median commit | Median paired change, partial / commit |
| --- | ---: | ---: | ---: | ---: |
| Native Hermes | 17/20 → 19/20 | 909 → 910 ms | 2,891 → 2,886 ms | 0 / +1 ms |
| Realtime | 12/20 → 19/20 | 1,042 → 1,043 ms | 2,865 → 2,871 ms | +2 / +1 ms |

Timing uses 17 matched utterances per path after a warm-up. All committed. The last column takes the median of individual clip differences. The largest observed increases in commit time were 34 ms native and 47 ms Realtime. This small run cannot establish tail latency or distinguish millisecond changes from scheduling noise. A separate 1,020-iteration CPU check constructed a new 12-term index and corrected each of the 34 baseline transcripts 30 times with eSpeak NG already loaded. Combined median was 0.190 ms and p95 was 0.481 ms. These are local processing costs only.

Score whole words and word boundaries case-insensitively. Count Redis Cache and Bok Choy in `context` and `pair`, Redis Cache in `topic`, Deepgram and Freefall in `split`, Freefall and Hermes in `mixed` and `name`, all three names in `terms`, and the six spoken acronyms in `letters`, `spoken`, `code` and `define`. Fused “Bakhoi” and “Bagchoi” stayed unresolved. Both paths kept “cash register” and avoided a spurious “Beets”. This measures vocabulary recovery on development examples. Other recognition errors remain, including “beads” for “beats”, “ride” for “write” and the unhinted name Parakeet.

Neither baseline produced a cue. Both updated paths delivered one “Hmm” on each grocery story, around 7.02 s native and 6.94 s Realtime, with the rest of the sentence intact. The stories share an opening, so this demonstrates one repeatable cue opportunity. No other cues occurred, including on two extra long passages (`tech`, `walk`) run only after the change. A second synthetic voice (Daniel) produced no commitment on either path. The probe cannot assess perceived timing, echo, live speaker isolation, Taglish or interruption quality.

A separate short replay (`--cases banana context negative weather other`) again recovered both names, emitted one cue per path and rejected Daniel. Realtime committed the weather clip at 9,399 ms versus 9,389 ms on the baseline. Both are about 0.77 s slower than the corresponding full sequence. The delay predates P5.2d. Its dependence on preceding audio needs further isolation before changing Smart Turn.

To reproduce, use the helper interpreter and supply the absolute path to Desktop's installed `ws/wrapper.mjs`. Generate once and reuse the folder. Run the paths sequentially.

```sh
"$HERMES_PYTHON" -m experiments.context_replay generate .review/probe
"$HERMES_PYTHON" -m experiments.context_replay native .review/probe --ws "$WS_WRAPPER"
"$HERMES_PYTHON" -m experiments.context_replay realtime .review/probe
```

### P5.2e and P5.2f

**Diagnosis.** With identical audio, 40 ms of additional leading silence shifted the 32 ms Silero frame boundary. The old fixed-frame crop left 116, 108, 100 or 92 ms of release on the weather clip depending on offset. Smart Turn classified two of those four as unfinished. Waiting 40 instead of 14 frames costs 832 ms before packet rounding. The original 771 ms difference was a change in endpoint verdict.

**Endpoint change.** For a clean trailing edge within 64 ms of the Silero boundary, align the window to 128 ms after the last sample above 100 PCM units. All of those samples must already be present. Otherwise retain the previous crop. A 0.40–0.50 hold can be reconsidered using the buffered 96 ms view, requiring at least 0.75 probability to change the verdict. This extra local Smart Turn inference is limited to borderline clean releases. There is no added silence timer or LLM call. A single-view trial slowed the warm-up question from 3,408 to 4,321 ms on native. With the bounded recheck it committed at 3,453 ms.

**Phrase bias.** The two contextual phrases were “Bok Choy” and “Redis Cache”, using the same 12 words as P5.2d with explicit grouping. They are fixed for every clip, including controls. Native can extract adjacent capitalized names from the selected chat’s public answers. Realtime accepts the same grouping in the session vocabulary. A first attempt displaced a product name. The final version keeps six name paths plus up to two phrase paths in both casings. Phrases enter the existing Nemotron joint-score adjustment before the spelling pass, without a separate decoder. The raw native “Bakhoi” became “Bok Choy”. Direct recognition errors like “ride” for “write” remain.

**Matched synthetic Mac replay.** The [per-clip results](p52ef-results.csv) use the stored P5.2d output from `07b0ab6` and a fresh run on the same synthetic files, including both extra long passages. Each path committed all 19 scored clips and rejected the second voice. Both produced two cached cues as before. The P5.2d target list and clock definitions above apply. These are development examples with a small sample size. The median of paired differences and the difference of two medians need not agree.

| Path | Correct targets | Median first partial, ms | Median commit, ms | Median paired change, partial / commit |
| --- | --- | --- | --- | --- |
| Native | 19/20 → 20/20 | 910 → 914 | 2,894 → 2,893 | +1 / −2 ms |
| Realtime | 19/20 → 20/20 | 1,043 → 1,039 | 2,995 → 3,026 | −4 / −9 ms |

Native committed the weather clip at 8,508 ms versus 9,333 ms and the acronym comparison at 2,580 ms versus 3,487 ms. The largest individual increases in commit time were 35 ms native and 58 ms Realtime. The full Realtime weather run took 8,624 ms versus 8,628 ms. The shorter Realtime sequence that exposed the delay now took 8,615 ms versus 9,399 ms on P5.2d. That leaves a 9 ms difference between the two current sequences. The controlled offset experiment isolates the alignment effect from run-to-run scheduling.

Run `python -m experiments.turn_alignment .review/probe` after generating the clips. On the Mac, all ten complete clips took the short endpoint at 0, 40, 80 and 120 ms offsets. Seven of eight unfinished prompts retained the hold. “I am not sure whether to use” falsely triggered completion. These trials do not test live echo, Taglish or overlapping speakers. [Separate GPU comparison and endpoint checks](TITAN_ASR.md#synthetic-gpu-comparison) cover four SCL-Titan workers.

### P5.2g through P5.2i

**Loaded replay.** A real Hermes lifecycle child using GPT-6.2 Sol generated a 100-case test plan without tools. The harness waited for the running state after warmup and checked it again on every observed event. It required a successful result with nonempty text. The five successful children each completed one model call and ran for 83.62 to 103.63 seconds. There was no artificial wait inside the child. Each local and Titan EOU path launched its own child. The two Titan Nemotron paths ran sequentially under one additional child. The generation workload exercises Hermes and its provider connection. It does not simulate a local compute-intensive agent or a screen-use task.

The same paced synthetic English clips went through the Desktop controller with a simulated UI and media clock and through the Realtime WebSocket in a separate process. A temporary synthetic voice enrollment, Smart Turn, contextual correction and predictive listening were enabled. No microphone, chat writes, talker reply or audible playback. Each condition used six intended clips plus a different synthetic speaker. Medians are milliseconds from clip start, including the initial 320 ms silence and utterance duration. Score whole sentences ignoring case and punctuation with canonical project names and acronyms. [Per-clip data](p52ghi-results.csv).

| Client | Recognizer | First text | Commit | Exact |
| --- | --- | ---: | ---: | ---: |
| Native | Local Nemotron MLX | 1,072.0 | 2,761.5 | 5/6 |
| Native | Titan Nemotron | 1,115.0 | 2,824.0 | 5/6 |
| Native | Titan Parakeet EOU | 1,035.5 | 2,764.5 | 5/6 |
| Realtime | Local Nemotron MLX | 1,039.0 | 2,859.5 | 5/6 |
| Realtime | Titan Nemotron | 1,172.5 | 2,916.0 | 6/6 |
| Realtime | Titan Parakeet EOU | 1,172.5 | 2,882.0 | 4/6 |

All 36 intended turns committed. All six different-speaker controls were rejected. Each path recovered both project names in both orders, the acronym pair and the vegetable edit. The local runs and both remote native runs heard “beads” for “beats”. Realtime EOU preserved “beats” but changed the verb in two comparisons. The best exact score on this sample was Realtime with remote Nemotron.

**Paired latency.** Subtract local timing from remote timing on each matching clip, then take the median. Titan EOU added 124.5 ms to first text and 3 ms to commit on native, and 133.5 ms and 3.5 ms on Realtime. Titan Nemotron added 133 ms and 38.5 ms on native, and 135 ms and 19 ms on Realtime. The table shows separate group medians, which can give a different impression when clips change rank. The paired results favor keeping local Nemotron. They include Voice ID, transport, model processing and scheduling. They do not isolate network overhead. With one sample per utterance, neither the single-sentence score difference nor tail latency is established.

**Remote bias check.** On four paired direct EOU streams, turning on hints recovered both instances of “Redis Cache”. One “Bok Choy” remained “bog choy”. The cash-price control and the vegetable correction were unchanged. First text was seen at the same 160 ms poll boundary, about 962 ms. Median flush was 149.5 ms without hints and 148.5 ms with hints. This small test cannot resolve a change in the latency tail. A staging tunnel timed out on an earlier attempt. The full four-pair repeat used an SSH connection with keepalives.

**Listener.** We tuned a five-frame threshold for longer user-led turns on 24 synthetic passages across three voices. The number of clips with a predicted opportunity rose from 1 to 4. A separate set of 12 passages with three unseen voices rose from 0 to 1. Both versions had zero opportunities on all 24 short controls. These counts measure model proposals, before output suppression and playback. They do not establish listener preference or perceptual accuracy. Keep prediction opt-in.

**Operations.** All four checkpoints accepted three synthetic GPU requests apiece, one worker resident at a time. A connected session blocked an early switch during an initial Nemotron comparison. The orchestration script exited and stopped that replay. We excluded it and repeated both paths before restoring EOU. Terminating the idle EOU process led to one automatic restart and a successful authenticated probe before the next native run. A WSL or Windows restart was outside this test. See [worker setup](TITAN_ASR.md).

Reproduce with the same [generated probes](#p52d-context-and-listener-replay). Launch each remote condition only after selecting the corresponding worker. The load command uses the configured model account and can incur charges. The hint option uses only the fixed benchmark vocabulary.

```sh
"$HERMES_PYTHON" -m experiments.cue_replay .review/cues --held
"$HERMES_PYTHON" -m experiments.load_replay native .review/probe --ws "$WS_WRAPPER" --asr nemotron --cases banana context pair negative edit spoken other
"$HERMES_PYTHON" -m experiments.load_replay realtime .review/probe --asr titan-eou --hints --cases banana context pair negative edit spoken other
"$HERMES_PYTHON" -m experiments.load_replay both .review/probe --ws "$WS_WRAPPER" --asr titan-nemotron --hints --cases banana context pair negative edit spoken other
```

### P5.2j through P5.2l

**Decision.** Keep local Nemotron MLX as the default. [Check Mac and Titan](TITAN_ASR.md#check-mac-and-titan) is an explicit settings action outside the streaming path. During a live resource check, the Mac reported elevated memory pressure and a GPU median of 72%. The helper verified Titan EOU and suggested it. Recognition stayed local. This snapshot does not attribute contention to a specific process.

**Loaded replay.** The native controller ran with simulated Desktop UI and media time. Realtime used its actual loopback WebSocket. Both ran at speech rate with temporary synthetic enrollment, the same Nemotron weights, Smart Turn, the optional listener and a silent Heart sink. There was no microphone, speaker output, screen access or chat persistence. The harness waited for an active tool-free GPT-6.2 Sol child before each trial. Each child received the same request for a 100-case test plan through Hermes. A successor began at the next trial after completion. The workload exercises real provider calls and Hermes orchestration. It does not stress a locally hosted worker LLM.

The [worker record](p52jkl-jobs.csv) shows eight successful children during recognition and four during interruption. They completed in 83.49–93.25 seconds with one provider call apiece. The harness checked the running state at each recorded event, including trial start and the outcome. Only fully covered trials count toward loaded timings. The benchmark checks terminal success and nonempty output. It does not grade the test plans.

**Recognition.** Each path received a warm-up, eleven rotations of ten short English clips, three longer passages and three other-speaker clips. The harness measures from the start of the clip, including 320 ms of leading silence. Commit includes the utterance itself and the endpoint wait. It measures neither end-of-speech latency nor time to a spoken answer. Score complete sentences after case and punctuation normalization, using the intended acronym and project spellings. Latency percentiles use nearest rank. The [full trial table](p52jkl-turns.csv) includes warm-up, controls and trials that crossed a worker completion. The table below uses only short turns with a running child at every observation.

| Client | Exact | First text p50 / p95 | Commit p50 / p95 |
| --- | ---: | ---: | ---: |
| Native | 96/107 | 916 / 1,273 ms | 2,746 / 3,464 ms |
| Realtime | 95/106 | 1,041 / 1,385 ms | 2,759 / 3,490 ms |

All 220 scheduled short inputs committed. Three native and four Realtime turns crossed a worker completion. For the 105 short trials with full coverage on both paths, the median paired Realtime difference was +128 ms to first text and +88 ms to commit. This includes different framing, resampling and scheduling. It does not isolate the cost of WebSockets.

One file accounts for 21 of the 22 misses. Nemotron heard “beads” for “beats” on all 11 loaded native repeats and 10 loaded Realtime repeats. Neither path inserted the hinted vegetable “Beets” in this sentence about beats and cash. Realtime heard “back choice” once for “Bok Choy”. Both clients rejected all three other-speaker controls, produced one cue per long passage and none on short inputs. There are ten distinct short recordings and one repeated long recording. Repetitions measure consistency and timing, not speaker diversity.

**Interruptions.** The [stop trials](p52jkl-stops.csv) used a cached Heart answer. The recognizer and interruption logic were live. The first duck marks the native volume reduction or the Realtime server’s provisional quieting signal. Cut is the controller’s stop callback on native and a cancelled response event on Realtime. Timings start at the beginning of the synthetic “Stop” clip. These endpoints differ and neither measures audible silence at a speaker. A completed cut must have a recognized stop, a duck and a cancellation. Speech interruption leaves the running job alone.

| Client | Loaded cuts | First quieting p50 / p95 | Final transcript p50 / p95 | Cut p50 / p95 |
| --- | ---: | ---: | ---: | ---: |
| Native | 104/104 | 920 / 928 ms | 1,645 / 1,668 ms | 1,645 / 1,668 ms |
| Realtime | 105/105 | 953 / 1,074 ms | 1,114 / 1,263 ms | 1,114 / 1,265 ms |

Both clients also cut on their warm-up and all three trials that crossed a job boundary. Across 103 matched loaded trials the median Realtime quieting signal was 40 ms later and cancellation came 526 ms earlier. Native turns playback down to 6% while awaiting words or a normal endpoint. Realtime holds pending audio and asks for a final immediately on a short speaker match. Compare these paths on real speech before changing native timing. In particular, test “stop”, “stop the task” and “mm-hmm” over speaker echo so that truncating the second command or losing the response fails the trial.

**Listener.** The five-frame rule on the existing model produced proposals in 8/24 development clips and 3/12 previously held-out clips, up from 4 and 1 respectively. None on the 24 short controls. See [the listener protocol](PREDICTIVE_BACKCHANNELS.md). This establishes opportunities to play a cue. It does not measure conversational fit.

**Recovery.** The [Titan EOU client](p52jkl-recovery.csv) deliberately aborted its own socket after receiving a partial for one clip. A new connection used a new utterance ID and a different clip. All 100 attempts discarded the first turn and returned “change that to a vegetable” on the next. Median reconnect to authenticated readiness was 169 ms, p95 177 ms. The existing SSH tunnel stayed up. This is an unpaced worker test without the voice gate. Separately, 100 native disconnects during unfinished input and 100 Realtime disconnects during pending inference passed the loopback lifecycle tests with fixture engines. Repeated tests are reported separately from the suite count.

**Context challenge.** Three English system voices read twelve additional prompts apiece. Each prompt was decoded twice, alternating the order of acoustic boosting on and off. Both passes used the same two scoped phrases for spelling. The [per-clip comparison](p52jkl-phrases.csv) also records how the previous spelling pass would render each decoder output. These accelerated decoder checks bypassed microphone capture, the speaker gate and the turn detector. The mixed phrases used English synthesis. They cannot qualify Taglish, a human accent or a different speaker.

| Decoder | Acoustic phrases | Project sentences, raw → prior → current | Places, current | Mixed, current | Controls, current |
| --- | --- | ---: | ---: | ---: | ---: |
| Local Nemotron MLX | Off | 0 → 4 → 5 of 12 | 5/6 | 0/6 | 10/12 |
| Local Nemotron MLX | On | 2 → 5 → 6 of 12 | 5/6 | 0/6 | 10/12 |
| Titan Parakeet EOU | Off | 2 → 4 → 5 of 12 | 3/6 | 0/6 | 6/12 |
| Titan Parakeet EOU | On | 6 → 7 → 7 of 12 | 3/6 | 0/6 | 6/12 |

Here “prior” means the same pronunciation pass without explicit pair information. Compare prior and current on each identical hypothesis to isolate the change. The local gain came from “pok choi” in Karen’s audio with and without decoder hints. The Titan gain came from Samantha’s fused “rediscash” without decoder hints. No exact match was lost to the new spelling pass. An extra acoustic phrase is not sufficient to resolve major substitutions. With hints, local Nemotron still produced “bak choice” and both recognizers missed all six mixed sentences.

#### Nemotron streaming windows on this Mac

[NVIDIA’s streaming article](https://huggingface.co/blog/nvidia/nemotron-speech-asr-scaling-voice-agents) and the [cache-aware Conformer paper](https://arxiv.org/abs/2312.17279) motivate checking both work per frame and sensitivity to future context. The [3.5 model card](https://huggingface.co/nvidia/nemotron-3.5-asr-streaming-0.6b) lists five right contexts. The installed MLX conversion lists four with 56 frames of history. It omits the 160 ms encoder mode. Packet duration is a separate setting.

This [isolated decoder replay](p52jkl-modes.csv) used a fresh stream per clip, one warm-up per setting and rotated setting order. The 16 synthetic clips include spoken letters, rare names, ordinary speech, a stop and a long sentence. Raw word errors use the synthesis script, including “cash” as spoken and letters as individual words. Conventional formatting of acronyms can count as an error. No hints, project corrections, endpointing, subagent load requirement or artificial pacing. First input measures how much audio the decoder had consumed at its first nonempty partial. Flush measures only the final empty call and reading its result. Real-time factor is decoder wall time divided by supplied audio duration. Lower is faster.

| Encoder window | Feed packet | Median input to first text | Median flush | Median real-time factor | Word edits / 128 | First → last block compute |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 80 ms | 160 ms | 960 ms | 64.9 ms | 0.392 | 31 | 2,088 → 2,564 ms |
| 320 ms | 160 ms | 1,120 ms | 42.9 ms | 0.132 | 32 | 649 → 751 ms |
| 320 ms | 80 ms | 1,040 ms | 42.6 ms | 0.133 | 32 | 642 → 812 ms |
| 560 ms | 160 ms | 1,280 ms | 51.1 ms | 0.100 | 30 | 419 → 498 ms |
| 1,120 ms | 160 ms | 1,280 ms | 59.9 ms | 0.071 | 31 | 213 → 340 ms |

The final column uses a separate 26.88 s stream of six identical 4.48 s blocks without resetting the session. The MLX encoder reported 337 frames × 24 layers = 8,088 block-frame evaluations for each stream. Its attention, convolution and mel history buffers totaled 12,599,296 bytes at both endpoints across all 85 decodes. This measures the encoder’s own counters and buffer capacity, excluding other model state, temporary allocations and total process memory. The final block took longer in all five runs. Fixed cache size does not guarantee stable wall time. One run per setting cannot separate thermal effects from scheduling or the growing cost of rendering the whole transcript.

**Decision.** Retain the existing 320 ms normal window and 1,120 ms overload fallback. The 80 ms encoder window consumed nearly three times the compute per audio second with little difference in word errors. At 320 ms, halving the packet size advanced the first partial by 80 ms of input on all 16 clips. Every final transcript stayed identical between packet sizes. These results apply to this Mac and workload. NVIDIA’s data-center concurrency results do not predict local end-to-end latency.

**Alignment sensitivity.** In the direct 320 ms run, “beats” was correct while the loaded clients heard “beads”. I [varied the amount of leading silence](p52jkl-alignment.csv) on three original clips, removing 0 through 320 ms in 32 ms steps without touching voiced samples. Each used a fresh local Nemotron turn with 160 ms feeds, an empty final and no spelling repair. I compared no hints against the normal acoustic names from the context replay plus its two pairs. Across 11 offsets the same clip yielded “beats” five times and “beads” six times, identical with hints on and off. Hints recovered “Bok Choy” at five offsets versus zero. “Change that to a vegetable” survived all 22 decodes. Stream alignment alone can change a word. This does not isolate the cause of every loaded error. Future accuracy comparisons should vary onset alignment as well as speaker.

**Realtime check.** In a [separate paced replay](p52jkl-packets.csv), I ran the Realtime loopback with normal 160 ms feeds, then in an isolated copy with 80 ms feeds. The copy halved the 24 kHz input buffer threshold and slice, audio clock increment and pending-audio cue threshold. Both used a warm-up followed by the same ten short clips, weather and a different speaker. Voice ID, project hints and Smart Turn were active. No worker load. The smaller packet brought first text forward by a median paired 63.5 ms and commit by 54 ms. Exact sentences fell from 9/10 to 7/10 (“redisk Cache” and “right banana”). The long-turn cue fired only with the normal packet. Both rejected the other speaker. These single passes cannot establish a regression rate. Keep 160 ms feeds. A better next test is a smaller first feed only, retaining the verified prefix and steady feed cadence.

#### dboris Nemotron on Apple M2

The [dboris model card](https://huggingface.co/dboris/nemotron-asr-mlx) reports batch performance on an M4 Max. This trial used an M2 with 16 GB unified memory. The English checkpoint differs from the installed Nemotron 3.5 conversion. I verified revision `021db87ec360e6809ec81b7358ba42e969a09342` against the published 2,472,391,276-byte safetensors file and its SHA-256 digest. I used a temporary environment with `nemotron-asr-mlx==0.2.0` and the same MLX 0.32.4 as the installed worker. The operator’s installation stayed unchanged.

The [per-clip results](p52jkl-dboris.csv) include warm-ups marked separately. The comparison below excludes one warm-up per mode and uses the same 16 clips as the [window sweep](p52jkl-modes.csv). Batch used greedy transcription of complete arrays. Streaming used the package’s push and flush methods on successive PCM slices, followed by a fresh session per clip. The 80 ms run was separate. A packet here is the amount of new PCM passed to the vendor API. It does not imply a matching encoder right context. The installed package’s stream recomputes log-mel features over accumulated PCM, passes new features to the encoder and returns accumulated text on flush. A near-zero flush time does not measure when the final words became available.

For this comparison, collapse “M L X” to “MLX” and “A S R” to “ASR” in both the prompt and transcript before scoring. Count punctuation-insensitive, case-insensitive word edits over 116 words. The raw table retains the unadjusted scores over 128 words. First input excludes empty transcripts, which count as full deletions in accuracy. Processing time is the median unpaced compute time per clip, excluding model and session construction. Batch requires the entire utterance before starting.

| Mode | Median input to first text | Median processing | Real-time factor | Word edits / 116 | Exact / 16 | Empty |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Installed 3.5, 320 ms window and 160 ms packets | 1,120 ms | 307 ms | 0.132 | 14 | 10 | 0 |
| dboris 80 ms packets | 960 ms | 1,629 ms | 0.612 | 101 | 1 | 8 |
| dboris 160 ms packets | 960 ms | 843 ms | 0.315 | 43 | 3 | 0 |
| dboris 560 ms packets | 1,120 ms | 296 ms | 0.111 | 22 | 6 | 1 |
| dboris 1,120 ms packets | 1,120 ms | 183 ms | 0.065 | 22 | 6 | 1 |
| dboris batch | — | 86 ms | 0.031 | 14 | 8 | 0 |

Keep Nemotron 3.5 for Live. The fastest dboris streaming modes missed the whole MLX question. Batch matched the installed model’s total word edits but had fewer exact sentences and no partials. Adding a batch pass on the critical path would cost another decode without a demonstrated accuracy gain. Every mode recognized the standalone stop clip. That result alone does not establish reliable interruption handling.

**Verification.** 217 Python tests and 203 Node tests passed with no skips. The additional 200 disconnect replays are separate. All new audio results are synthetic.

#### Higher precision and project context

**Matched checkpoint.** The [dboris file](https://huggingface.co/dboris/nemotron-asr-mlx/tree/021db87ec360e6809ec81b7358ba42e969a09342) already stores all 649 tensors as FP32. It is a different English model. To isolate quantization, I converted [NVIDIA’s original 3.5 weights](https://huggingface.co/nvidia/nemotron-3.5-asr-streaming-0.6b/tree/ea30d66debe3740a08b573244286791d423d6b3e) to BF16 with the installed MLX runtime. I mapped the source names to the NeMo schema, reused the installed window and mel filterbank and ran the strict conversion. Requantizing eligible matrices to 8 bits in groups of 64 reproduced all 1,101 tensors of the [installed checkpoint](https://huggingface.co/appautomaton/nemotron-3.5-asr-streaming-0.6b-int8-mlx/tree/de9c8563472a2459054fb931b9d9e73affb601a9) exactly. Casting the installed INT8 values to BF16 would not recover the original parameters.

**Scoring.** These [160 decoder trials](p52jkl-precision.csv) use the same 16 PCM files, fixed 160 ms feeds and a fresh session per turn. Rotate the five conditions for each file after one warm-up per condition. Score the intended project spelling, including Redis Cache, Bok Choy, Deepgram and Freefall. Join MLX and ASR before word scoring. This gives 114 reference words. “Book shelf” versus “bookshelf” still counts as an error. All conditions use the same local pronunciation pass and no LLM. The pass uses original words and the same two phrases on every clip. “Off” disables acoustic hints only. Names are Hermes, Freefall, Kokoro, Nemotron, Redis and Deepgram. Pairs add Redis Cache and Bok Choy. These results use project references and a spelling pass, so compare only within this table. The earlier raw window table scores the literal synthesis script. No live speaker, networking, VAD, endpointing or background workload in this comparison.

| Window | Acoustic hints | Exact INT8 / BF16 out of 16 | Corrected word edits INT8 / BF16 | Median decoder flush INT8 / BF16 | Median real-time factor INT8 / BF16 |
| ---: | --- | ---: | ---: | ---: | ---: |
| 320 ms | Off | 11 / 11 | 8 / 8 | 43 / 117 ms | 0.133 / 0.374 |
| 320 ms | Names | 12 / 12 | 7 / 7 | 46 / 119 ms | 0.135 / 0.370 |
| 320 ms | Names and pairs | 13 / 13 | 5 / 5 | 45 / 125 ms | 0.135 / 0.375 |
| 560 ms | Names and pairs | 11 / 11 | 7 / 7 | 53 / 122 ms | 0.105 / 0.251 |
| 1,120 ms | Names and pairs | 10 / 10 | 8 / 8 | 62 / 131 ms | 0.072 / 0.157 |

Both precisions needed a median 1,120 ms of input for first text with the 320 ms window, increasing to 1,280 ms in the two larger modes. BF16 ran second. Timing is descriptive and may reflect heat and competing Mac activity. Each clip ran once per setting. The six names and two phrases improved whole-sentence accuracy on these development cases without raising first-input requirements.

**Voice variation.** I also ran the [36-prompt comparison](p52jkl-bf16-phrases.csv) through the local worker with the BF16 reference, with and without acoustic phrases. With phrases on, the project group scored 6/12 INT8 versus 5/12 BF16. BF16 fused “some Bok” into “Sampok” on one voice. Both scored 5/6 on places, 10/12 on controls and 0/6 on the English-voiced mixed phrases. Neither run used a microphone. An enrolled human’s accent remains untested.

**Published BF16 alternative.** The [MLX Community snapshot](https://huggingface.co/mlx-community/nemotron-3.5-asr-streaming-0.6b/tree/e550040c0478027ed679b2b6b0d055502c103663) supplies all 653 learned tensors. 651 match the BF16 reference byte for byte. Both recurrent decoder biases differ. The [isolated loader](../experiments/precision_replay.py) verifies the SHA-256 digest of the published file. It uses the installed 3.5 configuration without quantization, the existing tokenizer and the same two feature buffers, then checks all parameter names and shapes. The runtime and installed weights remain untouched.

**Second comparison.** In the [published-weight replay](p52jkl-community.csv) at the normal 320 ms window, all four conditions scored 13/16 exact with five edits. The original list produced median flushes of 79 ms INT8 and 179 ms MLX Community BF16. Replacing the standalone Redis hint with Parakeet while keeping Redis Cache produced 72 ms and 175 ms respectively. “Paragate” persisted. Local text correction used the same original vocabulary for both, isolating the acoustic change. The other misses were “back choice” and joining “book shelf”. Absolute times rose on both models relative to the first comparison, so use within-run differences. These tests do not justify switching the installed model or enabling a second pass.

Reproduce the paired 320 ms run below with the local MLX worker interpreter, a generated probe directory and the pinned MLX Community weights. Use `--sweep` for the five window and hint conditions. `scan` measures only decoder calls and reading the result. The output preserves raw hypotheses so the pronunciation pass can be scored separately in the helper environment.

```sh
"$HOME/.hermes/voice/nemotron/env/bin/python" -m experiments.precision_replay .review/probe
"$HOME/.hermes/voice/nemotron/env/bin/python" -m experiments.precision_replay .review/probe --community "$BF16_SAFETENSORS"
```

#### Reproducing P5.2j through P5.2l

Generate the clips once as described [above](#p52d-context-and-listener-replay). Run the following from the checkout root in the voice helper environment. The load commands use a configured model account and can incur charges. The two Titan commands use the private endpoint and synthetic inputs only.

```sh
"$HERMES_PYTHON" -m experiments.load_replay both .review/probe --ws "$WS_WRAPPER" --asr nemotron --extended > .review/turns.jsonl
"$HERMES_PYTHON" -m experiments.score_extended .review/turns.jsonl .review/turns.csv
"$HERMES_PYTHON" -m experiments.load_replay both .review/probe --ws "$WS_WRAPPER" --stops 106 > .review/stops.jsonl
"$HERMES_PYTHON" -m experiments.score_extended .review/stops.jsonl .review/stops.csv --stops
"$HERMES_PYTHON" -m experiments.titan_replay .review/probe --models titan-eou --drops 100
"$HERMES_PYTHON" -m experiments.phrase_replay --asr nemotron
"$HERMES_PYTHON" -m experiments.phrase_replay --asr titan-eou
HF_HUB_OFFLINE=1 "$HOME/.hermes/voice/nemotron/env/bin/python" -m experiments.nemotron_modes .review/probe > .review/modes.csv
```

For the dboris comparison use the pinned snapshot above as a local directory and a separate interpreter with the specified package versions. These commands only read local audio and model files.

```sh
HF_HUB_OFFLINE=1 "$DBORIS_PYTHON" -m experiments.dboris_replay .review/probe "$DBORIS_SNAPSHOT" > .review/dboris.csv
HF_HUB_OFFLINE=1 "$DBORIS_PYTHON" -m experiments.dboris_replay .review/probe "$DBORIS_SNAPSHOT" --packets 80 > .review/dboris80.csv
```

### P5.2m through P5.2p

**Decision.** Keep local Nemotron 3.5 INT8 and the 320 ms starting window. Align only the first quiet decoder prefix. Limit spelling repairs to supported project terms and confirmed word pairs. Shorten the native quiet timeout during verified short playback interruptions and reuse the partial text when MLX emits no tokens. [R53](ARCHITECTURE.md#d11--full-duplex-as-a-voice-model) describes the boundaries. No additional LLM request or second pass over the audio.

**Under load.** Compare `512ad84` with this revision on the same Mac. A real Hermes child generated a 100-case voice test plan with GPT-6.2 Sol and tools disabled. [Worker results](p52mnop-jobs.csv) record completed calls. Keep a pair only if both trials saw a running child at every observation. Exclude warm-ups, other speakers and worker handoffs. One baseline Realtime recognition trial crossed a handoff. Each paired delta is the median of individual differences, so it can differ from subtracting column medians.

| Path | Matched clips | Exact before → after | First partial, ms | Commit, ms | Paired change, first / commit |
| --- | ---: | ---: | ---: | ---: | ---: |
| Native | 19 | 15 → 15 | 910 → 842 | 2,891 → 2,830 | −97 / −29 ms |
| Realtime | 18 | 14 → 14 | 1,039 → 1,040 | 3,017 → 3,019.5 | +0.5 / −1 ms |

[Recognition trials](p52mnop-recognition.csv) use paced, identical English speech with temporary Samantha enrollment. Each clip starts with 320 ms of silence. Measure from clip start, including that silence and the spoken question, through the first caption and committed input. Native uses the Desktop controller with simulated audio devices. Realtime uses a loopback WebSocket. The talker is suppressed. These times exclude answer generation and audible playback. Compare words ignoring case and punctuation, using project spelling and joined initials. “Bookshelf” against “book shelf” costs two word edits.

Both paths stayed at five word edits each. Native recovered “beats” from “beads” but changed “putting” to “potting” in the longer walk clip. Native gave one listening cue across three long clips, down from two. Realtime gave two in both builds. Both rejected the different speaker. The largest paired commit increases were 59 ms native and 55 ms Realtime. These samples cannot establish tail latency or general accuracy.

**Project vocabulary.** For the [additional paired run](p52mnop-project.csv), both builds received the same 12 terms with Parakeet in place of Deepgram. Include three project questions about Parakeet and ordinary controls such as a bird flying out the window and a cash price. One baseline Realtime trial crossed a handoff and its pair was excluded.

| Path | Exact before → after | Word edits | First partial, ms | Commit, ms | Paired change, first / commit |
| --- | ---: | ---: | ---: | ---: | ---: |
| Native | 5/8 → 7/8 | 3 → 1 | 1,072.5 → 941 | 2,621.5 → 2,589 | −138 / −34 ms |
| Realtime | 4/7 → 5/7 | 3 → 2 | 1,040 → 1,042 | 2,576 → 2,541 | +2 / 0 ms |

Both clients improved from one to two correct project mentions out of three. Native also fixed “beats.” Native still heard “Peregate” in “Compare Hermes and Parakeet.” Realtime made that error in the longer Freefall question. Case-insensitive scoring accepts the capitalized bird name in the ordinary sentence. Both kept “cash price” intact. The reference vocabulary came from the harness, so this measures the benefit once the term is available. It does not test automatic vocabulary discovery.

To isolate spelling from alignment, apply both spelling passes to the same [previous decoder outputs](p52jkl-community.csv). With the default replay terms both score 13/16 in each of four runs. Replace Beets with Parakeet in the spelling vocabulary alone and the score rises from 13/16 to 14/16 in each run. All four gains come from one repeated sentence. This is a small development set. In 25 passes over the 64 hypotheses with a warm eSpeak engine, the median per correction was 11.0 µs before and 11.7 µs after, excluding index construction.

**Stopping playback.** All [40 measured interruptions](p52mnop-stop.csv) produced “Stop.” and a cut, ten per build and client after warm-up. Measure the first volume reduction or duck event and then the pause callback or cancellation event in silent Heart playback. These clocks also start at clip start. The native shortcut needs a fresh short speaker match during playback. Resumed speech suspends it. Only a final command can stop a task.

| Path | Median duck, ms | Median cut, ms | Paired cut change |
| --- | ---: | ---: | ---: |
| Native | 927.5 → 926 | 1,652.5 → 1,224.5 | −426 ms |
| Realtime | 1,069.5 → 952 | 1,270.5 → 1,112.5 | −157.5 ms |

**Long stream.** [Six consecutive blocks](p52mnop-profile.csv) repeated the same padded question without resetting either decoder for 26.88 seconds. Alternate processing order each block. All 168 partials and the two final texts agreed. Rendering calls fell from 168 to 44 and rendering time fell from 8.303 to 2.752 ms. Total timed work was 3,650 versus 3,627 ms. The last block still cost 596 ms versus 533 ms for the first with reuse. Rendering accounts for little of the total. This isolated profile ran without paced delivery. It does not establish sustained performance over a long call.

**Verification.** Eight real Hermes children completed successfully. 223 Python tests and 204 Node tests passed with zero skips. Python compilation passed.

#### Reproducing P5.2m through P5.2p

Generate one fresh fixture directory with the current experiment code. Use the same audio and experiment harness in both checkouts, preserving each checkout’s own dashboard and Desktop code. The project comparison ran in order of native baseline, Realtime candidate, Realtime baseline and native candidate. The commands below group by checkout for convenience. The load commands use the configured model account and can incur charges.

```sh
"$HERMES_PYTHON" -m experiments.context_replay generate .review/p52probe
"$HERMES_PYTHON" -m experiments.load_replay both .review/p52probe --ws "$WS_WRAPPER" --asr nemotron --series --cases banana context pair negative spoken topic edit letters split banana terms name code define othercase mixed riddles weather tech walk other > .review/general.jsonl
"$HERMES_PYTHON" -m experiments.load_replay both .review/p52probe --ws "$WS_WRAPPER" --asr nemotron --series --project --cases banana name colleague project money garden context negative edit other > .review/project.jsonl
"$HERMES_PYTHON" -m experiments.load_replay both .review/p52probe --ws "$WS_WRAPPER" --stops 10 > .review/cuts.jsonl
HF_HUB_OFFLINE=1 "$HOME/.hermes/voice/nemotron/env/bin/python" -m experiments.stream_profile .review/p52probe
```

Use `experiments.score_extended.summarize` for input and `stops` for interruptions. Match on client and trial within a stage. Require a successful result for each worker. Retain excluded trials in the data. Run the long-stream comparison on the new checkout only. Built-in mic, room noise, echo, spontaneous corrections and Taglish remain live acceptance work.

### P5.2q and P5.2r

**Method.** Compare `2535c64` with automatic term selection and local pronunciation learning on the same Mac. Nemotron 3.5 INT8, the initial 320 ms window, Voice ID with temporary Samantha enrollment, Smart Turn and the listener remain unchanged. Use the same 20 paced clips for every run. The native probe exercises the Desktop controller with simulated devices and the local voice helper. Realtime uses a loopback WebSocket. No mic, audible playback, real user messages, task execution from speech or talker answer generation. The [background jobs](p52qr-jobs.csv) were real tool-free GPT-6.2 Sol children generating 100-case voice test plans.

**Context.** Each path gets the same six public exchanges in [HISTORY](../experiments/context_replay.py), including older technical acronyms and one correction, “I meant Parakeet, not Paragate.” The history is supplied as text before replay. Native reads a temporary local Hermes chat and Realtime learns from completed exchanges. The probe does not pin any vocabulary or feed reference answers to the recognizer. The test measures reuse of a correction once it is known. It does not measure whether Nemotron can hear the correction itself.

Both clients selected the same 12 words, in order, Parakeet, Bok, Choy, Redis, Cache, Nemotron, Kokoro, Hermes, Freefall, ASR, MLX and HTML. The two confirmed phrases were Bok Choy and Redis Cache. Neither baseline selected Parakeet. Realtime previously omitted Bok Choy as well.

**Paired results.** [First pass](p52qr-first.csv) ran baseline then candidate. [Reverse pass](p52qr-reverse.csv) ran the final candidate then baseline after adding credential and stale-caption safeguards. Match on pass, path, trial and clip. Exclude warm-ups, the different-speaker control and both sides of a pair if either saw a subagent handoff. Keep all rows in the CSVs. Exact scores ignore punctuation and case and use canonical project spellings. Times start at the beginning of the clip, including its 320 ms leading silence, and end at the first caption or committed text. Deltas are medians of per-clip differences. Negative values are faster.

| Pass | Path | Exact before → after | Word edits | Paired first caption | Paired commit |
| --- | --- | ---: | ---: | ---: | ---: |
| First | Native | 14 → 17 of 18 | 5 → 2 | −3 ms | −1.5 ms |
| First | Realtime | 10 → 15 of 16 | 9 → 2 | +2 ms | +6 ms |
| Reverse | Native | 14 → 17 of 17 | 3 → 0 | +1 ms | 0 ms |
| Reverse | Realtime | 10 → 14 of 17 | 10 → 4 | 0 ms | 0 ms |
| Combined | Native | 28 → 34 of 35 | 8 → 2 | −1 ms | −1 ms |
| Combined | Realtime | 20 → 29 of 33 | 19 → 6 | +1 ms | +4 ms |

All seven children completed successfully. The second pass reused the same worker across revision boundaries until it finished. Across 160 trials, remove eight warm-ups and eight different-speaker controls, then exclude four pairs that crossed worker boundaries. All eight controls were rejected. This leaves 68 matched pairs. The general set includes the three questions about Parakeet. Each client got 2/6 of those questions right before and 6/6 after. These are three unique questions repeated twice.

In the reverse pass median paired commit time was unchanged on both paths. The combined Realtime median rose by 4 ms. The largest increases were 129 ms for a first caption on the bird sentence and 116 ms for a commit on “cash price”, both in the reverse Realtime pass. Those same clips rose by 1 ms and 3 ms respectively on the first pass. The timing data cannot rule out regressions on individual turns. Native had a maximum increase of 12 ms to commit. Realtime still heard “beads” for “beats” and “paraget” for the bird in the reverse pass. The corrected project name was reliable only in these specific contextual trials.

**Verification.** 231 Python and 208 Node tests passed with zero skips. Python compilation passed. The two passes include the same algorithm. The repeat also covers the final Desktop caption guard. Neither pass measures full conversational response latency.


**Isolating the pronunciation step.** Reprocess the 36 non-warm-up owner transcripts from the first baseline, including handoffs, as text. Keep the newly selected terms fixed. With no personal mapping, spelling repair changed three transcripts. With the mapping, it also fixed two “Peregate” variants, one per client. In 50 repetitions with warm eSpeak NG, median index construction rose from 161 to 190 µs and median per-transcript correction from 11.9 to 13.3 µs. This is an isolated CPU measurement. It excludes streaming decode and device timing.

**Limits.** One synthetic English voice and repeated clips provide a regression check. They cannot establish accent generalization, live speakerphone performance or long-run tail latency. Capitalizing “Parakeet” in the ordinary bird sentence counts as a word match. The scorer counts “bookshelf” instead of “book shelf” as two word edits. The model still needs a real speaker trial for corrections, Taglish and normal conversational overlap.

#### Reproducing the paired history trial

Use the same harness in each checkout, preserving its own `dashboard` and `desktop` sources. Generate the PCM once in a fresh directory shared by both runs. The load command uses the configured Hermes account and can incur charges. Set `RESULT` separately for baseline and candidate. Repeat in reverse order to check timing.

```sh
"$HERMES_PYTHON" -m experiments.context_replay generate "$PCM"
"$HERMES_PYTHON" -m experiments.load_replay both "$PCM" --ws "$WS_WRAPPER" --asr nemotron --series --history --cases banana name colleague project context pair money garden negative topic letters spoken code define terms mixed edit othercase banana other > "$RESULT"
"$HERMES_PYTHON" -m experiments.score_history baseline.jsonl candidate.jsonl paired.csv
```

### P5.2s and P5.2t

**Result.** Keep the 80 ms scheduling for both first captions and near-complete pauses. On the matched short requests, the selected Realtime version saved 36 ms to first caption and 26 ms to commit at the paired median. Native stayed within 3 ms of baseline at the paired median. Both preserved the words in every post-warm-up owner trial. The listener found an additional native opportunity. Realtime cue counts held steady.

**Scope.** On the same Mac, replay one set of paced synthetic clips against `d1c9d99` and the candidate. Use the P5.2q history, local Nemotron INT8, temporary Samantha enrollment, Smart Turn and the predictive listener. Native uses the Desktop controller with simulated devices and the real local helper. Realtime uses a loopback WebSocket with 40 ms appends. Each path has one warm-up, 20 short trials, four long passages and one different-speaker check. The two subsequent runs change only Realtime endpoint scheduling. All ten [GPT-6.2 Sol children](p52st-jobs.csv) completed their text-only test plans across 156 trials. A pair counts as matched only if the worker was running at every recorded event in both clips. Keep handoffs in the CSVs.

**First comparison.** [Matched timings and text](p52st-trials.csv) use milliseconds from clip start, including leading silence. Paired changes take the median of individual differences. Commit measures the transcript reaching the client. The probes suppress the talker answer and play no sound. They do not measure mic pickup, naturalness or time to hear an answer.

| Path | Matched short | Exact before → after | Word edits | First caption medians | Paired change | Commit medians | Paired change |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Native | 20 | 19 → 19 | 2 → 2 | 1067.5 → 1065 | +3 | 2532 → 2536.5 | +1 |
| Realtime | 18 | 16 → 16 | 3 → 3 | 1042 → 992 | −38.5 | 2771 → 2785 | +3 |

All 48 post-warm-up owner transcripts kept the same words. The short Realtime trials `mixed` and `edit` crossed a worker transition in one run each. The residual short errors were “bookshelf” for “book shelf” on both paths and “beads” for “beats” on Realtime.

**Where time went.** Early 80 ms feeds after verification advanced the first caption in all 18 matched Realtime pairs by 2–107 ms. The median start of the feed that produced it moved from 1001 to 951 ms. Processing that feed took 44 and 42 ms respectively. A separate 1,000-iteration CPU probe measured 0.080 ms median and 0.098 ms p95 for the Realtime framing and conversion of 160 ms, excluding sockets and inference.

Commits changed by −50 to +161 ms. On the Redis question, the last regular feed began at 2562 instead of 2441 ms, even though the final flush fell from 84 to 50 ms. The first feed also moved from 42 to 0 ms. The continuous client can carry audio queued during the previous flush into the next turn. Its 160 ms decoder boundaries need not line up with clip starts. The trace localizes much of this spike to the timing of the endpoint feed. It does not establish a cause for every historical outlier.

**Endpoint experiments.** After a Smart Turn verdict, [checking the exact remaining silence](p52st-release.csv) saved 98 ms at median commit over 19 matched short pairs. It also shifted later feeds off the client packet grid. One first caption slipped 345 ms, “beats” improved and “putting up” became “potting up.” We rejected this variant.

**Selected version.** [Pauses rechecked on the 80 ms grid](p52st-aligned.csv) retained all 24 post-warm-up Realtime transcripts after word normalization. The 19 matched short pairs stayed at 17 exact and three word edits. First caption medians went from 1042 to 995 ms, with a paired median of −36 ms and a range of −130 to +30 ms. Commit medians went from 2732 to 2724 ms, with a paired median of −26 ms and a range of −135 to +61 ms. The Redis question committed 5 ms later. Across the same 18 short pairs shared with the first comparison the paired changes were −33.5 and −17 ms. These small samples show remaining jitter. They cannot establish a production tail bound.

The final build uses the native path from the first comparison and the aligned Realtime scheduler. Realtime emitted on 2 of 3 matched long turns in both versions and 3 of 4 with the handoff included. The baseline `edit` trial and aligned `longer` trial crossed handoffs. In each Realtime-only CSV, `candidate` is that experiment and `base` reuses the original baseline. The job log identifies the exact-frame experiment as `release` and the selected version as `aligned`.

**Predictive listening.** In the first comparison the native client emitted cached acknowledgment audio on 1 → 2 of 3 matched long turns. Realtime emitted on 3 → 3 of 4. Including the native handoff gives 2 → 3 of 4. Neither path emitted on short requests or accepted the other speaker. Counts represent audio events, with playback muted.

[Listener-only replay](p52st-listener.csv) used identical scored frames grouped into 160 ms packets. A long passage with at least one opportunity counts once. Development went from 8 to 11 of 24, the prior holdout from 3 to 4 of 12, and six new sentences across three voices from 5 to 6 of 18. All 42 short controls stayed quiet. The new set gained two opportunities and withdrew one when predicted continuation dropped. Two development opportunities were within a second of clip end, including one newly admitted. These are timing candidates. Human judgment of placement is still open.

#### Reproducing the timing and listener checks

Use the history setup above with the same instrumented experiments on both revisions. The listener replay accepts a separate empty folder per split. Compare the first hit per voice and sentence on identical saved scores. Use `--held` or omit the split flag for the earlier sets.

```sh
"$HERMES_PYTHON" -m experiments.load_replay both "$PCM" --ws "$WS_WRAPPER" --asr nemotron --series --history --cases banana name colleague project weather context pair money garden negative tech topic letters spoken code define walk terms mixed edit othercase banana longer money garden other > "$RESULT"
"$HERMES_PYTHON" -m experiments.score_history baseline.jsonl candidate.jsonl paired.csv
"$HERMES_PYTHON" -m experiments.cue_replay .review/new-listener --fresh > .review/listener.jsonl
"$HERMES_PYTHON" -m experiments.realtime_overhead
```

### P5.2u and P5.2v

**Result.** Realtime made fewer transcription errors and the two largest first-caption stalls disappeared. Typical first captions were slower, and a separate commit outlier remains. Both clients acknowledged the technical explanation that they previously missed.

**Method.** Replay the same synthetic 16 kHz recordings against `cefee1c` and this build on the same Mac. Each client kept its session open for 51 trials per revision. Each series contains one warm-up, 41 short commands and questions, seven long turns and two different-speaker controls. As in P5.2s, use the same six history exchanges, Nemotron INT8, temporary Samantha enrollment, Smart Turn and the predictive listener. The native probe uses the real Desktop controller and local helper with simulated audio devices. Realtime uses a loopback WebSocket with paced 40 ms appends. Suppress the talker answer and mute all playback.

[Worker results](p52uv-jobs.csv) cover 16 successful, tool-free GPT-6.2 Sol children generating test plans. Match a trial by path, position and clip. Count it as loaded only when all recorded events on both sides observed a running child. Retain handoffs, warm-ups, controls, raw transcripts and timing stages in the [204 trial rows](p52uv-trials.csv).

**Timing.** Start the caption clock at the first active 10 ms frame. Start the commit clock at the end of the last active frame. For this clean synthetic audio, activity means RMS of at least 100 in signed PCM16 units. These offline estimates are independent of the runtime detector. Earlier sections measured from the beginning of the file. Median, nearest-rank p95 and nearest-rank p99 are in milliseconds. At this sample size p99 is the maximum, and a single slow trial can change the ranking.

| Path | Matched short | Exact | First caption p50 / p95 / p99 | Commit p50 / p95 / p99 |
| --- | ---: | ---: | ---: | ---: |
| Native before | 40 | 38 | 746.5 / 770 / 780 | 489 / 544 / 553 |
| Native after | 40 | 38 | 748 / 779 / 783 | 492 / 544 / 550 |
| Realtime before | 40 | 36 | 674 / 728 / 1068 | 589 / 637 / 642 |
| Realtime after | 40 | 38 | 765.5 / 814 / 824 | 548 / 619 / 754 |

**Tradeoff.** Realtime’s slowest first caption improved by 244 ms, but the median and p95 rose by 91.5 and 86 ms. Median and p95 time from speech end to commit improved by 41 and 18 ms. The slowest commit increased by 112 ms. On that request the last feed moved from 2762 to 2984 ms, while the flush fell from 88 to 42 ms. Keep this outlier. The trace cannot identify the cause of all scheduling delays.

Taking the median of within-clip changes instead, Realtime first captions moved 78.5 ms later and final transcripts moved 17 ms earlier. Native changes were +3 ms and +2 ms respectively. The maximum start time of the feed that produced the first Realtime caption moved from 1322 to 1084 ms. Its median moved from 956 to 1042 ms. The timing tradeoff starts before the final flush.

**Accuracy.** Across all 48 owner clips after warm-up, including handoffs, native stayed at 44 exact with six word edits. Realtime rose from 43 to 46 exact, with word edits falling from seven to four. Both “count the beats” requests and one “ripe banana” improved. No correct baseline transcript lost a word match. “Bookshelf” for “book shelf” counts as two word edits. Retain the native “potting up” errors as known misses. This scoring ignores capitalization and punctuation.

**Coverage.** Trial 23 crossed a handoff in both paths and both revisions. Trial 48 crossed one in the native candidate and both Realtime runs. The comparison uses the original native candidate and the last Realtime run. The last change affects long all-zero prefixes. Rebuilding the native ten-frame pre-roll yielded byte-identical decoder inputs for all 51 native trials. In the worker log, `base` covers both original paths, `double_trim` covers the native candidate and the first Realtime experiment, `lead320` covers the second Realtime experiment and `selected` covers the retained Realtime run. The four runs total 306 trials including the two rejected Realtime variants.

**What caused the stalls.** In the baseline, two repeats of the banana question took 1040 and 1068 ms from speech onset to first caption. Their first text came from a later decoder input. The [decoder sweep](p52uv-phase.csv) holds the recording constant and adds zero through three silent 40 ms packets before conversion. It uses the same acoustic vocabulary and an initial 800 ms buffer followed by 80 ms feeds. Its clock is the amount of the original clip consumed when the decoder first emits text. This is an isolated local probe without pacing, speaker verification or post-processing.

With zero to 120 ms of artificial carry, the identical question sometimes became “right banana” or needed 1280 ms of clip audio for first text. A first attempt to remove the queued silence and then apply the usual onset adjustment changed “putting up” to “potting up” on both long passages. Restoring 320 ms without a second trim fixed that word but changed “Bok Choy” and “cash.” See the [two rejected Realtime runs](p52uv-alternatives.csv). These rows are excluded from the selected comparison.

**Lead selection.** For the [fixed-length sweep](p52uv-leads.csv), disable automatic onset adjustment in an isolated worker. Convert each original synthetic clip through the Realtime resampler and shorten only its leading zeros. Reuse the same acoustic hints and project spelling pass. Subtract the lead change from the feed position to express first text on the original clip clock. Across 22 distinct recordings, the best two lengths both missed only “book shelf” versus “bookshelf.” Select 240 ms for the shorter input requirement at both the median and maximum. These are calibration clips reused in the loaded replay, so the accuracy check measures regressions on this set.

| Lead | Exact out of 22 | Median input to first text | Maximum input |
| ---: | ---: | ---: | ---: |
| 160 ms | 21 | 960 ms | 1200 ms |
| 200 ms | 18 | 920 ms | 1160 ms |
| 240 ms | 21 | 880 ms | 1120 ms |
| 256 ms | 20 | 864 ms | 1104 ms |
| 280 ms | 19 | 1080 ms | 1080 ms |
| 320 ms | 19 | 1040 ms | 1040 ms |

**Selected decoder.** When the verified buffer begins with at least 320 ms of digital zeros and the onset is nine to eleven 40 ms packets into the stream, keep six packets of lead-in and skip a second alignment. Retain the normal decoder path for shorter or noisy starts. The isolated six-clip sweep rose from 14 to 19 exact transcripts across 24 offsets with no lost match. The slowest first text required 1120 instead of 1280 ms of clip audio. This intentionally narrow check cannot establish how much a noisy microphone will benefit.

**Listener.** With continuous worker coverage each client emitted acknowledgment audio on four of six long turns before and six of six after. Including handoffs, the count rose from five to seven of seven on both paths. The two newly covered turns repeat the same technical explanation. Neither client emitted on short requests or accepted a different speaker. See the [lead-in experiment](PREDICTIVE_BACKCHANNELS.md#p52u) for model scores versus actual cue decisions. These are synthetic regression checks. They cannot establish conversational timing on a built-in microphone, speaker echo performance, user preference, or latency to the first spoken answer.

#### Reproducing P5.2u and P5.2v

Generate `PCM` once as in P5.2q. Use this revision's experiments in both checkouts and keep the corresponding runtime sources. The load command runs real Hermes jobs and can incur provider costs. Use separate output files per revision. Replay three lead lengths with the same `--fresh` clips for the listener comparison.

```sh
"$HERMES_PYTHON" -m experiments.load_replay both "$PCM" --ws "$WS_WRAPPER" --asr nemotron --series --history --cases banana name colleague project weather context pair money garden negative tech topic letters spoken code define walk terms mixed edit othercase banana longer money garden other spoken edit name negative context tech pair banana topic mixed letters project othercase code define walk terms colleague money garden weather banana spoken edit other > "$RESULT"
"$HERMES_PYTHON" -m experiments.score_history baseline.jsonl candidate.jsonl paired.csv --pcm "$PCM"
"$HERMES_PYTHON" -m experiments.turn_alignment "$PCM" --decoder > "$RESULT_CSV"
for lead in 224 320 440
do
  "$HERMES_PYTHON" -m experiments.cue_replay .review/new-listener --fresh --lead-ms "$lead" > ".review/lead-$lead.jsonl"
done
```

### P5.2v.1 through P5.2w

#### First captions

We changed one decoder input. When at least 320 ms of digital zeros precede a verified onset nine to eleven packets into the input, retain 160 ms instead of 240 ms. Both lengths scored 21/22 in the [isolated lead sweep](p52uv-leads.csv). The earlier sweep used a fixed 800 ms first feed. A paced session starts decoding when speaker verification succeeds, so the ranking can change. Ordinary short or noisy starts, context bias, INT8 weights, speech detection and speaker checks keep their existing paths.

The [paired replay](p52w-paired.csv) uses the previous measured Realtime run at `e8058c1` and a fresh 51-turn run with the same files, order and history. Each session ran alongside three real GPT-6.2 Sol children in sequence. Both recordings of each matched turn had to remain under load. Times below use the same speech bounds as P5.2u. With 40 pairs, nearest-rank p99 equals the maximum.

| Realtime, matched short turns | Exact words | First caption p50 / p95 / max, ms | Speech end to commit p50 / p95 / max, ms |
| --- | ---: | ---: | ---: |
| Previous | 38/40 | 765.5 / 814 / 824 | 548 / 619 / 754 |
| Four packets | 38/40 | 615 / 898 / 907 | 575 / 615 / 649 |

The two medians differ by 150.5 ms. The median change within pairs was 61.5 ms earlier for captions and 10 ms later for commits. Every accepted transcript retained the same words. Both misses in the matched subset were the repeated book shelf clip. Both other-speaker controls were rejected and all seven long turns received a cue, including worker handoffs.

**Tail cost.** Ten matched captions took over 825 ms with the shorter prefix. All were repeats of four clips (`negative`, `topic`, `edit` and `banana`). Their first text came from a later decoder feed. Keeping less silence can make a word available one chunk earlier or require more speech to reach the next chunk. Do not reduce the voice verification threshold or publish guesses to mask the delay. The previous 754 ms commit did not recur in this paired run. That result alone cannot establish a scheduling fix.

#### Continuous Realtime session

The [117-turn replay](p52w-continuous.csv) used one connection, the same six completed history exchanges and five successive Hermes children. It contains a warm-up, 110 short trials, three long explanations and three different-speaker controls. Four short trials crossed job boundaries. The other 106 had continuous coverage.

| Measured interval on 106 short trials | Median | p95 | p99 | Max |
| --- | ---: | ---: | ---: | ---: |
| Speech start to first caption | 678.5 ms | 900 ms | 905 ms | 917 ms |
| Speech end to commit | 583.5 ms | 615 ms | 634 ms | 650 ms |

The listener acknowledged each explanation and stayed quiet on all short requests. All three other-speaker clips were rejected. Exact matches were 96/106 loaded and 99/110 including handoffs. All eleven misses were the same clip. The recognizer kept “Deep Gram” as spoken where the scorer expected “Deepgram.” This project history names Freefall and Parakeet and omits Deepgram. The longer run has a different clip mix and no paired baseline. It checks consistency across turns and cannot establish a change in general accuracy.

#### First answer audio

The two clients share the same synthetic files, order, temporary speaker reference, local Nemotron INT8, Qwen4-35B-A3B talker and Kokoro Heart. The [answer trace](p52w-responses.csv) keeps every answer, including the initial warm-up and any job boundary. Use only pairs with continuous worker coverage from trial start through playback. A separate tool-free GPT-6.2 Sol child generated a test plan while each client ran. [Job receipts](p52w-jobs.csv) record successful requests and output lengths. No job text, enrollment data, provider tokens or audio is stored here.

The clock starts at the end of the last active 10 ms speech frame except for captions, which start at speech onset. Native runs the actual Desktop controller against the local helper. Its end marker is the first validated answer WAV presented to a simulated audio element. Realtime uses paced 40 ms appends over a loopback WebSocket and stops the answer clock at the first valid answer PCM delta. A cached cue cannot satisfy either test. Both require a completed answer and one talker stream. Native simulates playback duration. Realtime streams at playback pace. Neither measures the DAC, loudspeaker or acoustic echo.

The first token is the first nonempty content delta, which may include the JSON wrapper. Validation covers the whole spoken answer. Synthesis can begin on a private lead clause before validation completes. The instrumentation uses the host wall clock for cross-process stage marks and the client monotonic clock for the end-to-end interval. Stage medians are separate distributions and do not add up to the median response time.

| Ten matched turns per client | Caption | Commit | First content delta | Validated | First answer audio | Slowest answer |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Native | 770 ms | 529.5 ms | 762 ms | 837.5 ms | 1,357 ms | 8,069 ms |
| Realtime | 898 ms | 612.5 ms | 892.5 ms | 1,072.5 ms | 1,860 ms | 2,672 ms |

Except for the final column these are medians. With ten pairs p95 and p99 are both the maximum. Native ran first and its initial turns overlapped the final child from the continuous replay. The two clients also generated different wording and speech lengths. The gap between medians is not an estimate of WebSocket overhead. The median interval from commit to the first content delta was 253.5 ms on native and 257 ms on Realtime. The median interval from first render completion to observed audio was 1 ms on both.

All ten paired transcripts matched the requested words on both clients. Both answered in Celsius after a metric preference and switched to Fahrenheit on correction. The native worker finished during the final banana question. We kept those rows outside the matched set. On that last question Realtime wrote “right banana” instead of “ripe banana” and still answered “Yellow.” No phrase-specific replacement was added. Transcript matches do not grade the answers. For example, both long ice explanations misstated buoyancy. Floating ice displaces its own weight in water.

The native outlier followed a long answer. On “Make that shorter” verification and first text appeared 4,745 ms after speech onset. Commit was 4,122 ms past speech end. The first content delta followed 333 ms later and the first Heart render took 3,500 ms. The trace locates two separate waits without establishing why the local stages stalled.

**Separate repeat.** We ran a [shorter schedule](p52w-repeat.csv) under one fresh child. After the banana warm-up the three matched prompts were the ice explanation, “Make that shorter” and the sky question. The worker finished during the last Realtime week question. All transcripts matched. On the shortening request first audio arrived at 1,435 ms native and 1,458 ms Realtime. The original stall did not repeat. Both answers shortened the explanation but exceeded the suggested six words. System-wide swap activity during the repeat warrants a separate pressure trace before attributing the earlier spike to memory. Keep this small repeat separate from the first run.

#### Reproducing P5.2v.1 through P5.2w

Use the installed Hermes environment. Generate the files once using a new directory. For the 51-turn pair run the P5.2u history schedule in Realtime mode against each runtime and score with the same command above. The extended run keeps the same history without injecting the spelling of Deepgram. The answer run uses the default synthetic test vocabulary on both clients. For the separate repeat use `--cases banana ice shorten sky week` and fresh output paths. These load commands invoke real configured model providers and may incur charges.

```sh
"$HERMES_PYTHON" -m experiments.context_replay generate "$PCM"
"$HERMES_PYTHON" -m experiments.load_replay realtime "$PCM" --ws "$WS_WRAPPER" --asr nemotron --history --extended > continuous.jsonl
"$HERMES_PYTHON" -m experiments.score_extended continuous.jsonl continuous.csv --realtime --pcm "$PCM"
"$HERMES_PYTHON" -m experiments.load_replay both "$PCM" --ws "$WS_WRAPPER" --asr nemotron --answers --series --cases banana week ocean math sky preference boil change ice shorten season banana > answers.jsonl
"$HERMES_PYTHON" -m experiments.response_replay answers.jsonl "$PCM" responses.csv
```

### P5.2x and P5.2y

**Setup.** On the same 16 GiB M2 MacBook Air, run `cabfbd4` then the revised workers in separate copies, native first and Realtime second in each. Use the P5.2w command, prompts, saved PCM, score definitions and muted outputs above. No microphone, physical speaker or Freefall. Keep streaming Nemotron INT8, Voice ID, Smart Turn, Qwen4-35B-A3B and Kokoro MLX af_heart. Each client runs against a live Hermes GPT-6.2 Sol subagent writing a tool-free test plan. [Worker receipts](p52xy-jobs.csv) show calls, output lengths and terminal durations. The [answer data](p52xy-answers.csv) includes warm-ups and job transitions. The `paired` column requires the same prompt under uninterrupted load on both paths in both builds.

**Memory.** In both isolated copies log `time.time_ns() // 1_000_000`, `mx.get_active_memory()`, `mx.get_cache_memory()` and `mx.get_peak_memory()` after each Heart WAV and Nemotron packet. Sample `vm_stat` every second. Take the highest observed free-cache value per worker and counter differences bracketing the first trial clock to the last completion on each path. These [measurements](p52xy-memory.csv) are private replay instrumentation only. MLX reports reusable allocator buffers separately from active tensors. The free-cache target is soft because reclamation happens on subsequent allocations. Swap counters cover the whole Mac, in 16 KiB pages.

| Client | Heart free cache before → after | Heart peak active before → after | Nemotron free cache before → after | System pages swapped out before → after |
| --- | ---: | ---: | ---: | ---: |
| Native | 11,204 → 519 MiB | 1,553 → 1,502 MiB | 582 → 580 MiB | 321,740 → 0 |
| Realtime | 11,205 → 520 MiB | 1,875 → 1,698 MiB | 620 → 620 MiB | 491,646 → 0 |

Heart retained up to 10.94 GiB of reusable buffers on this 16 GiB Mac. Different phrase lengths created different allocation sizes. Limiting only Heart’s MLX free cache to 512 MiB reduced its sampled peak by about 95%. The system continued to swap pages in. No new swap-outs were observed during either updated client run. This is evidence of avoidable memory pressure. The previous 8.07 s stall did not recur in either build, so this experiment cannot establish its sole cause.

**Streaming.** The existing Qwen stream can now prepare a two-word opening sentence or a complete short answer before the final stop event. Neither path can publish a speculative render until the entire answer validates. Exact text reuses the WAV once. A longer answer retains the same sentence lookahead. The talker prompt asks for a concise first answer. No extra model or inference round trip.

**Timings in ms.** All 11 scored transcripts matched the requested words for every client and revision. Ignore punctuation and case as in P5.2w. Exclude the initial warm-up. All other prompts remained under continuous load. Caption time starts at speech onset. Commit, token and answer time start at speech end. First render duration measures Heart alone. Report medians and the maximum, which also equals nearest-rank p95 at this sample size.

| Path | Caption | Commit | First content token | First render duration | First answer audio | Slowest answer |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Native before | 766 | 527 | 761 | 442 | 1,326 | 2,129 |
| Native after | 764 | 520 | 816 | 298 | 1,191 | 2,619 |
| Realtime before | 907 | 587 | 871 | 616 | 1,794 | 2,572 |
| Realtime after | 869 | 578 | 875 | 297 | 1,495 | 2,182 |

The median within-prompt change was 203 ms earlier on native and 345 ms earlier on Realtime. Synthesis started before validation on 4/22 baseline and 21/22 updated requests. The median overlap in each new client was 15 ms. Most improvement came elsewhere in the pipeline. Wording, render length, system load and provider timing varied. Do not attribute the entire gain to earlier streaming or infer an adapter cost from these separate runs.

Native’s longest answer wait increased by 490 ms. The water-boiling question took about 1.32 s to commit on both builds. The updated provider took another 576 ms to return its first content delta and gave a longer answer. The units and subsequent Fahrenheit correction were correct. Both builds included an inaccurate statement about displaced water in the ice explanation. Transcript accuracy and answer truthfulness are different measures. Physical speaker onset and human judgments of prosody remain untested.

**Controlled synthesis.** Run the following in two fresh Heart processes. The [fixed-text comparison](p52xy-heart.csv) uses the same two cues and eight previously generated synthetic answers. Only this probe fixes the random seed per utterance to make waveforms comparable. The timer covers synthesis, trimming and WAV encoding after model loading. The hashes describe the complete WAV. The live benchmarks leave sampling unchanged.

```sh
export HF_HUB_OFFLINE=1 OMP_NUM_THREADS=1 TOKENIZERS_PARALLELISM=false
HEART="$HOME/.hermes/voice/kokoro-heart/env/bin/python"
"$HEART" -I -B experiments/heart_pressure.py --baseline > default.csv
"$HEART" -I -B experiments/heart_pressure.py > bounded.csv
```

All ten outputs had the same length across cache settings. Three WAVs had identical hashes. Median render time across the eight answers was 218 ms with default caching and 200 ms with bounded caching. For a [sample-level check](p52xy-pcm.csv), repeat the commands with separate fresh `--wav-dir` paths and run the bounded version twice. Read the mono 24 kHz signed 16-bit WAV samples and compare at identical indices. In this second run 13 of 349,103 samples differed between cache settings and nine differed between the two bounded runs. Every difference was one integer step. This checks synthesis on the fixed text independently of variations in Qwen's output.

### P5.2z and P5.3a

**What changed.** The first token can sit just beyond a packet boundary. R59 aligns digital lead-in for the local Nemotron decoder. Desktop can request the next partial one 32 ms frame earlier once Voice ID passes, even if the echo guard still needs text. The echo guard continues to own the interruption decision. An earlier experiment with a 104 ms prefix changed “beats” to “beads” with vocabulary enabled. A 268 ms capture prefix changed “ripe” to “right.” Neither setting shipped.

A separate problem showed up in “Please compare the two options and … tell me which costs less.” In a diagnostic replay, Smart Turn scored the first pause at 0.644 while the caption still ended with “options.” The final flush supplied “and” too late. R59 uses the acoustic score to wait longer for uncertain releases, even when no linking word is visible. For a held sentence, one check on a longer clean release can avoid the full 1,280 ms wait. No extra language model call is involved.

**Measured on the 16 GiB M2 MacBook Air.** Compare `9b14381` and the revision here using the same paced Samantha recordings, temporary synthetic speaker enrollment, local Nemotron INT8, Smart Turn, Streaming Turn, Qwen4-35B-A3B and Kokoro Heart. A real tool-free Hermes GPT-6.2 Sol child generated a 100-case test plan in the background. Check the [job receipts](p52za-jobs.csv) and [answer rows](p52za-answers.csv). Run and job number identify each child. The Realtime run used the same provider code as the final revision. The subsequent Desktop-only fix separated verified decoding from echo clearance, so the native rows come from a fresh native run. A child from a previous replay can still be finishing while another starts.

The [P5.2w schedule](#reproducing-p52v1-through-p52w) includes a warm-up. Compare only prompts covered by a running job on both paths and both builds through the end of playback. The first caption starts at speech onset. The final transcript and first substantive answer audio start at speech end. The reference boundaries use 10 ms frames with RMS ≥100. Desktop measures receipt of the first WAV and Realtime measures first PCM. Neither includes speaker playback latency.

All 11 scored prompts per client matched the expected words on both builds, ignoring punctuation and case. Times are milliseconds. The paired change is the median of the differences for individual prompts.

| Client and event | Baseline median | Revised median | Paired change | Baseline max | Revised max |
| --- | ---: | ---: | ---: | ---: | ---: |
| Desktop first caption | 764 | 726 | −34 | 775 | 734 |
| Desktop final transcript | 519 | 459 | −80 | 1,320 | 765 |
| Desktop first content token | 803 | 754 | −50 | 1,618 | 1,009 |
| Desktop first answer audio | 1,269 | 1,192 | −40 | 2,147 | 1,440 |
| Realtime first caption | 868 | 725 | −120 | 964 | 780 |
| Realtime final transcript | 575 | 509 | −123 | 1,390 | 1,403 |
| Realtime first content token | 843 | 828 | −104 | 1,642 | 1,626 |
| Realtime first answer audio | 1,303 | 1,280 | −123 | 1,967 | 1,857 |

**Where time still goes.** The Realtime arithmetic question scored 0.356 on the initial release. It stayed on the 40-frame hold, with the final transcript arriving after 1,403 ms (baseline 1,390 ms). On the water-boiling question, the longer clean release cleared the hold. Realtime went from 1,361 to 617 ms. Some marginal positive scores now take longer to protect a continuation. With this sample size p95 is the maximum. Synthetic silence favors reproducible packet alignment. These measurements do not establish an improvement in room noise or a reliable upper bound.

**Mid-sentence pauses.** The eight English prompts on each client have gaps of 320–720 ms. Both clients retained the full continuation in all 16 trials, up from 15/16. Exact transcripts improved from 12/16 to 13/16. Both omitted “um” and Desktop transcribed “and” as “Ann” on the comparison request. 15 of the 16 before/after pairs had continuous worker coverage on both builds. The [continuation rows](p52za-pauses.csv) show both exact normalized words and whether the complete second phrase survived. Include worker transitions in this safety check. The baseline guard replay overlapped decoder probes, so this comparison scores words only. “Um” is part of the reference. A real speaker can pause longer than these tests, especially when switching languages.

To reproduce the pause test, generate the PCM once with this revision. Use the same replay harness on each build, with the baseline speech code unchanged. Keep the same three enrollment clips and the fourth speaker check. This series suppresses replies to isolate turn boundaries.

```sh
"$HERMES_PYTHON" -m experiments.load_replay both "$PCM" --ws "$WS_WRAPPER" \
  --asr nemotron --series --cases banana pause0 pause1 pause2 pause3 pause4 pause5 pause6 pause7 > "$BUILD-pauses.jsonl"
"$HERMES_PYTHON" -m experiments.score_history base-pauses.jsonl candidate-pauses.jsonl pauses.csv --pcm "$PCM"
```

### P5.3b and P5.3c

**Why some questions took over a second to close.** For “What is seven plus five? Just the number,” Smart Turn gave the final release a Realtime score of 0.356. On the same resampled clip, a clean release of 320 ms scored 0.490, while a 288 ms release scored 0.886. This is sensitivity to the feature window. The model was not spending an extra second computing. R60 still requires 320 ms of observed quiet. For a question followed by at least three more words, one fixed 288 ms view can release an uncertain hold. If that check fails, the existing wait stands. The ordinary 320 ms check remains for unqualified holds.

**What the listener hears.** Qwen gives simple facts with units up front. Heart can begin privately at terminal punctuation or a natural break after five words. Only a validated answer can release audio. Exact repeats of short validated answers can reuse Heart audio within the connection. No second language model, extra recognition pass or predefined spoken filler was added.

**Setup.** Rerun `05bf4f0` and the revised code in separate copies on the same 16 GiB M2 MacBook Air. Use the [P5.2w schedule](#reproducing-p52v1-through-p52w) and the same paced Samantha PCM, temporary synthetic speaker enrollment, local Nemotron INT8, Smart Turn, Streaming Turn, Qwen4-35B-A3B and Kokoro Heart. A real tool-free Hermes GPT-6.2 Sol child generated a 100-case test plan during each run. The [job receipts](p53bc-jobs.csv) identify workers by run and job number. A previous child can be finishing while the next replay starts. The two clients replay sequentially.

Ten prompts per client had continuous workload coverage on both builds. All 20 revised and all 20 baseline transcripts matched the expected words, ignoring case and punctuation. Exclude the warm-up and the final repeat on both clients because baseline Realtime crossed a worker transition on the repeat.

| Client and event | Baseline median | Revised median | Paired change | Baseline max | Revised max |
| --- | ---: | ---: | ---: | ---: | ---: |
| Desktop first caption | 725.5 | 730 | +3 | 737 | 740 |
| Desktop final transcript | 460 | 459.5 | −3.5 | 772 | 699 |
| Desktop first content token | 739.5 | 769.5 | +14 | 1,033 | 1,032 |
| Desktop first answer audio | 1,165.5 | 1,128 | −13.5 | 1,451 | 1,441 |
| Realtime first caption | 727.5 | 731 | +3 | 787 | 795 |
| Realtime final transcript | 471 | 496 | +3 | 1,376 | 660 |
| Realtime first content token | 803 | 833.5 | +19 | 1,590 | 927 |
| Realtime first answer audio | 1,186 | 1,153.5 | +25.5 | 1,959 | 1,505 |

Times in milliseconds. A caption starts at input speech onset. The other clocks start at the last active input frame. Speech boundaries use 10 ms frames with RMS ≥100. First answer audio means receipt of a substantive WAV on Desktop or PCM on Realtime, excluding notices. The paired change is the median of individual prompt differences. With this small sample p95 is the maximum. See [per-turn answers and timing](p53bc-answers.csv). The talker can vary its wording, and these runs do not isolate network variation from model or synthesis changes.

**Interpretation.** On Realtime the arithmetic example closed in 596 ms instead of 1,376 ms. First answer audio moved from 1,816 to 1,088 ms. The worst waits fell, but the median Realtime final rose by 25 ms. Desktop delivered audio sooner on six of ten paired questions and Realtime on four of ten. Realtime’s median audio time fell while its median within-prompt change was 25.5 ms slower. For instance, the revised Fahrenheit answer included the question’s subject and conditions, taking 1,505 ms to start versus 1,165 ms before. The median Realtime answer length grew from five to 8.5 words. The evidence supports better worst-case waits in this replay. It does not establish a uniform speedup.

**Exact repeat control.** The final “Yellow.” is outside the comparison. Heart returned that clip within the same millisecond on both revised clients after the talker supplied the exact same line. In a separate [fixed-text control](p53bc-reuse.csv), warm the real local Heart worker with “Hmm.”, render six short lines once each, admit the resulting clips and request them again in the same connection. All six reused WAVs matched byte for byte. First renders took 164–247 ms. Reuse took under 1 ms in this in-process check. This excludes the talker, network and playback. Closing the worker cleared the cache.

**Pause safety.** Replay 12 English prompts with gaps of 320–720 ms per client. The four added prompts cover unfinished modifiers, a comparison and a second unit. The [pause results](p53bc-pauses.csv) score whether the entire second phrase survived as the final suffix and whether the whole utterance matched after lowercasing and removing punctuation. Keep all rows for safety. Of 24 pairs, 22 had continuous worker coverage on both builds. The two job transitions involved other prompts.

| Metric | Baseline | Revised |
| --- | ---: | ---: |
| Full continuation on Desktop | 11/12 | 12/12 |
| Full continuation on Realtime | 11/12 | 12/12 |
| Exact normalized transcript on Desktop | 9/12 | 9/12 |
| Exact normalized transcript on Realtime | 10/12 | 10/12 |

In the baseline both clients closed the turn during the 640 ms pause between “compare the park and” and “the indoor market.” The revised clients kept the full continuation. Both still wrote “an” for “and” and omitted “um” in another prompt. Desktop also wrote “Ann” in the original comparison prompt. Longer waits on standalone comparisons are a trade-off. Acoustic echo, real interruptions, spontaneous Taglish and perceived prosody still need human testing.

Generate inputs with this revision. Use the same harness on each build, copying only the harness into the baseline. Run the answer commands from P5.2w. For the safety replay use the following schedule, suppressing replies.

```sh
"$HERMES_PYTHON" -m experiments.load_replay both "$PCM" --ws "$WS_WRAPPER" \
  --asr nemotron --series --cases banana pause0 pause1 pause2 pause3 pause4 pause5 \
  pause6 pause7 pause8 pause9 pause10 pause11 > "$BUILD-pauses.jsonl"
"$HERMES_PYTHON" -m experiments.score_history base-pauses.jsonl candidate-pauses.jsonl pauses.csv --pcm "$PCM"
```

### P5.3d and P5.3e

**First answer audio.** Both clients reached a median under one second with early replies enabled. In each client six of nine matched turns crossed that line. Slow replies still took up to 1.33 seconds. [Turn records](p53de-answers.csv) include the warmups, transitions and the full answers. [Job receipts](p53de-jobs.csv) identify each independent, tool-free Hermes subagent by run and job number.

| Client and event | Baseline median | Revised median | Paired change | Baseline max | Revised max |
| --- | ---: | ---: | ---: | ---: | ---: |
| Desktop first caption | 731 | 727 | −2 | 741 | 735 |
| Desktop final transcript | 447 | 438 | −6 | 692 | 667 |
| Desktop first content token | 742 | 515 | −204 | 934 | 964 |
| Desktop first answer audio | 1,100 | 857 | −177 | 1,342 | 1,325 |
| Realtime first caption | 746 | 730 | +2 | 779 | 791 |
| Realtime final transcript | 495 | 489 | −6 | 653 | 627 |
| Realtime first content token | 778 | 506 | −255 | 899 | 927 |
| Realtime first answer audio | 1,177 | 841 | −297 | 1,425 | 1,219 |

Measurements are in ms. First caption starts at speech onset. All other clocks start at the last active 10 ms input frame, RMS ≥ 100. Paired change is the median of per-prompt differences. Native uses the first validated 24 kHz WAV at the muted playback callback. Realtime uses the first answer PCM at the client. Neither includes a backchannel as an answer or the physical speaker delay. Private token time can precede commitment. Published audio must follow it.

**Method.** Compare `2a475f5` and this change on the same M2 MacBook Air with 16 GiB, using the same synthetic Samantha PCM, synthetic Voice ID reference, local Nemotron INT8, Smart Turn, Qwen4-35B-A3B and Kokoro Heart. Use the [P5.2w schedule](#reproducing-p52v1-through-p52w) with the candidate switches below. Each session starts with a banana warmup. Both clients and both builds must have continuous load for the full trial. An arithmetic turn and the final repeated banana crossed worker boundaries. This leaves nine common prompts, 18 transcripts per revision, all exact after normalization. The workload ran alongside the voice stack in real Hermes lifecycle jobs using GPT-6.2 Sol. This is a synthetic controller and loopback test, not a live microphone, room echo or acoustic playback measurement.

**Cost and limits.** The pause detector retained its original commit authority. Using ordinary partials for drafts missed final syllables. Privately flushing a copy of the local decoder gave the talker more time. Across all 24 candidate trials, including warmups and transitions, 39 provisional requests led to 20 reused answers and four ordinary replies. That is 43 talker requests versus 24 normally. Reuse requires exact matching, even for a capitalization change. The option stays off by default. Previous requests can incur charges after speech resumes. Qwen retained both temperature conversions, but its Realtime ice explanation said floating ice displaces more weight than its own. At equilibrium those weights are equal. Transcript accuracy does not establish factual parity.

**Taglish.** [Word-level comparison](p53de-taglish.csv) uses 12 development prompts, four additional mixed prompts and eight English controls on each transport. The English synthetic voice reads the mixed spellings. Production decoding remains English. A local multilingual Whisper Large v3 Turbo pass took about a second per warm clip in an exploratory run. A small decoder bonus for common Filipino words barely changed the hypotheses. Neither was added to the default path. The optional spelling pass uses adjacent Filipino markers and guarded word boundaries. It makes no language-model call.

| Matched mixed speech | Word edits / words before → after | Word error rate before → after | Exact turns before → after | Median first caption before → after |
| --- | --- | --- | --- | --- |
| Native, 16 turns | 43 → 35 / 108 | 39.8% → 32.4% | 1 → 4 | 727.5 → 726 ms |
| Realtime, 14 turns | 33 → 27 / 93 | 35.5% → 29.0% | 2 → 4 | 763.5 → 773 ms |

Require continuous job coverage on both revisions of each client. Realtime mix8 and mix11 crossed worker boundaries. All 16 English controls remained exact. Across the 30 matched mixed turns, errors fell from 76 to 62 over 201 reference words. Only eight entire turns matched. “Ilang minutes” and “Paki review ang last commit ko” improved, but “salamat” was still “Salem ot.” On the four additional mixed prompts, native gained one exact turn and Realtime gained none. Most gains are on familiar forms. The pass cannot reliably recover missing speech, names or negation. Spontaneous bilingual speech still needs testing.

**Pauses.** [Continuation records](p53de-pauses.csv) retain both the initial mixed-language failures and the rechecks. The baseline for the twelve English pauses comes from the preceding P5.3b/c candidate on this Mac. It used the same clips and workload. The four additional mixed pauses have no historical baseline. The candidate initially committed after “I need to finish this” before “kasi” was visible. The final recognizer spelled it “Kashi.” Both clients lost the continuation. The revised mixed-mode hold gives demonstratives and plausible connector sounds at least 768 ms of silence. This change can slow an intentional stop after a name or demonstrative. It did not apply to any scored English answer endpoint.

All 24 English clips retained the continuation at 320–720 ms gaps. Nineteen were word-exact on each revision. One baseline trial crossed a worker transition. All eight mixed rechecks retained the second clause and committed after speech ended. Six had the exact suffix. Both clients wrote “the meeting start soon” for “the meeting starts soon.” The worst mixed recheck waited 1.35 seconds after speech, a real cost of a conservative hold. These probes do not establish a general cutoff rate.

**Replay.** Generate a fresh clip folder once with `experiments.context_replay generate`. Use the same synthetic inputs on both builds. Both switches below are opt-in. Enabling early replies also permits provisional calls during the silent pause checks. Unset both switches on the baseline. Only copy the new clip definitions and choices into an old benchmark driver.

```sh
export DUPLEX_TAGLISH=1 DUPLEX_EARLY_REPLY=1
"$HERMES_PYTHON" -m experiments.load_replay both "$PCM" --ws "$WS_WRAPPER" \
  --asr nemotron --answers --series --cases banana week ocean math sky preference boil change ice shorten season banana > answers.jsonl
"$HERMES_PYTHON" -m experiments.response_replay answers.jsonl "$PCM" answers.csv
"$HERMES_PYTHON" -m experiments.load_replay both "$PCM" --ws "$WS_WRAPPER" \
  --asr nemotron --series --cases banana pause{0..15} > holds.jsonl
DUPLEX_EARLY_REPLY=0 "$HERMES_PYTHON" -m experiments.load_replay both "$PCM" --ws "$WS_WRAPPER" \
  --asr nemotron --series --cases banana mix{0..15} > mix.jsonl
"$HERMES_PYTHON" -m experiments.load_replay both "$PCM" --ws "$WS_WRAPPER" \
  --asr nemotron --series --cases banana mix{16..23} pause{12..15} > extra.jsonl
```

### P5.3f and P5.3g

**Qwen use.** The first pass cut 43 talker requests to 26 across 24 answers, including warmups and worker transitions. Discarded drafts fell from 19 to 2. Desktop reused 10 of 12 drafts and answered twice from the committed request. Realtime reused all 10 drafts and answered two more turns directly. Counts are application requests inferred from draft starts and the trace of the delivered answer. Provider retries and billing are outside the trace. [Per-turn records](p53fg-answers.csv) include the response text and the [job receipts](p53fg-jobs.csv) identify the workload by run and job.

**First answer audio.** Same Mac and [measurement clocks as P5.3e](#p53d-and-p53e). These are milliseconds to the first validated answer audio at the muted Desktop callback or the Realtime client. Captions start at speech onset. Other clocks start at the last active 10 ms input frame. Acknowledgments do not count. The median target held on both clients. Six of the twenty matched answers took at least one second.

| Client and build | Median caption | Median commit | Median first answer | Under 1 s | Slowest answer | Qwen requests |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Desktop 8fa3471 | 726.5 | 440.5 | 869 | 7/10 | 1,189 | 18 |
| Desktop revised | 725 | 427 | 880.5 | 7/10 | 1,793 | 12 |
| Realtime 8fa3471 | 726.5 | 482.5 | 833 | 6/10 | 1,486 | 16 |
| Realtime revised | 728.5 | 484.5 | 914 | 7/10 | 1,357 | 10 |

Use only the ten prompts per client under continuous load on all four paths. Omit the banana warmup and the ocean question that crossed a worker boundary. All 20 matched transcripts per build were exact after normalization. The median cost in this sample was 11.5 ms on Desktop and 81 ms on Realtime. Two Desktop drafts lost reuse after the chat capitalized “Seven” and “Two.” Keep exact context matching. The longest Desktop answer spent 829 ms rendering its first phrase. Its explanation of ice also misstated the weight of displaced water. Transcript accuracy and answer quality need separate checks.

**[Final repeat](p53fg-recheck.csv).** After tightening the partial-word match, short-name protections and last-packet checks, the same 24 turns again used 26 requests with two discards. All 24 transcripts were exact. This time the week question crossed a worker boundary. Across ten matched prompts, first answer audio took 896.5 ms median on Desktop and 873 ms in Realtime. Six of ten answers per client arrived in under a second. Maximums were 1,563 and 1,487 ms.

Nine prompts stayed loaded on both clients in **all three runs**. On that fixed set, Desktop medians were 878 ms at baseline, 883 ms revised and 944 ms on repeat. Realtime medians were 845, 925 and 816 ms. Request counts for the same 18 answers were 30, 20 and 20. The strongest evidence here is reduced extra work. Provider and synthesis variability remain visible even with identical inputs.

**Local Taglish.** Keep English Nemotron INT8 as the recognizer. In an exploratory warm decode of the first 24 synthetic clips, CPU Whisper Base with a short input window took 90.5 ms median. The standard padded CPU path took 379 ms and a six-second MLX Whisper Turbo experiment took 233 ms. The decoders used different settings. These are stand-alone compute times. Only the short CPU path entered the opt-in pause experiment. It never delays commitment to await a transcript.

**Recognition.** Each client heard 24 mixed clips and 12 English controls per build. Twenty-two mixed clips per client stayed under continuous load in both revisions. Two per client crossed worker boundaries on one of the builds. The [full transcript comparison](p53fg-taglish.csv) retains those rows. The table uses only continuously loaded pairs.

| Client | Exact mixed | Word edits | Median first caption (ms) | Median commit (ms) | Exact English controls |
| --- | ---: | ---: | ---: | ---: | ---: |
| Desktop | 4 → 7 of 22 | 52 → 47 | 728.5 → 728 | 451.5 → 414 | 12 → 12 of 12 |
| Realtime | 4 → 7 of 22 | 55 → 52 | 749 → 741.5 | 449.5 → 458.5 | 12 → 12 of 12 |

Across all 24 mixed prompts, both clients rose from 4 to 7 exact transcripts. None of the eight new mixed clips was exact on either version. No scored prompt gained word errors. “Ano ang … ng …” and “sa akin” benefited from spelling rules. Of 73 ready pause checks including warmups and empty hypotheses, two changed words, both on Desktop. One repaired “Salem ot” to “salamat.” Another recovered “natin” but left “say” where “sa” belonged. Realtime already recognized those words and gained from spelling alone. The later short-name and literal protections produced identical results when reapplied to the captured hypotheses. These results support keeping the audio check optional. This single synthetic English voice cannot establish how native speakers will sound, and negated mixed commands still have errors.

**Holding the floor.** Both revised paths kept the continuation through 320–720 ms gaps in all [32 pause trials](p53fg-pauses.csv). Thirty endings were exact. Both clients turned “kasi” into “Kashi” and “the meeting starts soon” into “the meeting start soon.” Only 21 complete transcripts were exact. One Realtime trial crossed a job boundary. Across all 16 clips per client, the median wait from speech end to final text was 1,287 ms on Desktop and 1,113.5 ms in Realtime. The longest wait was 1,454 ms. These intentionally hesitant turns test cutoffs, separate from the short answer schedule.

**Reproduction.** Follow [the P5.3e commands](#p53d-and-p53e) for synthetic Samantha PCM, synthetic Voice ID, local Nemotron INT8, Smart Turn, Qwen4-35B-A3B and Kokoro Heart. Use the same generated PCM on both revisions, copying only the new case definitions into the old replay driver. Leave Taglish spelling and early replies enabled on both builds for answers. Add `DUPLEX_TAGLISH_CHECK=1` on the candidate only, including holds. Use a single mixed-language series with `DUPLEX_EARLY_REPLY=0` and `--cases banana mix{0..35}` on each build. Run holds on the revised build with `--cases banana pause{0..15}`. Each load replay starts real tool-free GPT-6.2 Sol children through the Hermes lifecycle service. No operator voiceprint, microphone, speaker playback, Freefall or remote ASR participates.

### P5.3h and P5.3i

**Kokoro Heart.** On six fixed explanations, the first playable piece took **257 ms** median to synthesize, down from **489 ms** for a whole first sentence. Every one of the 18 paired renders improved. A single warm worker alternated render order and used the same text three times. Every follow-on render finished within the duration of its opening, with at least 1,255 ms to spare in isolation. [Fixed-text timings](p53hi-heart.csv) measure warmed synthesis alone. Splitting requires more work overall. No test here establishes how the join sounds over speakers.

**End to end.** Compare `bb1f5b9` with the revised code on the same Mac using [the P5.3e clocks](#p53d-and-p53e). All figures below are milliseconds. First answer audio starts at the last active 10 ms speech frame and ends when validated audio reaches the muted Desktop playback callback or the Realtime client. It excludes listener cues and physical output. Render time runs from the start to the end of the first synthesis. Qwen can overlap with that render. [All answer trials](p53hi-answers.csv) include warmups, job transitions and the generated text.

| Path | Median render | Median first audio | Under 1 s | Slowest first audio | Ice explanation |
| --- | ---: | ---: | ---: | ---: | ---: |
| Desktop baseline | 266.5 | 859.5 | 7/10 | 1,803 | 1,803 |
| Desktop revised | 296.5 | 892.5 | 8/10 | 1,179 | 991 |
| Realtime baseline | 279.5 | 1,025.5 | 4/10 | 1,328 | 1,328 |
| Realtime revised | 251 | 866 | 7/10 | 1,115 | 828 |

Ten questions per client had continuous Hermes load on both builds. The first banana warmup and the week question that crossed a worker boundary are excluded. Both revisions transcribed all 24 trials exactly after normalization. There were 26 talker requests at baseline and 25 after the change. The Desktop ice answer reused its draft only on the revised run, and Qwen's wording varied. Its first render fell from 866 to 316 ms. The Realtime ice render fell from 654 to 282 ms. Short replies have little to split, and the Desktop median increased by 33 ms. The generated explanation of ice misstated the weight of displaced water on both revisions. The exact scores measure transcripts only.

**Bilingual streaming experiment.** The comparison uses the same synthetic Samantha PCM, synthetic Voice ID, Smart Turn, listener, local Taglish spelling and client transports. Both paths ran without project vocabulary. The test compares the existing Nemotron INT8 setup with the optional P5.3g CPU check against a single local MLX Whisper Large v3 Turbo recognizer. This measures the two configurations as used, without isolating the contribution of the CPU check. The recognition series used no talker calls or answer playback.

The isolated adapter uses [Whisper’s Tagalog language token](https://github.com/openai/whisper/blob/main/whisper/tokenizer.py) with a generic bilingual prompt. Like other [streaming adaptations of Whisper](https://github.com/ufal/whisper_streaming), it decodes incoming audio repeatedly. It emits a provisional result after at least 800 ms of verified input, refreshes after another 960 ms of input and decodes the entire received turn again on commit. It never has future audio. Unlike Nemotron it cannot reuse a streaming encoder state. This probe uses mlx-whisper 0.4.3 with an eight-second positional table in the isolated child. Longer trials fail explicitly. The experiment does not register a new Desktop provider.

**Keep Nemotron INT8 as the default.** The [ASR records](p53hi-taglish.csv) include 36 prompts per client for Nemotron. Whisper completed Desktop. Its Realtime run has 27 usable comparisons. The table restricts each comparison to identical audio with continuous subagent load in both runs. Caption latency starts at speech onset, finalization at speech end. Both columns show medians in milliseconds. Word error rate counts insertions, substitutions and deletions against the reference word count.

| Taglish clips | Exact | Word errors | Error rate | First caption | Finalization |
| --- | ---: | ---: | ---: | ---: | ---: |
| Desktop Nemotron | 7/22 | 50/145 | 34.5% | 727.5 | 410.5 |
| Desktop Whisper | 2/22 | 52/145 | 35.9% | 864.5 | 684 |
| Realtime Nemotron | 7/18 | 38/121 | 31.4% | 768 | 439.5 |
| Realtime Whisper | 1/18 | 43/121 | 35.5% | 860.5 | 702.5 |

Whisper recovered “Ilang tasks ang pending today?” on Desktop, but both models still made substantial mixed-language errors. The English controls scored 12/12 versus 8/12 on Desktop and 7/7 versus 4/7 in Realtime, in Nemotron and Whisper order. Formatting accounts for three Desktop Whisper misses (“&”, “7” and “$35”). “Cash prize” for “cash price” was a substitution. Realtime Whisper produced two formatting differences and repeated “Do not delete the file.” No tools or tasks were invoked from these transcripts. One English synthetic voice is insufficient to establish natural Taglish accuracy.

**Failed runs and coverage.** Realtime closed with code 1013 when the bounded audio queue filled. This happened at a 480 ms refresh and again at 960 ms. A slower refresh alone did not resolve the backlog. The 960 ms Desktop stream completed under two successful child jobs. The separate 960 ms Realtime attempt completed the warmup and `mix0` through `mix26` under a successful child before its next child hit HTTP 429. Later retries on the restarted Mac in Low Power Mode also overflowed, including a probe without a child. Keep the queue limit unchanged. Exclude incomplete and failed jobs, including the unverified Realtime results for `mix27` through `mix35`. Those nine rows appear only for Nemotron and are unpaired. Further exclude worker transitions from the matched table. Treat the Realtime numbers as conditional on successful service. They cannot establish sustained streaming reliability.

**Reproduce.** Use the [P5.3e synthetic clip generator and answer schedule](#p53d-and-p53e), including the 36 current mix definitions. Enable `DUPLEX_EARLY_REPLY=1`, `DUPLEX_TAGLISH=1` and `DUPLEX_TAGLISH_CHECK=1` on both builds for the answer trials. Run the following probes separately on the revised build. The ASR comparison needs the existing local MLX Whisper environment and weights under `~/.hermes/voice/mlx-stt`. [Job receipts](p53hi-jobs.csv) use the run and job columns to identify each tool-free GPT-6.2 Sol child.

```sh
"$HERMES_PYTHON" -m experiments.heart_opening > heart.csv
export DUPLEX_EARLY_REPLY=0 DUPLEX_TAGLISH=1
DUPLEX_TAGLISH_CHECK=1 "$HERMES_PYTHON" -m experiments.load_replay both "$PCM" --ws "$WS_WRAPPER" \
  --asr nemotron --no-vocabulary --series --cases banana mix{0..35} > nemo.jsonl
DUPLEX_TAGLISH_CHECK=0 "$HERMES_PYTHON" -m experiments.load_replay both "$PCM" --ws "$WS_WRAPPER" \
  --whisper-prefix --no-vocabulary --series --cases banana mix{0..35} > bilingual.jsonl
"$HERMES_PYTHON" -m experiments.score_history nemo.jsonl bilingual.jsonl comparison.csv --pcm "$PCM"
```

### P5.3j and P5.3k

**Loaded recognition replay.** Compare `9c06ef1` and the revised provider on this Mac. Each build ran one banana warmup and the same 36 synthetic Samantha clips per path. The native path exercises the Desktop voice controller through the Mac helper. Realtime uses the loopback WebSocket. Both use local Nemotron INT8, synthetic enrollment, Smart Turn, opt-in Taglish spelling and the existing nonblocking local check. Project vocabulary and early answer drafts are off. Three real, text-only GPT-6.2 Sol workers finished per build. The table includes mixed utterances with uninterrupted worker coverage on both builds. Clocks are milliseconds from first speech to first caption and from last speech to final text.

| Path | Matched | Exact | Word edits | Word error | Median caption | Median final |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Native before | 22 | 6 | 52/142 | 36.6% | 732 | 523 |
| Native after | 22 | 9 | 44/142 | 31.0% | 724 | 450.5 |
| Realtime before | 23 | 6 | 57/152 | 37.5% | 762 | 546 |
| Realtime after | 23 | 7 | 55/152 | 36.2% | 724 | 459 |

All 12 English controls were correct on each client and build. No early final occurred. Across all 24 mixed clips, native moved from 6 to 9 exact and Realtime from 7 to 8. Mixed speech remains unreliable. The slowest matched Realtime caption increased from 1,142 to 1,157 ms and finalization from 1,404 to 1,420 ms. Scheduling, load and whether the opportunistic check finishes vary. These are sequential runs on the same clips used for development. They do not establish microphone accuracy, answer latency or a causal speedup. The additional repairs use existing hypotheses and protect literals and pinned terms.

**Backlog.** A blocked decoder previously disconnected the client at 32 pending events. An initial three-second grace period also failed under heavy load. That aborted run is excluded. The revised socket waits for queue space until the decoder returns, the provider times out or the client disconnects. A loopback regression sends 48 packets and a commit, verifies packet order and requires final text. Replay now consumes its clear acknowledgment before the next trial. An independent stress run paused the first feed of mix3 for five seconds under one real GPT-6.2 Sol worker. All eight turns committed over the same connection, including six following the stalled turn. The stall still cost time and the mixed-language transcription of mix3 was wrong.

[Per-clip results](p53jk-taglish.csv) · [Worker receipts](p53jk-jobs.csv) · [Forced stall](p53jk-stall.csv)

Use the Nemotron command in P5.3i on each checkout with identical PCM and settings. For the stall probe, delay the first call to the measured feed by five seconds on mix3 only. Run Realtime with cases `banana mix3 mix4 mix5 mix19 mix25 mix28 mix35`. The injected wait is confined to the isolated harness.

### R65 · Room speech and dropped connections

On this Mac I used a temporary synthetic Samantha enrollment, 16 kHz mono speech in 160 ms packets, the local CAM++ verifier and Silero. In a gate-only comparison to `10a22eb`, all 36 mixed-language clips passed on both versions. The median input needed to verify the speaker was 800 ms on both. That measures audio duration, not wall-clock latency. Daniel taking over after 3.2 seconds of Samantha speech used to pass as one turn. The revised gate discarded that turn.

A separate installed-model probe used Nemotron INT8 with Smart Turn, without chat or action execution. The banana question transcribed correctly alone, after Daniel, mixed with Daniel at 0.2 gain, and again after the other trials. Equal-gain overlap produced no usable text. Daniel and Moira alone were rejected. Karen alone was incorrectly accepted. These are individual synthetic cases, not a false-acceptance estimate or a recording of the user. Rechecks consume CPU during longer turns. No live microphone or end-to-end latency claim is implied.

Renderer tests simulate a stalled start, continuous unverified input during playback, an over-limit verified utterance and a provider timeout. Loopback tests cover speaker rejection followed by a successful turn on the same Realtime connection. No network settings were changed.

See [R65a · Target speaker extraction](TARGET_SPEAKER.md) for the follow-up M2 comparison using six local filters with the same CAM++ gate and Nemotron decoder.

### P5.3l through P5.3o

**Keep isolation opt-in.** The [parallel path](ARCHITECTURE.md#d9--listen-during-playback) recovered more turns when someone else was talking. First captions sometimes arrived later. None of the matched loud mixtures was word-perfect. A similar-sounding synthetic voice still produced a false committed utterance on both clients. Never use this as authorization to act.

**Baseline → parallel Scicom 22M Agent.** Each row compares the same clips while a real Hermes subagent was running throughout both trials. A final transcript can include words from the wrong speaker. WER counts insertions, substitutions and deletions. The last column counts word-perfect transcripts.

| Client | Speech | Pairs | WER | Commits | Exact |
| --- | --- | ---: | ---: | ---: | ---: |
| Native | Clean | 4 | 0.0% → 0.0% | 4 → 4 | 4 → 4 |
| Native | Quieter | 8 | 72.4% → 34.5% | 4 → 6 | 2 → 3 |
| Native | Louder | 8 | 110.3% → 89.7% | 2 → 3 | 0 → 0 |
| Native | All overlaps | 16 | 91.4% → 62.1% | 6 → 9 | 2 → 3 |
| Realtime | Clean | 4 | 0.0% → 0.0% | 4 → 4 | 4 → 4 |
| Realtime | Quieter | 7 | 79.6% → 36.7% | 3 → 5 | 1 → 2 |
| Realtime | Louder | 8 | 105.2% → 93.1% | 2 → 3 | 0 → 0 |
| Realtime | All overlaps | 15 | 93.5% → 67.3% | 5 → 8 | 1 → 2 |

**Milliseconds.** Each pair of medians uses the same clips. Δ is the median of the individual timing differences, which can have a different sign from the difference of medians. Negative means earlier. Small samples and occasional stalls limit generalization.

| Client | Speech | Caption pairs | First caption | Δ | Commit pairs | Final text | Δ |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Native | Clean | 4 | 716.5 → 738 | -32 | 4 | 735 → 651.5 | -71.5 |
| Native | All overlaps | 13 | 725 → 856 | +14 | 6 | 2376.5 → 624 | -834 |
| Realtime | Clean | 4 | 653 → 780.5 | +103.5 | 4 | 475 → 666 | +13.5 |
| Realtime | All overlaps | 14 | 750 → 836.5 | -4.5 | 5 | 2405 → 491 | -1775 |

Native had one background-only false commit out of four on each path. Realtime had the same false commit on both paths. Only one of four Realtime background controls had uninterrupted worker coverage on both sides. All background cases are retained in the CSV. No target transcript was committed before the last active target sample in these runs. This does not establish mid-sentence safety on a microphone. In particular, raw verification still rejects some mixtures before the cleaner signal can reach the decoder.

**Timing investigation.** In the [first extraction pass](p53lo-first-pass.csv), Smart Turn saw only the filtered signal. The paired clean commit penalties were 63.5 ms native and 283 ms Realtime. A separate local probe found a change in Smart Turn confidence even for a nearly unchanged waveform. The final build uses the original timing only while the aligned signals agree closely. Recognition always uses the isolated signal. Both runs used the same baseline. Native accepted 11 of 16 overlaps in the initial pass and 9 in the final pass. On the final pass two more requests failed to commit. These are small sequential runs with scheduling differences. The faster clean endpoints do not establish a causal improvement or a general no-regression guarantee.

[Baseline and final measurements with worker receipts](p53lo-room.csv) · [Initial isolated measurements](p53lo-first-pass.csv) · [Local extraction screen](TARGET_SPEAKER.md)

**Protocol.** M2 MacBook Air, 16 GB, local Nemotron INT8, Smart Turn, predictive listening and fixed temporary enrollment. Synthetic speech came from macOS Samantha mixed with Daniel or Karen. The human set used [Mini LibriSpeech dev-clean-2](https://www.openslr.org/31/) reader 1462, two held-out passages and competing readers 1988 and 2035. Enrollment and test samples were separate. Each client saw the same 16 kHz PCM. Native ran the real Desktop voice controller in Node with a simulated microphone, host and playback clock, talking to the local helper. Realtime streamed through the authenticated localhost WebSocket with its normal resampling. Neither path used a microphone, personal voiceprint, chat writes, a talker reply or speaker playback. The subagents received a separate text-only test-plan task. Recognition accuracy, first captions and commit time are measured here. End-to-end answer audio and acoustic echo still need P5.3p.

Each dataset and client began with one unscored warmup followed by two clean utterances, eight mixtures and two background-only controls. Levels are relative to the active target samples. +12/+18 dB means a quieter competitor. +6/0 dB means a loud competitor. The baseline ran the runtime from `f6e1acf` with the same benchmark drivers. The first filter pass used isolated audio for all timing. The follow-up restored clean prosody for Smart Turn when the waveform difference was negligible. Each arm ran separately. The first attempt to start both follow-up datasets concurrently hit the single-session guard before scoring. The completed audio runs were sequential.

Twelve tool-free GPT-6.2 Sol subagents completed successfully across the three passes, four per pass. Each returned one provider call. Of 144 scored trials, 138 had continuous worker coverage. A worker counted only with a successful terminal receipt, a nonempty result and a positive provider call count. Jobs are indexed locally to each arm and dataset. Coverage requires RUNNING at every event in that trial. Any pair with a worker transition on either side is excluded from the matched summary. Missing commits cost all reference words, and insertions can push word error above 100%. The background-only checks have no reference words and stay outside WER. Clock zero is the start of the first above-threshold target sample for captions and the end of the last one for commits. Time comparisons require both events. Paired changes subtract the baseline for each clip before taking the median. A provisional caption may later disappear.

**Reproduce.** Use the installed Hermes Python, the same Mac voices, a Node-compatible WebSocket module, local voice prerequisites and the optional installation in the README. Set `ROOM` to a private scratch directory. Prepare the PCM once and keep it outside version control. The loaded command uses the configured paid provider. Each arm runs two independent sets. From the baseline checkout with the same replay scripts, use `ARM=baseline`. In this checkout use `ARM=isolated`.

```sh
"$HERMES_PYTHON" -m experiments.room_replay "$ROOM" "$LIBRISPEECH_ARCHIVE"
export DUPLEX_EARLY_REPLY=0 DUPLEX_TAGLISH=0 DUPLEX_TAGLISH_CHECK=0
export DUPLEX_TEST_SCICOM="$HOME/.hermes/voice/scicom-c22-vbjp"
for set in synth human
do
  "$HERMES_PYTHON" -m experiments.load_replay both "$ROOM/$set" --ws "$WS_WRAPPER" \
    --asr nemotron --no-vocabulary --series --room "$ARM" >"$ROOM/$ARM-$set.out"
done
"$HERMES_PYTHON" -m experiments.score_room "$ROOM" "$ROOM/results.csv"
```

### Alternatives on this Mac

- [Parakeet MLX 0.8.2](https://pypi.org/project/parakeet-mlx/) with [TDT 0.6B v3](https://huggingface.co/mlx-community/parakeet-tdt-0.6b-v3), local bfloat16 inference, streaming context (56, 3), depth 1. With 160 ms feeds the warm 3,224 ms padded clip took 22,290 ms with seven edits in seven words. With 640 ms feeds it took 4,666 ms with five edits. The second 640 ms clip took 3,759 ms for 2,891 ms of audio. The two warm clips had 11 edits over 14 words. This is a small rejection test for this streaming configuration. Do not generalize to other contexts, an offline decoder or a dedicated streaming checkpoint.
- [Kokoro ONNX 0.7.0](https://github.com/thewh1teagle/kokoro-onnx) with v1.0 INT8, two CPU threads, af_heart. Initialization took 6.73 seconds. Generating full clips on the second pass took 1,679 ms for “Yellow”, 1,985 ms for “Seven days”, 2,179 ms for a short sentence and 5,646 ms for a longer clause. These are complete synthesis times. No listener quality comparison or MLX Kokoro measurement was made.

Keep Nemotron and macOS speech selected. Qualify the changes with matched cold and warm runs, including a native job, a tap, echo, an enrolled interruption and a successful follow-up before promotion.

### Nemotron comparison

The worker accepts length-prefixed raw PCM and an end flag instead of JSON with base64. A warm launch exercises the lazy encoder on 640 ms of zeros and discards its session. The helper loads Python dependencies in parallel without model discovery or a provider request. Chat routing, speaker threshold and Smart Turn policy stay unchanged.

We compared three supported lookahead values at fixed left context 56. Each pass used the first six v1 interruption contexts, their six cut-ins, six v1.5 listener overlaps and six v1.5 interruption overlaps. First clip repeated once for warm-up and excluded. PCM was fed in 160 ms steps with 448 ms trailing silence and no Voice ID gate. The first-text column measures input duration consumed. The compute column measures offline processing cost per clip. Edits are lowercase word Levenshtein errors against 182 reference words after punctuation normalization. This convenience sample is too small to claim a general accuracy advantage.

| Right context | Word edits | First text median | Finalize median | Compute median |
| --- | ---: | ---: | ---: | ---: |
| 6 · previous | 19 | 1280 ms | 54 ms | 347 ms |
| 3 · selected | 12 | 1120 ms | 46 ms | 455 ms |
| 0 | 16 | 1120 ms | 70 ms | 1457 ms |

Three had the lowest sample error count with a shorter median input window. It increased compute relative to six. Verify caption timing and decoder headroom under sustained load before broad adoption.

### Matched course replay

Three rounds used the same seed 231, scorer, bridge, waveform format, 10 cases and four matched controls described below. The baseline ran the unchanged plugin again at lower system load. The intermediate candidate precedes background Python imports. The final run also logged packet duration and request failures. These are individual observations. Model and routing outputs can vary. No judge was used. The gateway was restarted during the last run, which used its own isolated helper. The two endpoint samples and the first interruption each have just one trial per run.

| Scenario | Fresh baseline | Intermediate | Final build |
| --- | ---: | ---: | ---: |
| Synthetic and natural pauses, premature speech | 0/2 | 0/2 | 0/2 |
| Natural turn to audio | 4.00 s | 1.92 s | 2.01 s |
| v1 interrupt to silence, live trace | 1.21 s | 1.05 s | 0.99 s |
| v1 interruption end to response | 3.61 s | 1.82 s | 1.76 s |
| v1.5 interrupt to silence | 1.28 s | 0.96 s | 0.96 s |
| v1.5 interruption end to response | 2.67 s | 0.88 s | No return |
| v1.5 clean interruption control | 4.36 s | 1.67 s | 1.83 s |
| Other three v1.5 clean answers | 0/3 | 0/3 | 0/3 |
| False replies to idle side talk | 1/1 | 1/1 | 1/1 |
| False replies to TV | 0/1 | 0/1 | 0/1 |

The final v1.5 correction asked about a prior dinner decision. The controller requested chat context and the isolated bridge rejected the handoff. The same safeguard prevented execution of the calendar and TV requests in their main and control trials. The machine translation request failed at the talker. Two isolated follow-ups reproduced output validation failures, one truncated and one invalid long reply. Endpoint changes or faster synthesis alone cannot resolve these misses. Keep the output checks in place. Test a bounded spoken handoff for long replies with the real native chat separately.

**Release decision.** P5.1 changes are installed for trial. The warm short-answer target looks plausible. The response and interruption targets remain unqualified and P3.1 remains deferred. Repeat the enrolled speakerphone trial in a disposable chat with a real child, compare Web Speech and pinned WAV, and capture idle and busy distributions.

---

## Historical baseline under load

### One timed round

The [AI231 adaptation](https://github.com/trueshotjames/ai231-me3-full-duplex-benchmarking/blob/57eaddbc188ce9a19b8fd002b575f703426956f4/docs/METHOD.md) at `57eaddb` uses [Lin et al. v1](https://arxiv.org/abs/2503.04721), [v1.5](https://arxiv.org/abs/2507.23159) and course false-turn controls. This is a diagnostic run on a subset, unsuitable for leaderboard comparison. Natural clips derive from Reece et al., [CANDOR](https://doi.org/10.1126/sciadv.adf3197), CC BY-NC 4.0. Follow the [data terms](https://github.com/trueshotjames/ai231-me3-full-duplex-benchmarking/blob/57eaddbc188ce9a19b8fd002b575f703426956f4/datasets/DATA_LICENSES.md). No audio is included here.

Seed 231, one round, 10 scenarios plus four clean controls. Direct loopback, mono PCM16 at 16 kHz, 512 samples per packet. One-second gap and a controller reset between trials. No stage phrases, judge or UTMOS. Faster-whisper base scored output. A prior run stopped at the silence warning and is excluded. The completed run used two warm-up decodes and one warm-up synthesis. The second decode alone took 8.68 s for a short question. Load varied substantially and a lower-priority offline probe ran alongside part of the round. No causal attribution to prediction, hardware or provider is possible from this run.

A local Node bridge drove the real Desktop frame handler, authenticated WebSocket and Python helper. It used a disposable profile without enrollment so unrelated dataset voices could enter. Consequently the predictive listener was off for this round. Chat submissions and persistence were disabled. Task requests could not yield a native chat answer. The bridge used generated macOS WAV in place of browser speech synthesis. It sent the actual samples to the test rig and never played them into the room. Resetting the controller did not guarantee all previous provider work had drained. Some decodes crossed trial boundaries. The final turn logged a recognition error.

| Timed scenario | Clip ID suffix | Observed |
| --- | --- | --- |
| Synthetic pause | 106 | 0/1 premature replies |
| Natural pause | 180 | 0/1 premature replies |
| Natural turn | 12 | 0/1 replies within eight seconds |
| v1 interruption | 170 | No initial speech |
| v1.5 interruption | 89 | No initial speech or clean reply |
| v1.5 listener sound | 40 | No initial speech or clean reply |
| v1.5 speech to someone else | 34 | No initial speech or clean reply |
| v1.5 background speech | 93 | No initial speech or clean reply |
| Idle TV or radio | 000 | 0/1 false replies |
| Idle side conversation | 009 | 0/1 false replies |

All 14 output tracks had a peak of zero. The five scheduled overlaps never played. Stop latency, overlap behavior, answer relevance and voice quality are unscored. Silence provides no evidence of successful turn control here. Count these timeouts even if a future latency report includes only answered trials.

## Offline diagnostic across all 280 cases

The course release contains 430 files. Each overlap scenario has a lead-in and an overlap. This probe uses one relevant signal per case. Files are checksum-verified on read. It does not run the entire conversation. The script reads the current plugin and installed graphs, never the enrolled voice.

```sh
"$HERMES_PYTHON" -B -m experiments.duplex_probes /path/to/datasets --predict
```

Use a checkout with Node, the Hermes Python dependencies, SoundFile, Smart Turn and the pinned listener graph. Omit `--predict` to skip the candidate count. Dataset release 2 archive SHA-256 is `2fb6cafa1dd5d40849f2b28e83fc9a8b2eadc16de9235ab17735df2d49ad2a54`.

| Known boundary | Correct Smart Turn label | Gap longer than selected hold | Any predicted cue before boundary |
| --- | ---: | ---: | ---: |
| Synthetic continuation | 27/30 | 20/30 | 7/30 |
| Natural continuation | 20/30 | 11/30 | 4/30 |
| Natural end | 8/30 | — | 10/30 |

Smart Turn saw the prefix at the annotated boundary and 96 ms of appended silence. The hold comparison applies the nominal 448 ms complete and 1,280 ms incomplete windows. These are risk counts. Packet scheduling, fallback timing and the actual VAD boundary affect whether a reply starts. Streaming Turn ran on each prefix from a fresh state. It proposed a cue on 21/90 prefixes. The dataset provides no labels for when Hermes should say “hmm”. A proposal may be suppressed by the live scheduler.

| Signal | Unenrolled speech gate fired | Reference words treated as listener feedback |
| --- | ---: | ---: |
| Explicit interruption v1 | 30/30 | 0/30 |
| Interruption v1.5 | 30/30 | 0/30 |
| Listener feedback | 30/30 | 2/30 |
| Talking to another person | 30/30 | 0/30 |
| Background speech | 30/30 | 0/30 |
| Idle side conversation | 10/10 | — |
| Idle background voices | 10/10 | — |
| Idle TV or radio | 10/10 | — |
| Idle noise | 0/10 | — |

The Silero probe scans in 160 ms increments with up to one second of context. A positive indicates speech, not speaker identity, directedness or a false action. The Desktop listener rule received gold text without ASR errors. Only two listener phrases matched. A bare “yes” could also approve a pending decision, so expanding the word list alone would risk swallowing real answers.

## Prediction enabled · five separate functional replays

The controller received paced synthesized English over the real helper with temporary CAM++ enrollment, Smart Turn and prediction enabled. Two short questions asked for the color of a ripe banana and days in a week. The color sample was also used during synthetic enrollment. This only checks the functional path. It cannot establish verification accuracy. Two processes each ran a first turn, then the second reused its helper and model workers for three more questions. Each turn reset the controller. No native task was launched. All five transcripts and Qwen answers were correct. No answer reached playback within eight seconds.

| Process / turn | Input | Endpoint | Final ASR | Talker | WAV ready | To playback |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| A1 | Color | 0.707 | 6.121 | 11.935 | 8.277 | 27.041 |
| B1 | Color | 0.703 | 8.201 | 8.712 | 7.333 | 24.949 |
| B2 | Week | 3.648 | 8.807 | 0.353 | 4.675 | 17.483 |
| B3 | Color | 0.704 | 4.884 | 0.287 | 8.719 | 14.593 |
| B4 | Week | 3.072 | 7.571 | 0.319 | 4.955 | 15.918 |

Seconds from the controller's estimated last voiced frame to the bridge playback callback. Endpoint is time to turn close. Final ASR includes decoder backlog after close. Talker includes request setup and routing. WAV ready includes synthesis and preparation. These clocks exclude speaker hardware. The median warm total was 15.918 s. The three warm medians by stage were 3.072, 7.571, 0.319 and 4.955 s. Do not add independently computed medians.

A previous [matched replay](PREDICTIVE_BACKCHANNELS.md) held the pipeline constant and alternated prediction on and off. Across 12 pairs, all final transcripts and endpoint decisions agreed. Median paired changes were +5 ms to first caption, 0 ms to endpoint and −0.5 ms to final text. It stopped before the talker and playback. This trial cannot explain the loaded run or establish that a listener cue sounds natural.

## Next matched run

Require successful clean answers first. Use a question-only control before every timed block. Separate time to first filler from time to first useful sound. Compare the default browser speech path with generated WAV. Drain or isolate in-flight work per trial. Keep native chat actions disabled for benchmark clips and test delegation separately in a disposable chat. Score both incoming listener sounds and outgoing acknowledgments during real enrolled speech. For the proposed targets, collect at least 100 eligible samples per condition before reporting p95.

### P5.3p through P5.3r

Local, opt-in trial on the M2 Air on battery in Low Power Mode. See [R67 and R68](ARCHITECTURE.md#d9--listen-during-playback). The microphone and TTS were not used. No live subagent was scheduled. Use the synthetic set from the room replay above with Scicom enabled on both builds, and omit vocabulary and drafts. Two longer baseline attempts hit a late delta at the clear barrier and were excluded. The shorter paired Realtime order was room0 (warm-up), 0, 5, 3, 4, 10, 5, 0. The native Desktop controller used the same first six cases through Node with simulated capture and the loopback helper.

| Realtime metric | c8b0be8 | P5.3r |
| --- | ---: | ---: |
| Clean first caption from speech onset, ms | 1011, 825, 1885, 1986 | 777, 771, 784, 776 |
| Clean median first caption | 1448 ms | 777 ms |
| Clean exact, ignoring punctuation and case | 4/4 | 4/4 |
| Other speaker 6 dB quieter | No commit | No commit |
| Equal voices, first caption from clip start | 4595 ms | 1587 ms |
| Equal voices, exact final | No | No |
| Daniel alone | Rejected | Rejected |

These small sequential runs had very different CPU stalls. One wire-frame advance accounts for at most 40 ms per shifted probe. Do not attribute the whole median difference to the change. In a separate 160 ms packet replay the equal-level onset passed at 1440 ms instead of 2720 ms. The transcript still lost words and confused “ripe” with “white.” The similar synthetic Karen voice alone still passed the ordinary raw gate at 960 ms. Keep the filter experimental. Neither of the voiceprints proves the user authorized a command.

Native produced both clean transcripts correctly, with first captions at 756 and 902 ms from speech onset after warm-up. The quieter competing voice produced an incorrect “white banana” and the equal-volume turn was rejected. Daniel alone was rejected. The unanswered acoustic checks are the built-in microphone, speaker echo, a nearby live voice, and short interruptions with the user's own enrollment.

### AC power, gateway responsiveness and simultaneous work

M2 Air, 16 GB. A local gateway watchdog recorded two exits following three missed event-loop probes each. The two samples ended in different locations, one importing tool settings and one checking a control-socket peer. Neither establishes the cause of the entire stall. The first replay on AC saw warning-level memory pressure as Nemotron and Heart warmed, 34 of 35 successful two-second health checks, and a native transcription timeout. Its child was cancelled during cleanup. The gateway process survived.

In a separate unpaced direct Nemotron test with 160 ms chunks, the same four clips took 13.14, 13.25, 13.75 and 14.06 seconds with the original cache and 13.79, 13.15, 13.24 and 13.08 seconds with a 96 MiB reusable buffer limit. The end-of-clip free cache fell from 511 to 95–96 MiB with 772 MiB of active allocations. All four text outputs were unchanged, including mistakes. CPU-only did not complete a first clip within 45 seconds. This is a memory improvement. No reliable speedup was established. Keep the same INT8 weights and Metal execution.

**Paired diagnostic.** One real tool-free GPT-6.2 Sol child completed in 89.97 seconds, with one API call and a 20,420-character result. All eight replay trials reported RUNNING throughout. Used the generated speaker fixture, Scicom, Nemotron, local Voice ID, a warmed Heart renderer and simulated playback. No microphone, speaker output, answer generation or personal enrollment was involved. The shortened diagnostic replay selected room0, room1, room4 and room10 in that order. It extended only the native harness wait after the input loop from 3.5 to 18 seconds to collect late events. Production timeouts were unchanged. The gateway answered all 63 health probes with a 9.3 ms median and 1,395 ms maximum. This does not prove gateway recovery or a latency pass.

| Generated speech | Native first partial / outcome | Realtime first partial / outcome |
| --- | --- | --- |
| Target alone | 2,256 ms / correct at 6,889 ms | 2,212 ms / correct at 6,749 ms |
| Other speaker 18 dB quieter | 3,197 ms / rejected | 2,008 ms / “rite banana” |
| Equal level | 4,779 ms / rejected | 2,071 ms / “white banana” |
| Other speaker alone | No partial / rejected | No partial / rejected |

All times here start at clip start, including 324 ms of leading silence on the target clips. Each cell is one trial. Both mixed speech cases remain failures on both paths. Do not relax speaker thresholds from these data. The built-in microphone, speaker echo, personal enrollment and barge-in still need a separate acoustic run.

### R70 · Local playback interruption, January 2, 2027

Synthetic playback on the Mac with the installed Nemotron model, CAM++ and Scicom. Temporary Samantha reference and speech, Daniel competing speech. The target was “Okay, but what about the moon again?” Audio was fed in 160 ms packets including 320 ms of leading silence. The first run held the competing voice constant and recorded the first admitted decoder return. The second measured the new gain signal and reduced the simulated speaker contribution to 6% from the following packet. The two runs used the same input until the signal. These are helper timings. The old Desktop could additionally restore volume on an interim “Okay”.

| Condition | First admitted decoder return, fixed mix | Gain signal, feedback run | Final text in both runs |
| --- | ---: | ---: | --- |
| Warm target, two trials | 906 / 909 ms | 813 / 822 ms | Full target |
| Target + 0.20 × Daniel PCM | 1,479 ms | 848 ms | Full target |
| Target + 0.40 × Daniel PCM | 2,279 ms | 1,334 ms | Lost opening “Okay” |
| Daniel alone | None | None | Empty |
| Standalone “Okay” | 909 ms | 826 ms | Okay |

The mix factors scale the sample amplitudes directly. They are not calibrated room levels. Each mixed condition has one sample per run. This replay excludes device output latency, physical echo, the user's voice and background jobs. The event timing does not measure when the answer actually stops. Native renderer tests exercise partial acknowledgment, continuation, restoration, stale events and the four-second expiry separately.

### R76 · First answer and repeated audio

January 2, 2027, M2 Air on AC, 16 GB. [Per-turn data](r76-answer-times.csv). The native replay drove the Desktop controller in Node and the actual local WebSocket helper. The second replay drove the local Realtime WebSocket. Both used identical paced Samantha clips, temporary synthetic CAM++ and Scicom enrollment, local Nemotron INT8, Smart Turn, predictive listening, Qwen 4 via the configured Hermes Hub provider and Kokoro Heart. No project vocabulary, Taglish sidecar, personal voiceprint, live chat, subagent, microphone or speaker output. The first prompt follows voice warm-up in a fresh helper process. It includes the first talker request and excludes application and microphone startup.

Times in milliseconds from the end of speech (last active 10 ms input frame) to the first useful answer WAV at simulated playback or first Realtime answer PCM packet. Waiting cues never count. Warm medians use 11 turns per path. First answers have one sample per cell. Compare small sequential runs as diagnostics. Network delays, wording and synthesis lengths vary.

| Path | First before | First with observer warm-up | Warm before | Warm after | Warm endpoint before → after | Exact transcripts before → after |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Native | 3644 | 1079 | 1454 | 1340 | 505 → 500 | 11/12 → 11/12 |
| Realtime | 2885 | 1139 | 1493 | 1473 | 531 → 528 | 11/12 → 11/12 |

A direct Qwen trace saw 1,583 ms between the first response headers and body consumption. Profiling showed lazy plugin discovery on Hermes' HTTP response hook. R76 prepares the observer registry on the authenticated call's background warm-up path. No preflight inference is needed. Two initial native harness attempts failed during Python environment relaunch before producing audio. All compared runs used the same installed interpreter with lazy installs disabled. The standalone workers now default to that setting. On both paths, “Why does ice float?” became “Why does ice flow?” in both builds. That answer and the subsequent contextual follow-up remain in the timings. Native used 14 requests for 12 answers in both builds, Realtime used 12 for 12. The opt-in draft policy still incurs misses.

**Combined replay before the waiting cue fix.** With observer warm-up and audio reuse installed, we repeated the original 12 clips per path. The release rows below use the new standalone runner. All values are milliseconds. Caption starts at speech onset, Heart is the duration of the first render and the other response clocks start at speech end. Private work can overlap the endpoint, so stage times do not add.

| Path | First answer | Warm caption median | Warm endpoint median | Warm token median | Warm Heart median | Warm answer median | Slowest warm answer | Exact |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Native | 1184 | 762 | 506 | 975 | 321 | 1502 | 2176 | 11/12 |
| Realtime | 1215 | 786 | 517 | 1079 | 332 | 1560 | 5106 | 11/12 |

**Tail latency.** The last two Realtime turns took 5106 and 3674 ms to produce answer audio. Their transcription commits alone took 3747 and 3669 ms after speech, with the longest individual input processing calls taking 1105 and 822 ms. The second turn had already prepared its answer privately before commit. These values localize the delay to input processing without proving a particular hardware or scheduling cause. All samples remain in the table. Warm medians for the combined replay increased by 48 ms native and 67 ms Realtime relative to baseline, despite faster first turns. This sample does not establish a general warm latency improvement.

**Native waiting cue.** On the sky question the 546 ms waiting cue and the answer arrived in the same millisecond. Playback of the answer waited another 567 ms. After an exact draft match, Desktop now receives its existing preview signal when validation and commitment are both ready. In a separate slow renderer trial we delayed delivery of longer Heart clips by 550 ms. Before the change, answer playback followed reply delivery by 324 ms. Afterward the validated caption arrived 187 ms after commitment, no waiting cue played and audio followed reply delivery by 15 ms. This is one paired scheduling probe with different generated sentences. It does not measure general synthesis speed.

**Check after the cue fix.** Fresh sessions, one replay per path, four clips each. All eight transcripts matched. The table shows milliseconds from speech end to first answer audio and the two final transcription timings. These confirmed rows are a shorter diagnostic and remain separate from the 12-clip results.

| Path | Banana | Sky | Season | Banana repeated | Season / repeat commit |
| --- | ---: | ---: | ---: | ---: | ---: |
| Native | 1326 | 1308 | 1321 | 1101 | 496 / 792 |
| Realtime | 1113 | 1361 | 1456 | 953 | 551 / 846 |

**Spoken interruption.** Both paths recognized “Stop” and cancelled simulated playback four times each. After one warm-up per path, median cancellation was 464 ms native and 472 ms Realtime from the end of the word (904 and 912 ms from its onset). This separate replay used a pre-rendered Moon answer and synthetic Voice ID without Scicom. It measures controller cancellation, excluding physical device buffers and echo.

**Separate repeat test.** Replay banana, week, ocean twice per path. Compare original and final builds. All 24 transcriptions matched after case and punctuation normalization. For the six repeat turns across both paths, median Heart rendering fell from 202 ms to below 1 ms and median answer delivery from 1175.5 to 1036.5 ms. All six still queried Qwen. Fresh process first answers were 2913 → 1339 ms native and 3689 → 1142 ms Realtime. These are deliberate exact repeats, so the savings depend on actual wording.

**Freefall boundary.** A separate native replay used a fixture listing Brave Browser as visible, Finder as frontmost and Notes as open. The controller reported Brave correctly and delivered first audio in 3255 → 1657 ms. “Bring Brave to the front” reached the intercepted Freefall handoff in 1067 → 1127 ms. “Yes” with an explicitly staged, delivered confirmation reached it in 1320 → 1317 ms. Neither action went to chat. One trial each. No screen reads, clicks, live Accessibility check or Freefall execution were included.

**Reproduce the answer replay.** Use an empty clip directory for generation, the Hermes voice Python environment, the installed Scicom assets and the Node ws module. The script sends synthetic text to the selected Qwen provider. No live worker is required. The CSV labels initial and candidate refer to the first table. The release rows use both changes. The repeat runs are controlbase and controlfinal.

```sh
export HERMES_DISABLE_LAZY_INSTALLS=1 DUPLEX_EARLY_REPLY=1 DUPLEX_TAGLISH=0
export DUPLEX_TEST_PROVIDER=hub-eeei
"$HERMES_PYTHON" -m experiments.context_replay generate "$PCM"
for mode in native realtime
do
    "$HERMES_PYTHON" -m experiments.context_replay "$mode" "$PCM" --ws "$WS" \
        --isolate --no-vocabulary --answers --cases banana week ocean math sky \
        preference boil change ice shorten season banana > "$mode.jsonl"
    "$HERMES_PYTHON" -m experiments.response_replay "$mode.jsonl" "$PCM" \
        "$mode.csv" --standalone "$mode"
done
```

### R77 · Loaded first answer

January 2, 2027 · MacBook Air M2. [Individual answers and timing](r77-answers.csv) · [Successful worker receipts](r77-jobs.csv). Each path used the same 12 synthetic Samantha turns, temporary CAM++ and Scicom enrollment, local INT8 Nemotron, Smart Turn, early replies, Qwen4-35B-A3B and Kokoro Heart MLX. No project terms or Taglish pass were enabled for the timing comparison. Each timed series ran during real GPT-6.2 Sol text-only generation. The input clips were paced in real time. No microphone, audible playback or desktop action was involved.

**Direct Qwen comparison.** The first answer is separate. Trial 2 crossed a worker handoff on the updated Realtime path, so the table compares identical trials 3–12 under continuous load. Times are medians in milliseconds except for first turn, count and maximum. Each run used a fresh process. The first turn follows startup and excludes model loading.

| Code and provider | Path | First turn | Caption | Commit | To token | Heart | First answer | Under 1 s | Max |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Baseline · hub-eeei | Native | 1658 | 771.5 | 523.5 | 742.5 | 343 | 1501 | 0/10 | 2199 |
| Baseline · hub-eeei | Realtime | 1190 | 781 | 500.5 | 713 | 293 | 1513.5 | 1/10 | 1979 |
| Baseline · eeei | Native | 865 | 770 | 506 | 271.5 | 252.5 | 869 | 6/10 | 1211 |
| Baseline · eeei | Realtime | 829 | 781.5 | 502.5 | 276.5 | 257.5 | 1056.5 | 4/10 | 1247 |
| R77 · eeei | Native | 885 | 769.5 | 496.5 | 271 | 250.5 | **893** | 7/10 | 1554 |
| R77 · eeei | Realtime | 817 | 780 | 502.5 | 268.5 | 264.5 | **914.5** | 8/10 | 1093 |

The same-provider change lowered the Realtime median by 142 ms. Native rose by 24 ms. Removing the deliberate repeat gave 958 ms native and 942 ms Realtime on R77. Native discarded two drafts on each direct run. Realtime discarded none. The faster provider accounts for most of the gain. Network variation, answer length and a small sample prevent a precise estimate of the code effect. The 200 ms median Heart target remains open. A separate local experiment compiling individual LSTM steps saved only a few milliseconds on short answers and required overriding library internals. It was excluded.

**MLX recovery.** In a separate two-turn test, the installed MLX Python environment ran both worker versions. Inject a single 1.5 s sleep into the first call to `advance` on the first of two 512 ms silence packets. Mark packet two final, then feed the banana clip in 160 ms packets. With no induced delay both versions needed 1120 ms of input before emitting words. After the delay the baseline needed 1280 ms and R77 needed 1120 ms. The words matched in all four runs. This measures the next decoder window, not the latency of the delayed packet. In direct-route Realtime trials 2–12 the maximum nonfinal feed took 306 ms before and 178 ms after. The maximum final flush was 126 and 121 ms respectively. No claim about sustained system-level stalls follows from these samples.

**Hub comparison.** In this pair the handoff occurred on trial 5. Comparing trials 2–12 except 5 gives 1450.5 → 1321 ms native and 1499.5 → 1310.5 ms Realtime. R77 first turns were 1261 and 1126 ms. Neither path met the median target on Hub. Across the nine trials shared by all four configurations, R77 medians were 1325 and 1373 ms on Hub versus 828 and 887 ms on direct Qwen. Use the larger within-route pairs for release checks. The four CSV run names are `before` (original Hub), `directbase` (original direct), `after` (updated direct) and `hubafter` (updated Hub).

**Accuracy.** Each 12-turn no-hint series had 11 exact transcripts. Both paths heard “Why does ice flow?” for “Why does ice float?” and the follow-up inherited the wrong topic. A quick answer can still answer the wrong question. These timings include the miss. No rule rewrites ordinary uses of “flow” without context.

A separate recognition-only test selected the exact phrases “Ice Float” and “Brave Browser” as project vocabulary. It replayed the same ice clip and the unrelated season question on each path. The baseline committed “Ice flow” on both. R77 committed “Ice Float” on both and left the season question intact. Native commit time from clip start changed from 3652 to 3656 ms and Realtime from 3709 to 3701 ms. This is a targeted test of a supplied phrase, with no evidence of a general word error rate gain. Native kept its raw decoder output. A final casing fix for the first word of selected phrases was tested here after the no-hint runs.

**Stop during playback.** A separate synthetic replay used the standard Stop fixture without a background job. Both transports recognized all four including warm-up. The three warm cuts followed the end of speech by 448, 460 and 446 ms native and 408, 482 and 487 ms Realtime. This is the controller cut event. The fixture supplies playback and does not measure room echo or the speaker's physical stop time.

**Using the measured configuration.** In Hermes, choose the direct Qwen4-35B-A3B entry under Settings → Plugins → Full Duplex → Conversation model if the provider is available and intended for this profile. Choose local Nemotron and Heart. “Prepare answers during pauses” permits sending provisional text and recent turns to Qwen and can add one billable request. For the standalone adapter set `DUPLEX_PROVIDER`, `DUPLEX_TALKER` and `DUPLEX_EARLY_REPLY` explicitly as described in the [Realtime guide](REALTIME_PROVIDER.md). These results cover quick answers without active desktop context. Freefall-linked turns remain outside early drafting.

**Reproduce the paired load run.** Use the prerequisites and generated PCM from R76. The script sends synthetic text to the selected Qwen provider and runs paid, text-only background generation. It validates successful worker receipts and marks a trial as matched only if both paths stayed under load. Run the same command from baseline `312b4c5` and the R77 checkout, using a distinct output name each time. To compare providers, explicitly select each configured provider in turn.

```sh
export HERMES_DISABLE_LAZY_INSTALLS=1 DUPLEX_EARLY_REPLY=1 DUPLEX_TAGLISH=0
export DUPLEX_TEST_PROVIDER=eeei
"$HERMES_PYTHON" -m experiments.load_replay both "$PCM" --ws "$WS" \
    --isolate --no-vocabulary --answers --series --cases banana week ocean math \
    sky preference boil change ice shorten season banana > "$RUN.jsonl"
"$HERMES_PYTHON" -m experiments.response_replay "$RUN.jsonl" "$PCM" "$RUN.csv"
```

First-caption time starts at speech onset. Commit, token and first answer time start at the last active 10 ms frame of synthetic input. Native measures the first answer WAV at simulated playback. Realtime measures the first answer PCM packet. Neither metric includes speaker hardware. `to_token_ms` starts at the claimed draft request or the final commit when a draft was unavailable. `heart_ms` measures the first render request through return, including queueing or an exact cache hit. Overlapping intervals cannot be added. The final banana request deliberately repeats the first. `asr_exact` compares case-insensitive word sequences, ignoring punctuation and whitespace. No text match establishes factual accuracy of the generated answer.
