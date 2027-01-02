# Hermes Full Duplex roadmap

**First usable release · P2.** Ask Hermes to compare two drafts. Interrupt its spoken explanation and finish a follow-up while the comparison is still running. Hear the result once. Run the entire demonstration on a Mac with Freefall closed.

[Project #8](https://github.com/users/justinruaya123/projects/8) tracks scheduling and status for collaborators. The public issues below define each release check. Dates are estimates. Advance on evidence from the [acceptance trials](docs/ARCHITECTURE.md#acceptance).

## P5.2 · Offer Full Duplex to other agents

**P5.2a · Local developer preview.** [D11 and R45](docs/ARCHITECTURE.md#d11--full-duplex-as-a-voice-model) expose the existing speech stack through a [voice-only Realtime endpoint](docs/REALTIME_PROVIDER.md). The OpenAI Python SDK and an isolated Freefall backend client received real speech on the Mac. [Measurements](docs/DUPLEX_BENCH.md#p52a-local-realtime-provider) separate codec overhead from cold start and playback. Keep the Desktop binary path and Nemotron default. No Freefall installation or paid GPT-Live session is required.

**P5.2b–c · Local implementation.** The [paired replay](docs/DUPLEX_BENCH.md#p52b-and-p52c-matched-replay) exercises the native controller and SDK with the same synthetic voice, a real worker per path, a spoken stop and a subsequent task correction. The [handoff contract](docs/REALTIME_PROVIDER.md#host-handoff) is opt-in. The external [Freefall companion](docs/REALTIME_PROVIDER.md#freefall) leaves the installed app untouched.

| Phase | Evidence | Remaining exit check |
| --- | --- | --- |
| P5.2b | Matched Mac runs and a separate repeated interruption probe | Measure acoustic stop, echo, false cutoffs and dropped turns. Collect at least 100 warm trials per condition before reporting full turn p95. |
| P5.2c | Bound call ID, one spoken result, stale and duplicate rejection, host-owned steering | Qualify a live host with a changing project and an active approval prompt. Keep device execution gated through P6. |
| P5.2d | [Synthetic checks passed](docs/DUPLEX_BENCH.md#p52d-context-and-listener-replay) for shared spelling, optional predictive listening and single-call ownership. | Check live English and Taglish, echo, missed and unwanted cues on independent speech, and turn latency under load. Keep the listener opt-in. |
| P5.2e | [Smart Turn alignment](docs/DUPLEX_BENCH.md#p52e-and-p52f) checked at four packet offsets with synthetic English. | Measure false endpoints on spontaneous clauses, background noise and code switching. |
| P5.2f | Two named phrase hints in the local decoder. Matched synthetic native and Realtime checks. | Test unseen names and negative controls with the enrolled speaker. |
| P5.2g | [Long-turn prediction](docs/PREDICTIVE_BACKCHANNELS.md) and two neutral listener sounds. | Measure false cues and perceived timing on spontaneous speech. |
| P5.2h | [Optional Titan contextual decoding](docs/TITAN_ASR.md) on three NeMo checkpoints. | Test unseen names and negative controls with the enrolled speaker. |
| P5.2i | [One managed worker and synthetic load replay](docs/DUPLEX_BENCH.md#p52g-through-p52i). | Exercise host reboot, tunnel loss and a live call. Keep local Nemotron as default. |
| P5.2j | [Check Mac and Titan](docs/TITAN_ASR.md#check-mac-and-titan) gives a recommendation on demand. Local Nemotron remains the default. | Validate on additional Macs under sustained memory pressure. |
| P5.2k | Explicit phrase boundaries in both clients and [smoothed listener scores](docs/PREDICTIVE_BACKCHANNELS.md). | Qualify spontaneous speech, accent variation and Taglish with an enrolled speaker. |
| P5.2l | [Extended synthetic replay](docs/DUPLEX_BENCH.md#p52j-through-p52l) measures matched utterances, subagent overlap, speech interruption and transport recovery. | Repeat with the built-in mic and speakers, room echo, taps and competing voices in P3.1. |
| P5.2m | Align the local decoder’s quiet lead-in after verification. Keep speaker checks and endpoint timing on the original input. | Measure soft consonants and noisy rooms on the built-in mic. |
| P5.2n | Use the selected project to disambiguate long names and consonants at confirmed word boundaries. | Test unseen terminology and ordinary words that resemble project names. |
| P5.2o | Shorten native release for verified short interruptions during playback. | Exercise pauses between “stop” and “the task”, echo and listener sounds. |
| P5.2p | [Paired load and long-stream results](docs/DUPLEX_BENCH.md#p52m-through-p52p). Skip rendering unchanged hypotheses and always flush the final. | Profile encoder cost separately under sustained pressure. |
| P5.2q | [Automatic vocabulary selection](docs/DUPLEX_BENCH.md#p52q-and-p52r) from the selected chat or completed Realtime exchanges. Preserve explicit spellings and supported phrases within 12 terms. | Evaluate more projects with competing names and long histories. |
| P5.2r | [Local pronunciation learning](docs/ARCHITECTURE.md#d11--full-duplex-as-a-voice-model) from explicit corrections. Require another topic clue and a unique sound match. | Test natural corrections, actual accents, unrelated vocabulary and Taglish on the built-in mic. |
| P5.2s | [Realtime timing trace and first captions](docs/DUPLEX_BENCH.md#p52s-and-p52t). Split up to two local feeds after Voice ID and recheck near-complete pauses on the same 80 ms grid. | Investigate remaining endpoint and decoder variance across more device loads. |
| P5.2t | [Predictive listener calibration](docs/PREDICTIVE_BACKCHANNELS.md#p52t) for sustained speech. Revoke the cue when the forecast drops within the packet. | Evaluate cue timing with a human speaker, echo, natural pauses and Taglish. |
| P5.2u | [Align the predictive listener after verification](docs/PREDICTIVE_BACKCHANNELS.md#p52u). Keep speaker, silence and continuation checks active. | Listen for late cues in noisy rooms and Taglish. Check packet-dependent withdrawals. |
| P5.2v | [Realtime timing under load](docs/DUPLEX_BENCH.md#p52u-and-p52v). Check scored pauses on 40 ms boundaries and handle surplus digital silence. | Validate longer calls on physical devices and measure time to the first spoken answer. |
| P5.2v.1 | [Recover typical Realtime captions](docs/DUPLEX_BENCH.md#p52v1-through-p52w) by keeping 160 ms of surplus digital silence at verified decoder startup. | Reduce the slower p95 for phrases needing another decoder chunk. Preserve word accuracy. |
| P5.2v.2 | [Continuous Realtime replay](docs/DUPLEX_BENCH.md#p52v1-through-p52w) across worker changes, with speech-relative p95, p99 and maximum delays. | Compare natural room noise, echo and pauses on real devices. |
| P5.2w | [First answer audio on both clients](docs/DUPLEX_BENCH.md#p52v1-through-p52w) with real Qwen and Kokoro Heart. Exclude listening sounds. | Measure physical speaker onset and listen for repetitive cues in English and Taglish. |
| P5.2x | [Bound unused Heart buffers](docs/DUPLEX_BENCH.md#p52x-and-p52y) and measure MLX memory and system swap during real Hermes work. | Repeat on longer calls and other Mac memory sizes. |
| P5.2y | [Prepare short Qwen answers early](docs/DUPLEX_BENCH.md#p52x-and-p52y) and reuse the validated Heart audio once on both transports. | Check conversational prosody and physical speaker onset. Investigate the remaining slow endpoints. |
| P5.2z | [Earlier captions](docs/DUPLEX_BENCH.md#p52z-and-p53a) with decoder prefix alignment and an earlier verified Desktop packet. | Check natural room tone and different microphone routes. |
| P5.3a | [Semantic endpoint timing](docs/DUPLEX_BENCH.md#p52z-and-p53a) with a shared silence budget, a clean-release check and eight continuation probes. | Validate real English and Taglish pauses, echo and long hesitations before shortening more waits. |
| P5.3b | [Recheck qualified questions and hold incomplete comparisons](docs/DUPLEX_BENCH.md#p53b-and-p53c) on both voice transports. | Extend the pause test to spontaneous Taglish, repairs and unfamiliar speakers. |
| P5.3c | [Prepare the first useful answer earlier](docs/DUPLEX_BENCH.md#p53b-and-p53c) and reuse short validated Heart audio within one call. | Listen for natural clause boundaries on speakers and measure time to audible speech. |
| P5.3d | [Opt-in local Taglish spelling and longer holds after Filipino connectors](docs/DUPLEX_BENCH.md#p53d-and-p53e). | Qualify spontaneous Taglish on more than one speaker. Measure names, negation and English false corrections. |
| P5.3e | [Opt-in early Qwen replies](docs/DUPLEX_BENCH.md#p53d-and-p53e) with silent Heart preparation and exact final-request matching. | Reduce discarded provider calls and long answers. Measure first audible speech and interruptions on the Mac speakers. |
| P5.3f | [One speculative Qwen request per verified utterance](docs/DUPLEX_BENCH.md#p53f-and-p53g). Preserve a reusable draft across Realtime silence. | Reduce remaining misses on chat spelling changes without weakening final request checks. Measure long replies on speakers. |
| P5.3g | [Opt-in local Taglish pronunciation check](docs/DUPLEX_BENCH.md#p53f-and-p53g) during pauses with Nemotron INT8. | Collect consented speech from multiple bilingual speakers. Check proper names and negation before expanding coverage. |
| P5.3h | [Prepare a short opening for longer explanations](docs/DUPLEX_BENCH.md#p53h-and-p53i) in the shared talker. | Listen for unnatural pauses at the join and measure audible speaker onset. |
| P5.3i | [Compare a bilingual streaming adapter with Nemotron](docs/DUPLEX_BENCH.md#p53h-and-p53i) on the same synthetic audio. | Verify real Taglish speech before offering another default recognizer. |
| P5.3j | [Bound Realtime backlog and isolate consecutive trials](docs/DUPLEX_BENCH.md#p53j-and-p53k). | Track tail latency during MLX stalls and retest interruption under saturation. |
| P5.3k | [Improve opted-in Nemotron Taglish spelling](docs/DUPLEX_BENCH.md#p53j-and-p53k). | Validate with unscripted speech, project names and mixed-language negatives before widening corrections. |
| P5.3l | [Parallel raw Voice ID and isolated local Nemotron](docs/ARCHITECTURE.md#d9--listen-during-playback) in both clients. | Keep opt-in until matched caption and finalization latency hold under load. |
| P5.3m | [Optional Scicom enrollment inside Voice ID](README.md#experimental-voice-isolation). | Verify enrollment, cancellation, turn-off and deletion with the user's Mac microphone. |
| P5.3n | Use verified, isolated Smart Turn pauses over continuing room speech. | Challenge with hesitations, background commands, echo and speaker handoffs. |
| P5.3o | [Matched native and Realtime replay under real Hermes subagents](docs/DUPLEX_BENCH.md#p53l-through-p53o). | Repeat across clean and noisy rooms with held-out speakers. |
| P5.3p | Acoustic acceptance with built-in mic and speakers. | Require accurate short barge-ins, reliable ownership and stable time to first answer audio before promotion. |
| P5.3q | [Second CAM++ check on uncertain overlap](docs/ARCHITECTURE.md#d9--listen-during-playback). | Check recovered words and false accepts with personal enrollment and other speakers. |
| P5.3r | [Realtime first-caption scheduling](docs/ARCHITECTURE.md#d11--full-duplex-as-a-voice-model). | Check repeatability on battery, tail latency and word accuracy before promotion. |
| Native Desktop | [Talk to Hermes, Voice devices, /new, remote project routing and native streaming rows](integrations/hermes-desktop-c9943081db.patch). | Verify with a second connected device and repeat after Desktop updates. |
| P7a | Make Freefall a native client after P6 and voice acceptance | The external adapter works on two source revisions. Seek an upstream provider hook and a voice-only launch option. Verify explicit selection, truthful recipients, no vendor fallback, one speaker and no screen or tool access on two revisions. Keep the independent companion path available. |

The P2 Mac demonstration and P3.1 acoustic trials remain release checks. P5.2 does not close them.

## Review · 31 December 2026

**P5.1 · Installed for trial.** The [same-Mac rerun](docs/DUPLEX_BENCH.md) reduced warm short-answer playback from 1,987 to 787 ms median on three WAV replays. The natural conversation clip still took 2.01 s. First captions were 96 ms slower on the three warm repeats. A separate load spike raised warm latency to 3.52 s median. Verify the default speech output and an enrolled speaker under sustained load. Resolve the failed long-answer and native handoff controls before qualifying P5.1. P3.1 remains on hold.

**P5.1g and P5.1h · Trial in progress.** [Resource trace, provider timing and model comparison](docs/DUPLEX_BENCH.md#p51g--resource-pressure-and-a-native-background-run). Native delegation returned a result. The gateway disconnected during the first test. Repeat with Live active before dispatch, open the composer roster, interrupt a long answer, and verify one saved exchange per turn. Keep the first-phrase optimization provisional until the enrolled speaker confirms the pauses and interruption behavior.

**P5.1i · Local trial.** [Parakeet Realtime EOU and Kokoro MLX comparison](docs/DUPLEX_BENCH.md#p51i--streaming-recognition-and-local-voices). The baseline paired Nemotron with macOS. Verify inline caption revisions, interruption cleanup and listener timing over speakers while a child runs. Evaluate naturalness separately from time to audio.

**P5.1j and P5.1k · Installed for trial.** [Kokoro Heart and local transcript reconciliation](docs/DUPLEX_BENCH.md#p51j-and-p51k--heart-and-local-transcript-reconciliation). Keep Nemotron and Voice ID. Verify speaker echo, interruption, technical terms and follow-up context on the built-in devices. Measure cold and warm turns separately. Verify one named spoken result after a real chat switch, including a busy foreground conversation. Check for duplicate delivery, context leakage and delayed ASR finalization.

**P5.1l · Installed for trial.** [Adaptive Nemotron decoding and ASR timing breakdown](docs/DUPLEX_BENCH.md#p51l--nemotron-finalization-and-switching-chats). A native child completed across a chat switch during paced speech replay. Verify first captions, interruption and one spoken result on the built-in devices with Talk to Hermes active.

**P5.1m · Installed for trial.** [Concurrent speech, steering and stop controls](docs/DUPLEX_BENCH.md#p51m--concurrent-speech-steering-and-stop-controls). Verify short commands with the enrolled speaker, a second speaker and room echo. Confirm one audible receipt and a public result during a real native steer. Check that a stale stop never reaches a later turn.

**P5.1n · Installed for trial.** [Chat vocabulary and pronunciation](docs/DUPLEX_BENCH.md#p51n--chat-vocabulary-and-pronunciation). Check how quickly a native response improves the next attempt, including mixed-language names, a same-folder chat switch and ordinary homophones. Retain the separate first-caption and finalization measures.

**P5.1o · Benchmark only.** [Acoustic bias and Nova-3](docs/DUPLEX_BENCH.md#p51o--nemotron-acoustic-bias-and-nova-3). Keep broad boosts off. Test confirmed spellings from the selected chat against unseen names, Taglish, homophones, speaker echo and stop commands. Require no regression in first-caption or finalization latency under a background task before rollout.

**P5.1p and P5.1q · Installed for trial.** Selected-name bias on the default Nemotron path and a persistent Nova-3 option with separate cloud hint consent. Both share local Voice ID, semantic endpointing and Heart. The [silent replay](docs/DUPLEX_BENCH.md#p51p-and-p51q) covered barge-in and follow-ups under real background load. Qualify on the built-in mic and speakers during native background work. Compare interruptions, follow-ups and job updates, including failures.

**Keep P2 as the release gate.** The integrated Mac build has the native Talk to Hermes entry, chat routing, Voice ID, Smart Turn and optional predictive listening. The [Mac benchmark](docs/duplex-bench.html) exposed unanswered turns under load. Keep Freefall closed for this work.

| Order | Work | Evidence needed to advance |
| --- | --- | --- |
| 1 · P1 and P5 | Retest the four clean controls with an isolated native chat. Trace first captions and decoder backlog while a real child runs. Compare cold and warm starts on the default output and the WAV path. | All clean controls answer within the eight-second test window. A cue or an empty handoff counts as a miss. Report failures before latency. |
| 2 · P3 | Separate holding a thought, listening to the user and recognizing a listener sound while Hermes speaks. Compare the current rule with a learned incoming backchannel detector. | Replay the same interruptions and acknowledgments, then test the enrolled user with taps, echo and a second speaker. Keep corrections responsive. Score cue timing separately on long turns. |
| 3 · P2 and P4 | Repeat the native chat demo with a real child. Switch projects, steer the same child, reconnect and finish a follow-up. | One correct steering event, one saved answer in the owning chat, one spoken update, no duplicate job and no context crossing projects. |
| 4 · P5 | Repeat with prediction off and on, idle and busy, across supported language paths. | Only publish p95 after 100 eligible samples per condition. The proposed targets are under 1 s to useful speech and under 250 ms from qualified interruption to silence. Report missed responses separately. |
| Later · P6 and P7 | Qualify Hermes Computer Use, then link the managed Freefall client. | Voice still runs on its own. Each device action has a tested permission boundary. |

See the [measurement method](docs/DUPLEX_BENCH.md) and [earlier trials](docs/VOICE_TRIALS.md) for the distinction between local checks and speakerphone acceptance.

## [P0 · Install the Desktop plugin and verify profile isolation](https://github.com/justinruaya123/hermes-full-duplex/issues/1)

Load one package in a disposable profile. Use Hermes composer and settings contributions. Show the active model and speech providers. Use the Hermes picker to configure the talker. Reuse that selection at startup. Keep the composer quiet and keyboard accessible.

**Exit check.** Confirm install, disable and reload without capturing audio, contacting a provider or enabling tools. Check the active profile before delivery.

## [P1 · Complete an interruptible voice exchange](https://github.com/justinruaya123/hermes-full-duplex/issues/2)

Use configured recognition and synthesis. Keep the microphone open through playback. Use Talk to Hermes with Full Duplex selected in Voice → Call Type. Interrupt locally. Start the Mac trial on Nemotron streaming in English. Offer Deepgram Nova-3 streaming with English and Tagalog hints, plus a local English Parakeet streaming path. Clearly label language limits. Keep local recognition local.

**Exit check.** Speak a real question, hear a response, stop it and ask a correction. Verify unavailable providers, explicit consent, no stale playback and immediate microphone release. Confirm the active vocabulary scope and destination. Never dispatch partial words or interpret an ASR endpoint as authorization.

## [P2 · Talk while one real Hermes subagent works](https://github.com/justinruaya123/hermes-full-duplex/issues/3)

Use one talker for fast answers and asynchronous spoken summaries. Pass committed requests through unchanged to the selected Hermes chat. It decides whether to answer, steer, queue or delegate. Keep listening during the work. Summarize the actual public result once at a pause.

**Exit check.** With Freefall absent, interrupt a reply and finish a second exchange before the child finishes. Check the child in the native roster, including steering and queuing. Switch projects and verify the original chat signals completion without exposing its answer in the new project. Reopen the owning chat and verify one copy of the final goal and the full answer. Test explicit cancellation separately. This is the minimum usable prototype.

## [P3 · Tune turn detection and voice ownership on Mac](https://github.com/justinruaya123/hermes-full-duplex/issues/4)

**Local candidate.** Voice ID, Smart Turn, playback checks, local vocabulary, acknowledgment recovery and optional addressed idle resume are in the plugin. [Streaming Turn](docs/PREDICTIVE_BACKCHANNELS.md) can suggest a brief listener cue while the enrolled person speaks. Its default remains off. The idle cue is explicit. Check real speech with the [rehearsal sheet](docs/live-check.html). Compare unhinted recognition, Nova-3 keyterms and local acoustic rescoring.

**Exit check.** Test English and Taglish on built-in speakers and mic. Record paired false stops, missed overlaps, false accepts, dropped audio and tail latency while the worker is busy. Include rare-term recall, false insertions, negative controls, code-switch boundaries, project isolation and vocabulary expiry.

## [P4 · Keep voice replies, corrections and native chat in sync](https://github.com/justinruaya123/hermes-full-duplex/issues/5)

**Local candidate.** Full Duplex is selectable in Voice → Call Type on the integrated Desktop build. The configured Qwen talker returns one validated spoken field. A quick answer replaces a pending acknowledgment. Playback waits for unresolved speech. P2 already provides verbatim chat handoff, native subagents and asynchronous summaries. P4 saves quick voice exchanges through the Hermes message store. Display playback boundaries when available, keep routine interim messages quiet, bind a short answer to a recent spoken question, and surface uncertainty when a correction races a child completion.

**Exit check.** Test a correction that lands and one that arrives late. Check the parent’s actual result, a quiet progress update, an interrupted reply, one saved exchange and a decision across a chat switch.

**Remaining.** Verify in Desktop on a real child. Test long busy turns and disconnection during a deferred save. Keep generated suggestions separate from actual user direction. Require reliable attribution before introducing automatic steering advice.

## [P5 · Measure and improve one talker’s routing and response time](https://github.com/justinruaya123/hermes-full-duplex/issues/6)

**Local candidate.** An explicit talker bypasses model discovery on startup. The optional Mac helper carries local audio over one WebSocket and keeps quick replies available during gateway outages. Native requests fail visibly without replay. The verified prefix goes straight to the streaming decoder. First words, the quiet wait and the final decode are measured independently. Smart Turn selects the pause length on supported Nemotron sessions. Text-based timing is an optional fallback when the semantic model is absent. Keep one configured talker. Compare its own routing with an optional local shortcut for explicit work. Measure endpoint delay, final recognition, routing and audio startup separately. Never count acknowledgments as a useful reply. See [measurements](docs/VOICE_TRIALS.md#p4-and-p5-on-mac).

**Exit check.** Compare matched English and Taglish turns with cold and warm starts, idle and busy chats. Require preserved correct cases, no failed or unsafe routes and lower p95 to useful playback before changing defaults.

**Remaining.** Profile missed deadlines under load before tuning the semantic endpoint or changing transports. Match native answers to their originating requests before reporting end-to-end timings for queued work. Keep the shortcut opt-in. Revisit another classifier or Rust only if the measurements justify it.

## [P6 · Qualify Hermes Computer Use independently](https://github.com/justinruaya123/hermes-full-duplex/issues/7)

Enable the separate computer control with Hermes’ own driver. Check the real target, scope and approval before performing a step.

**Exit check.** Test refusal, duplicate suppression, target changes and emergency stop in a disposable app with Freefall absent. No device action before approval tests pass.

## [P7 · Connect the Freefall engine and mirror voice controls](https://github.com/justinruaya123/hermes-full-duplex/issues/8)

**0.3.0 · Integrated Mac build.** [D12 and R71–R73](docs/ARCHITECTURE.md#d12--hermes-and-stock-freefall) describe the two controls. [Setup](docs/REALTIME_PROVIDER.md#mac-desktop-companion) and [trials](docs/VOICE_TRIALS.md#030--join-a-turn-and-link-freefall) cover the local build and the outstanding physical checks.

| Phase | What works in the local build | Verification |
| --- | --- | --- |
| P7.1 · Link | The monitor opens a managed client using the installed Freefall release and starts or reuses Talk. | Disconnect closes the owned client and keeps voice running. |
| P7.2 · Ask in chat | Ask about the latest user task with the existing composer or voice. Optional tool-free suggestions return to the chat that requested them. | Correlate early replies by task ID. Ignore a stale answer, resolved question, project mismatch or revoked grant. |
| P7.3 · Review one scroll | A direct spoken request or the native chat can request one vertical scroll. A local preview requires a separate approval. | A declined preview dispatches nothing. Check focus, a fresh frame and the receipt. Verify movement before reporting success. Never repeat uncertain input. |
| P7.4 · Join a running turn | The waveform stays available during work. Hear the current public update, changed progress during a pause, decisions and the result. When minimized, the linked companion can show captions and two voice controls. | One microphone and speaker. No second composer, Live button or separate import action. Hanging up leaves the chat running. Losing the link leaves the call running. |
| R74 · Managed Live client | The Live switch mirrors Talk. The owned Freefall brain uses Qwen 4 through Hermes Hub. Rebuild on the first link after a version change. | Cache hit, failed update, Live state changes, authenticated engine and isolated vision request. |
| R75 · Contextual computer use | Give the current local chat and app context to the linked session. Let the talker route desktop requests to Freefall. | Verify ambiguous app names, short follow-ups, memory off, Private mode, handoff, stale results and real device permissions. |

### P7.5 · Voice latency under load

[R77 measurements](docs/DUPLEX_BENCH.md#r77--loaded-first-answer) cover the shared voice path. The Mac microphone, speaker echo and Freefall desktop actions have separate acceptance checks.

| Step | Result | Remaining check |
| --- | --- | --- |
| P7.5d · MLX stalls | Ignore compilation and individual stalls when sizing the next turn. Skip overdue speculative work. | Repeat under sustained memory pressure. |
| P7.5e · Context | Check a clipped final consonant against a unique selected phrase. Use project spellings in private replies. | Measure unfamiliar names and overlapping live voices. |
| P7.5f · Qwen | The direct provider met the 400 ms median first-token target. Provider selection stays explicit. | Measure other provider routes before recommending them. |
| P7.5g · Heart | Start on more complete opening clauses during generation. | Median first render remains above 200 ms. |
| P7.5h · Paired replay | Both paths met the one-second median on direct Qwen with private drafts and real background work. | Improve slower answers and repeat with room audio. |

**Release check.** Verify the managed Mac client's first-run permission flow and real scroll target with a human present. The original app retains its own update path. Future release compatibility is checked at build time.

## Evidence

Record the tested commit, host version, conditions, sample counts and failures. Keep controller tests, transport fixtures, live inference, real acoustic trials and device actions separate. Never mark a phase complete from a simulation alone. Keep raw voice, credentials, private prompts and local paths out of public issues.
