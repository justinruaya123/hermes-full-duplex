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

Add local speaker enrollment, addressee checks, echo handling, idle resume and acknowledgment recovery. Derive a small project vocabulary from committed speech and played replies. Compare unhinted recognition, Nova-3 keyterms and local acoustic rescoring.

**Exit check.** Test English and Taglish on built-in speakers and mic. Record paired false stops, missed overlaps, false accepts, dropped audio and tail latency while the worker is busy. Include rare-term recall, false insertions, negative controls, code-switch boundaries, project isolation and vocabulary expiry.

## [P4 · Steer tasks and keep spoken and written answers aligned](https://github.com/justinruaya123/hermes-full-duplex/issues/5)

Add attributed guidance, short decisions, intermediate findings, a summarized spoken answer and playback markers.

**Exit check.** Exercise steering that lands and steering that misses. A routine update stays quiet. A correction invalidates old output. Switching chats cannot leak speech or permissions.

## [P5 · Select the fastest accurate routing configuration](https://github.com/justinruaya123/hermes-full-duplex/issues/6)

Compare the fast talker alone with optional decision providers. Use the Hermes catalog. Time each stage and include cold start, idle and worker contention.

**Exit check.** Use held-out matched trials. Report p50/p95, error rates, memory and failures. Accept an optimization only if correctness holds. Consider Rust only for a measured local bottleneck.

## [P6 · Qualify Hermes Computer Use independently](https://github.com/justinruaya123/hermes-full-duplex/issues/7)

Enable the separate computer control with Hermes’ own driver. Check the real target, scope and approval before performing a step.

**Exit check.** Test refusal, duplicate suppression, target changes and emergency stop in a disposable app with Freefall absent. No device action before approval tests pass.

## [P7 · Connect stock Freefall and mirror voice controls](https://github.com/justinruaya123/hermes-full-duplex/issues/8)

Use stock onboarding and supported local controls. Keep Hermes as the single audio owner. Prefer a companion overlay if Freefall cannot display captions silently.

**Exit check.** Test attach versus owned launch, consent, disable, disconnect, minimize and restore on two upstream revisions. No fork requirement, duplicate action, second speaker or model switch.

## Evidence

Record the tested commit, host version, conditions, sample counts and failures. Keep controller tests, transport fixtures, live inference, real acoustic trials and device actions separate. Never mark a phase complete from a simulation alone. Keep raw voice, credentials, private prompts and local paths out of public issues.
