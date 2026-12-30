# Mac duplex benchmark · 31 December 2026

[Scorecard](duplex-bench.html) · [Roadmap](../ROADMAP.md) · [Predictive model](PREDICTIVE_BACKCHANNELS.md) · [Earlier trials](VOICE_TRIALS.md)

Hermes Full Duplex `1282500` on an M2 MacBook Air, 16 GB. The integrated Desktop profile has Voice ID, Nemotron streaming English, Smart Turn v3.2, Streaming Turn v0.7, Qwen4-35B-A3B and macOS speech enabled. Prediction remains opt-in. No Freefall. No microphone capture or room playback in these measurements.

## One timed round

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
