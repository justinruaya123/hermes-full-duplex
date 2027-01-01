# R65a · Extracting one speaker on the M2

This initial comparison placed the filter before CAM++. See [P5.3l–o](DUPLEX_BENCH.md#p53l-through-p53o) for the subsequent parallel implementation and loaded trials.

**Keep the current Voice ID path.** Extraction helps when two people speak at once, but no tested model reliably recovered the target's words at equal volume. The current verifier can tell that the enrolled person is present without separating the voices. A filter must deliver enough of that person's speech for the verifier, recognizer and turn detector to work together.

This is an offline experiment. The live plugin, voice profile, model selection and chat behavior stayed unchanged. See [per-trial measurements](target-speaker-results.csv) and [the replay harness](../experiments/extraction_replay.py).

## Human speech at conversational speed

Two enrolled readers contributed four unseen passages. Each passage ran alone, with one other reader at equal power, and with that other reader 6 dB quieter. Missing transcripts count as deletions. A final can contain the wrong words. The exact column requires every normalized target word, in order, with no insertions.

| Path before CAM++ | Clean errors / 27 words | +6 dB WER | 0 dB WER | Combined errors / 54 words | Overlap finals | Exact overlaps |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| No filter | 0 | 100% | 100% | 54 (100%) | 0/8 | 0/8 |
| 10M agent | 0 | 77.8% | 92.6% | 46 (85.2%) | 2/8 | 0/8 |
| 22M agent C22_vbj | 0 | 70.4% | 88.9% | 43 (79.6%) | 3/8 | 0/8 |
| 22M agent C22_vbjp | 1 | 55.6% | 92.6% | 40 (74.1%) | 4/8 | 1/8 |

The reference produced five provisional captions but no final on these mixtures. All four paths rejected all four human background-only cases. The extra clean error with C22_vbjp was a name spelling. On one +6 dB passage the 10M model turned a negative into an affirmative. Under equal-power interference, even C22_vbjp included the other reader's words. Recognition remains risky for short instructions.

### Clean speech timing under power management

Treat timing as exploratory. Maintenance sleep occurred during the benchmarks. See the independent input-clock check below.

| Path | Median first caption | Median paired change | Slowest paired change | Median front-end cost per 160 ms (p95) | Median last 40 ms cost |
| --- | ---: | ---: | ---: | ---: | ---: |
| No filter | 1,035 ms | — | — | 0.15 ms (0.26) | unsplit |
| 10M agent | 906.5 ms | −59 ms | +332 ms | 22.09 ms (29.93) | 5.74 ms |
| C22_vbj | 1,070 ms | +31.5 ms | +168 ms | 26.44 ms (37.32) | 7.35 ms |
| C22_vbjp | 1,077 ms | +41 ms | +164 ms | 24.48 ms (37.18) | 7.03 ms |

Caption columns use the same four clean clips. Paired changes subtract the baseline for each passage before taking the median or maximum. Cost columns pool all packets in the first sixteen paced cases per path, including the loud mixtures and background-only checks. These are elapsed processing times, including PCM conversion, measured separately from the verifier and decoder.

All three filters triggered a clean endpoint before the last above-threshold sample on one passage. Final decoding completed 23–27 ms before that sample. The last word survived in all three transcripts. On another clean passage they finished 481–486 ms later than the baseline. Clean median endpoint time from the last target sample was 531.5 ms unfiltered, 758 ms for 10M, 760 ms for C22_vbj and 751 ms for C22_vbjp. A small filter cost alone cannot establish latency parity.

### What changed with quieter background speech

In a follow-up the same passages were mixed with the other person 12 or 18 dB quieter than the enrolled speaker. These conditions were added after the louder tests because the baseline produced no final transcript to compare in those tests.

| Path | +12 dB WER | +18 dB WER | Combined errors / 54 words | Finals | Natural endpoints | Exact transcripts |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| No filter | 100% | 63.0% | 44 (81.5%) | 3/8 | 1/8 | 1/8 |
| 10M agent | 18.5% | 3.7% | 6 (11.1%) | 8/8 | 8/8 | 5/8 |
| C22_vbj | 11.1% | 3.7% | 4 (7.4%) | 8/8 | 8/8 | 5/8 |
| C22_vbjp | 11.1% | 3.7% | 4 (7.4%) | 8/8 | 8/8 | 5/8 |

The strongest result is the recovery of complete turns with quieter background speech. All four paths produced provisional captions on all eight trials. All three filters finished early on the same passage at both levels. Only three baseline cases had any final transcript, and two of those needed the forced deadline. Comparing final times on that subset would overstate the benefit.

### Interpreting latency

The Mac ran on battery with the lid closed. The power log showed maintenance sleep and wake events during the paced trials. The reported milliseconds use the process's monotonic clock. They describe this session and cannot establish uninterrupted foreground response times. No power settings were changed.

For an independent check, I replayed the 96 human cases without pacing, preserving packet splits and order within each clip. The input clock counts samples from the target onset to the first provisional caption. It excludes compute time and OS scheduling. An extra 160 ms means the recognizer needed one additional packet of speech before it produced text. Provisionals can disappear, so these comparisons include captions even when the final text was later rejected.

All 96 repeated trials reproduced the same final text, exit reason and early-stop flag. They are repeated measurements of the same passages. The table uses only pairs with a provisional caption on both paths. No loud mixture yielded a paired final.

| Median change in audio needed before first caption | Clean | Quieter overlap | Loud overlap |
| --- | ---: | ---: | ---: |
| 10M agent | −80 ms (4 pairs) | 0 ms (8) | −80 ms (4) |
| C22_vbj | 0 ms (4) | +320 ms (8) | +240 ms (4) |
| C22_vbjp | 0 ms (4) | +80 ms (8) | +160 ms (5) |

With quieter interference, all three ranged from 320 ms earlier to 1,280 ms later over the eight cases. None consistently preserved first-caption speed.

**Where the 1,280 ms went.** On passage 1462-170142-0015 with reader 1988 at +12 dB, a separate gate probe replayed the same PCM through the production onset verifier, stopping at admission. With no filter the verifier admitted at 499 ms of target audio and the first caption arrived at 659 ms. That turn was eventually rejected. With each filter, Silero found enough speech by 499 ms but Voice ID rejected six consecutive windows before accepting at 1,459 ms. The first caption then needed 1,939 ms of audio. Delayed verification accounted for 960 ms, and the remaining 320 ms came after admission. The filtered path produced a final with two word errors. This is a single trace, not an estimate of typical delay.

## Synthetic screening

Each row covers the same four clean prompts, 24 overlap cases and three background-only cases. Per filter there are 29 clean reference words and 174 words across the mixtures. A forced deadline may yield text even if no conversational endpoint was detected.

| Filter | Clean WER | +6 dB WER | 0 dB WER | Combined WER | Finals / 24 | Natural endpoints / 24 | Background finals / 3 | Median packet cost |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| None | 17.2% | 102.3% | 111.5% | 106.9% | 12 | 0 | 1 | 0.07 ms |
| Open VoiceFilter-Lite | 24.1% | 103.4% | 108.0% | 105.7% | 11 | 0 | 1 | 13.58 ms |
| 10M | 17.2% | 64.4% | 97.7% | 81.0% | 19 | 9 | 1 | 14.12 ms |
| 10M agent | 17.2% | 51.7% | 97.7% | 74.7% | 18 | 9 | 1 | 14.23 ms |
| 22M | 20.7% | 66.7% | 93.1% | 79.9% | 18 | 9 | 1 | 20.97 ms |
| C22_vbj | 13.8% | 49.4% | 88.5% | 69.0% | 17 | 13 | 0 | 20.68 ms |
| C22_vbjp | 13.8% | 39.1% | 89.7% | 64.4% | 16 | 12 | 1 | 20.69 ms |

Only C22_vbjp produced an exact overlap transcript, once. Karen alone produced a provisional caption on every path. C22_vbj subsequently discarded it on speaker change. The other paths returned text on a forced flush. No task ran. These are isolated challenges, too few to estimate false-accept rates.

A separate alignment probe cross-correlated the filtered banana question plus Daniel against the clean target. The correlation peak shifted by 160 samples (10 ms) for the Scicom 10M and official 22M models and by 1,040 samples (65 ms) for Open VoiceFilter-Lite. That shift measures waveform alignment. It excludes scheduling, verification, decoding and endpoint decisions.

## Recommendation

Keep extraction experimental. C22_vbjp is the first accuracy candidate to retest with a closer microphone and quieter competing speech. C22_vbj is worth retaining as a comparison for false accepts. Test genuine speaker changes, short interruptions, pauses, far-field speakers and rejected background commands before enabling either. Require matched first captions and endpoints without extra cutoffs, improvements on held-out overlaps and no regression in background-only acceptance.

A live trial would need explicit, temporary enrollment for the extractor. Preserve the existing Voice ID check and keep provisional captions separate from executable commands. Do not automatically enroll the loudest voice. The next experiment should compare Voice ID on the original input with Voice ID on the filtered input while sending only verified, isolated audio to Nemotron. Keep the threshold unchanged and check background-only speech again. Also check whether the turn detector mistakes suppression for a pause. These runs do not isolate the cause of any one missed word or delay.

## What ran

The comparison uses the Hermes Full Duplex checkout at `f6e1acf`, an Apple M2 with 16 GB of memory on battery in Low Power Mode, and ONNX Runtime 1.32.0 on CPU. The optional extractor processes 16 kHz mono audio before the same Silero, CAM++ verification, Smart Turn and local Nemotron INT8 code used by Hermes. The reference path passes the original audio through unchanged. No bypass based on transcript quality, retuned Voice ID threshold, extra language model or remote audio route was used.

These are isolated recognition tests. The harness calls the production streaming engine directly, starts a new extraction stream for each case, and resets or closes the decoder between cases. It does not run Desktop's microphone onset detector, its early split-packet optimization, its four-second unverified rotation, the gateway, a conversation model, speech playback or an agent. It uses the default engine with project hints and optional spelling passes off to isolate the acoustic change. A test deadline flushes remaining hypotheses for scoring only. No output is submitted to chat or tools.

Each path uses three enrollment utterances, a separate CAM++ confirmation, and unseen test speech. Extraction uses the same three utterances in its own encoder. The enrolled template in Hermes cannot substitute for a different model's speaker vector. No user samples or saved profile templates are read. The Scicom models use fixed enrollment with live speaker selection disabled. The default presence gate is enabled on agent models. No model learns from the overlapping clips.

- **Synthetic screening** uses four macOS Samantha prompts, two in English and two mixed English and Filipino. Each has a clean case and six mixtures with Daniel, Moira or Karen. A separate four-second block of each interfering voice tests false accepts. Audio is processed as fast as possible in 160 ms packets, rotating model order per case after warmup. C22_vbjp was tested as a separate follow-up in both initial comparisons. Only computation costs and recognition quality are compared here. Unpaced event estimates are excluded from the published timing comparison.
- **Paced human recordings** use [OpenSLR Mini LibriSpeech dev-clean-2](https://www.openslr.org/31/) by Vassil Panayotov and collaborators, CC BY 4.0. Enrollment, confirmation and test passages use different segments from readers 1272 and 1462. Each target passage appears clean and mixed with a fixed passage from reader 1988 or 2035. Both interfering passages also run alone for each enrollment. The clips are public English audiobook readings, digitally mixed for this experiment. No recordings or speaker vectors are included in the results.
- **Levels and timing** use the clean target samples above 1% of peak as the reference for timing and relative speech power. +6 dB makes the target louder. At 0 dB the two signals have equal power on those target samples. The competing speech continues through the target's release. Each case ends on the Smart Turn decision, a detected speaker change, or a forced flush roughly 1.6 seconds after the last target sample. A forced flush is not a successful natural endpoint.
- **Scoring** uses normalized word edit distance. Every dropped question costs all its reference words. Extra competing words can put word error rate above 100%. A background-only trial has no reference words, so it contributes to the false-accept check only. The measured endpoint interval includes recognition and final decoding. The endpoint interval is relative to the last target sample above threshold. A negative value indicates early completion. The early flag refers to the input boundary before final decoding. Missing captions have no latency sample.
- **Latency experiment** releases 160 ms of PCM to the verifier at a time. In the paced comparison, at 128 ms the extractor can already process 120 ms in whole hops. It finishes the remaining 40 ms after the fifth 32 ms microphone frame. Playback is simulated with a monotonic clock and actual CPU/MLX work. Model load and enrollment are outside the warm timing. This is a scheduling experiment. It does not add a second connection to Desktop or demonstrate a production microphone latency.

## Checkpoints and reproduction

The [Scicom model card](https://huggingface.co/Scicom-intl/voice-isolator-cpu) describes the fixed enrollment option and the agent models’ presence gate. The [Scicom paper](https://arxiv.org/abs/2610.35272) motivates the CPU student models and the separate agent variants. [VoiceFilter-Lite](https://arxiv.org/abs/2009.04323) motivates preserving clean speech when the target is alone. [Open VoiceFilter-Lite](https://pypi.org/project/open-voicefilter-lite/0.2.0/) is an independent implementation. [Nomo pVAD](https://github.com/tuya/nomo-pvad) detects the target speaker's presence but does not produce isolated waveform samples, so it is outside this comparison.

Use a separate benchmark directory and the installed Hermes helper Python. The harness does not auto-download models or packages. Keep benchmark dependencies off the live plugin path.

| Replay name | Files under the model directory | Source |
| --- | --- | --- |
| raw | none | Current verified Nemotron |
| small, agent-small | `10m/int8`, `agent-10m/int8` | [Scicom revision e5799ee](https://huggingface.co/Scicom-intl/voice-isolator-cpu/tree/e5799ee4a33539658cc349a6d1b063694e382e87) |
| regular, agent | `int8`, `agent/int8` | [OpenVoiceOS export a1bb343](https://huggingface.co/OpenVoiceOS-Model-Exports/voiceisolator/tree/a1bb343800a36c91f393ab56bc277c0148203b47) |
| agent-new | `official/agent/int8` | [Scicom revision e5799ee](https://huggingface.co/Scicom-intl/voice-isolator-cpu/tree/e5799ee4a33539658cc349a6d1b063694e382e87/agent/int8) |
| lite | bundled graphs | `open-voicefilter-lite==0.2.0` with its ONNX metadata and librosa dependencies |

Each model directory needs `step.onnx`, `enroll.onnx` and `config.json`. Use [Scicom's onnx_stream.py](https://huggingface.co/Scicom-intl/voice-isolator-cpu/blob/e5799ee4a33539658cc349a6d1b063694e382e87/voice_isolator/onnx_stream.py) at the top level of the model directory. The OpenVoiceOS 22M agent is the C22_vbj export. The Scicom 22M agent is C22_vbjp. Results are specific to these versions.

Run from the repository root with `MODELS`, `BENCH_LIB`, `HERMES_PYTHON` and `SCRATCH` set to the model root, isolated dependency directory, runtime executable and private test directory.

```sh
export PYTHONPATH="$PWD:$MODELS:$BENCH_LIB"
export HF_HUB_OFFLINE=1
"$HERMES_PYTHON" -m experiments.extraction_replay "$SCRATCH/pcm" "$MODELS" \
    --paths raw small agent-small regular agent lite >"$SCRATCH/screen.jsonl"
"$HERMES_PYTHON" -m experiments.extraction_replay "$SCRATCH/dev-clean-2.tar.gz" "$MODELS" \
    --readers --paced --paths raw agent-small agent >"$SCRATCH/human.jsonl"
"$HERMES_PYTHON" -m experiments.extraction_replay "$SCRATCH/dev-clean-2.tar.gz" "$MODELS" \
    --readers --paced --paths agent-new >>"$SCRATCH/human.jsonl"
"$HERMES_PYTHON" -m experiments.extraction_replay "$SCRATCH/pcm" "$MODELS" \
    --paths agent-new >>"$SCRATCH/screen.jsonl"
"$HERMES_PYTHON" -m experiments.extraction_replay "$SCRATCH/dev-clean-2.tar.gz" "$MODELS" \
    --readers --paced --quieter --paths raw agent-small agent agent-new >"$SCRATCH/quieter.jsonl"
"$HERMES_PYTHON" -m experiments.extraction_replay "$SCRATCH/dev-clean-2.tar.gz" "$MODELS" \
    --readers --quieter --paths raw agent-small agent agent-new >"$SCRATCH/input.jsonl"
"$HERMES_PYTHON" -m experiments.extraction_replay "$SCRATCH/dev-clean-2.tar.gz" "$MODELS" \
    --readers --paths raw agent-small agent agent-new >>"$SCRATCH/input.jsonl"
cat "$SCRATCH/screen.jsonl" "$SCRATCH/human.jsonl" "$SCRATCH/quieter.jsonl" "$SCRATCH/input.jsonl" | \
    "$HERMES_PYTHON" -m experiments.extraction_score >"$SCRATCH/results.csv"
```

The synthetic pass uses the macOS voices listed above. The human pass reads the archive directly without unpacking files. The published CSV omits transcript text and audio. Packet costs are milliseconds per 160 ms of input. `last_part_median_ms` is the compute time of the last fragment only, excluding scheduling and backlog. For the unsplit path it equals the full packet cost.

The published CSV has 217 unpaced synthetic rows, 96 paced human rows and 96 unpaced repeat rows. Only the repeat added the sample counter `caption_audio_ms`. A fresh run collects it on all paths. To reproduce each quality table, group the original rows by filter and level, divide total edits by total reference words and exclude background-only trials. Keep the repeat separate to avoid double counting. `exit=cap` indicates a forced deadline, `change` indicates speaker rejection after admission and `endpoint` means the detector requested finalization.
