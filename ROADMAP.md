# Hermes Full Duplex roadmap

**First usable release · P2.** Ask Hermes to compare two drafts. Interrupt its spoken explanation and finish a follow-up while the comparison is still running. Hear the result once. Run the entire demonstration on a Mac with Freefall closed.

[Project #8](https://github.com/users/justinruaya123/projects/8) tracks scheduling and status for collaborators. The public issues below define each release check. Dates are estimates. Advance on evidence from the [acceptance trials](docs/ARCHITECTURE.md#acceptance).

## [P0 · Install the Desktop plugin and verify profile isolation](https://github.com/justinruaya123/hermes-full-duplex/issues/1)

Load one package in a disposable profile. Use Hermes composer and settings contributions. Show the active model and speech providers. Use the Hermes model catalog for a separate fast talker. Keep the composer quiet and keyboard accessible.

**Exit check.** Confirm install, disable and reload without capturing audio, contacting a provider or enabling tools. Check the active profile before delivery.

## [P1 · Complete an interruptible voice exchange](https://github.com/justinruaya123/hermes-full-duplex/issues/2)

Use configured recognition and synthesis. Keep the microphone open through playback. Show one restrained composer control and interrupt locally. Offer Deepgram Nova-3 streaming with English and Tagalog hints, plus a local English Parakeet streaming path. Clearly label language limits. Keep local recognition local.

**Exit check.** Speak a real question, hear a response, stop it and ask a correction. Verify unavailable providers, explicit consent, no stale playback and immediate microphone release. Confirm the active vocabulary scope and destination. Never dispatch partial words or interpret an ASR endpoint as authorization.

## [P2 · Talk while one real Hermes subagent works](https://github.com/justinruaya123/hermes-full-duplex/issues/3)

Use one talker for fast answers and asynchronous spoken summaries. Pass committed requests through unchanged to the selected Hermes chat. It decides whether to answer, steer, queue or delegate. Keep listening during the work. Summarize the actual public result once at a pause.

**Exit check.** With Freefall absent, interrupt a reply and finish a second exchange before the child finishes. Check the child in the native roster, including steering and queuing. Switch projects and verify the original chat signals completion without exposing its answer in the new project. Reopen the owning chat and verify one copy of the final goal and the full answer. Test explicit cancellation separately. This is the minimum usable prototype.

## [P3 · Tune turn detection and voice ownership on Mac](https://github.com/justinruaya123/hermes-full-duplex/issues/4)

**Local candidate.** Enrollment, playback checks, local vocabulary, acknowledgment recovery and optional addressed idle resume are in the plugin. The idle cue is explicit. Check real speech with the [rehearsal sheet](docs/live-check.html). Compare unhinted recognition, Nova-3 keyterms and local acoustic rescoring.

**Exit check.** Test English and Taglish on built-in speakers and mic. Record paired false stops, missed overlaps, false accepts, dropped audio and tail latency while the worker is busy. Include rare-term recall, false insertions, negative controls, code-switch boundaries, project isolation and vocabulary expiry.

## [P4 · Keep voice replies, corrections and native chat in sync](https://github.com/justinruaya123/hermes-full-duplex/issues/5)

**Local candidate.** Full Duplex is selectable in Voice → Call Type on the integrated Desktop build. The configured Qwen talker returns one validated spoken field. A quick answer replaces a pending acknowledgment. Playback waits for unresolved speech. P2 already provides verbatim chat handoff, native subagents and asynchronous summaries. P4 saves quick voice exchanges through the Hermes message store. Display playback boundaries when available, keep routine interim messages quiet, bind a short answer to a recent spoken question, and surface uncertainty when a correction races a child completion.

**Exit check.** Test a correction that lands and one that arrives late. Check the parent’s actual result, a quiet progress update, an interrupted reply, one saved exchange and a decision across a chat switch.

**Remaining.** Verify in Desktop on a real child. Test long busy turns and disconnection during a deferred save. Keep generated suggestions separate from actual user direction. Require reliable attribution before introducing automatic steering advice.

## [P5 · Measure and improve one talker’s routing and response time](https://github.com/justinruaya123/hermes-full-duplex/issues/6)

**Local candidate.** An explicit talker bypasses model discovery on startup. The optional Mac helper carries local audio over one WebSocket and keeps quick replies available during gateway outages. Native requests fail visibly without replay. The verified prefix goes straight to the streaming decoder. First words, the quiet wait and the final decode are measured independently. Sentence-dependent pauses remain opt-in. Keep one configured talker. Compare its own routing with an optional local shortcut for explicit work. Measure endpoint delay, final recognition, routing and audio startup separately. Never count acknowledgments as a useful reply. See [measurements](docs/VOICE_TRIALS.md#p4-and-p5-on-mac).

**Exit check.** Compare matched English and Taglish turns with cold and warm starts, idle and busy chats. Require preserved correct cases, no failed or unsafe routes and lower p95 to useful playback before changing defaults.

**Remaining.** Profile the fixed endpoint wait and provider startup. Match native answers to their originating requests before reporting end-to-end timings for queued work. Keep the shortcut opt-in. Revisit another classifier or Rust only if the measurements justify it.

## [P6 · Qualify Hermes Computer Use independently](https://github.com/justinruaya123/hermes-full-duplex/issues/7)

Enable the separate computer control with Hermes’ own driver. Check the real target, scope and approval before performing a step.

**Exit check.** Test refusal, duplicate suppression, target changes and emergency stop in a disposable app with Freefall absent. No device action before approval tests pass.

## [P7 · Connect stock Freefall and mirror voice controls](https://github.com/justinruaya123/hermes-full-duplex/issues/8)

Use stock onboarding and supported local controls. Keep Hermes as the single audio owner. Prefer a companion overlay if Freefall cannot display captions silently.

**Exit check.** Test attach versus owned launch, consent, disable, disconnect, minimize and restore on two upstream revisions. No fork requirement, duplicate action, second speaker or model switch.

## Evidence

Record the tested commit, host version, conditions, sample counts and failures. Keep controller tests, transport fixtures, live inference, real acoustic trials and device actions separate. Never mark a phase complete from a simulation alone. Keep raw voice, credentials, private prompts and local paths out of public issues.
