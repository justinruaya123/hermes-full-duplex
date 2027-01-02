# Hermes Full Duplex · Architecture v1

Talk to Hermes while it works. Interrupt a reply without losing the task.

## Overview

### D8 · One Hermes, two independent controls

```mermaid
flowchart LR
    V["Talk to Hermes · Voice settings"] <--> P["Duplex plugin · one speaker"]
    P -->|Provisional speech only| Rows["Native spoken lines above the focused call controls"]
    P <-->|Fast answers and spoken summaries| M["One talker"]
    P <-->|Final requests and public updates| H["Selected Hermes chat"]
    T["Typed requests"] --> H
    H <-->|Steering and updates| S["Background subagent"]
    H --> G{"Computer use approved?"}
    G -->|Hermes selected| A["Hermes Computer Use"]
    G -->|Freefall selected| F["Freefall connector"]
    P <-.->|Minimized · captions and controls only| C["Mac companion · R69"]
    C -->|Consent to open or link| F
```

### Try a conversation

| Example | You say | Expected response | What must remain true |
| --- | --- | --- | --- |
| Interrupt | Wait, make it shorter. | *Goes quiet immediately.* “The first draft costs less.” | The previous reply stays silent. Hermes keeps comparing the drafts. |
| Taglish | Wait, yung price lang muna. | *Pauses, then gives only the price.* | A language switch in the middle of a sentence must not split the turn or dispatch a new job. |
| Stop | Stop talking. | *Stops without saying “OK.”* | The comparison keeps running. Only an explicit task cancellation can stop it. |
| Delegate | Compare these two drafts. While you work, explain the first one. | “I’ll compare them. The first draft starts with…” | Hermes accepts one job. A second question can finish while that job is blocked. |
| Completion | Why did they change the deadline? | *Waits for you to finish.* “Your comparison is ready. They moved the deadline because the supplier was late.” | Blend the notice into the answer. Keep the current topic in focus. |
| Screen | Click the second result. | “Turn on computer use to share your desktop.” | With computer use off, no click or screen capture is allowed. With Freefall off, Hermes can still use its own authorized driver. |

### The working agreement

**Agreed.** The talker can present a short decision from the current thread and relay the user’s answer. Hermes investigates and executes. A hard task runs in a Hermes subagent that reports useful findings while it works. The user hears one voice throughout.

**Example.** You ask for a cost comparison. The worker discovers that one quote omits delivery. At the next pause Hermes asks, “One quote leaves out delivery. Include it in both totals?” A yes updates the same comparison. A no keeps the original scope. The user can also say, “Show both totals.” No reply leaves the proposed change unapproved.

### Scope and decision record

**Agreed.** Build one installable plugin in [hermes-full-duplex](https://github.com/justinruaya123/hermes-full-duplex). Adapt ME3’s duplex techniques. Keep model choices independent. Neither Gemini Live nor OpenAI Realtime is required.

**Architecture v1.** D8–D10 supersede the earlier Freefall-first plan. Agreed decisions define the product. Proposed methods and timing targets still require validation.

**Preview 0.2.0.** D9 now includes offline Whisper and an optional macOS voice. D10 uses one talker and the native Desktop composer. The selected chat owns all execution. The remaining diagrams describe product goals. See the [verification record](https://github.com/justinruaya123/hermes-full-duplex/blob/main/docs/VOICE_TRIALS.md) for exactly which paths were exercised.

### R18 · First release

**Agreed.** Talk naturally with Hermes, interrupt it and ask a follow-up while a longer task runs. This must work with Freefall absent. Computer use can ship later without delaying the first voice release.

### R19 · Two controls, one chat

**Agreed.** Use **Talk to Hermes** and one adjacent **Freefall** monitor toggle. Talk stays available during a running turn and while editing a draft. The same control ends voice without stopping work. The monitor links or disconnects the stock app on the local default profile. The microphone and the link work independently. Keep prompts, results, steering, queue controls and subagents in the native chat.

| Live voice | Computer use | What the user can do |
| --- | --- | --- |
| Off | Off | Type in Hermes. No microphone or screen access through the plugin. |
| On | Off | Talk, interrupt and delegate. A screen request explains how to enable computer use. |
| Off | On | Ask by text for an authorized computer operation using the selected executor. The microphone stays closed. |
| On | On | Move between voice, typed messages and approved screen operations in one conversation. |

## Voice session

### D9 · Listen during playback

The integrated Desktop build offers Full Duplex in Voice → Call Type. Talk to Hermes starts the selected provider. Live uses the saved talker without querying the catalog. The optional Mac helper carries local speech and quick replies over one socket. The microphone stays in Desktop. Only committed, verified speech can become work.

```mermaid
flowchart TD
    Settings["Check Mac and Titan"] --> Advice["Pressure snapshot and private endpoint probe"]
    Advice -.->|User chooses| Config
    Toggle["Talk to Hermes"] --> Owner{"Selected chat or pinned draft"}
    Owner -->|Local| Profile{"Local profile and speech ready?"}
    Owner -->|Remote project · text and public events only| Device["Local default helper required"]
    Device --> Socket
    Profile -->|Saved talker| Config["Read provider and model from settings"]
    Profile -->|Inherit| Catalog["Resolve chat model through Hermes"]
    Config -->|Mac default profile, streaming ASR and macOS or Heart| Socket["Authenticated loopback WebSocket"]
    Config -->|Other supported setups| REST["Hermes voice routes"]
    Catalog --> REST
    Socket --> Mic["Selected microphone with playback reference"]
    Socket -.->|R76 · during warm-up| Observers["Prepare Hermes response hooks off the audio loop"]
    REST --> Mic
    Profile -->|Missing Apple workers| Once["Offer available local speech for this session"]
    Once -->|Use once| Mic
    Mic --> Local["Local VAD and echo handling"]
    Local --> Verify{"Local speaker and addressee check"}
    Verify -->|Unknown| Hold
    Local -->|R66 · opted-in local Nemotron| Filter["Scicom C22_vbjp · fixed enrollment"]
    Filter --> Join["Match the same turn and PCM window"]
    Verify -.->|R67 · uncertain retry, no playback| Retry{"CAM++ confirms stronger isolated speech?"}
    Filter -.-> Retry
    Retry -->|Yes, last 960 ms only| Join
    Retry -->|No| Hold
    Verify -->|Eligible with isolation| Join
    Join -->|Isolated audio only| ASR
    Verify -->|Eligible without isolation| ASR["Hermes, Deepgram, local Whisper, Parakeet or Nemotron"]
    Answer["Selected chat · public exchanges and explicit corrections"] --> Terms["Rank up to 12 local terms"]
    Terms -.-> Personal["Up to four pronunciation corrections"]
    Personal -.->|Same topic and unique match| Names
    Terms -.-> Names["Compare English pronunciations with selected project terms"]
    Verify -->|Short speaker match during playback| Duck["Lower volume and allow continuation"]
    Verify -.->|R70 · local playback match before decoding| Gain["Lower current reply volume once"]
    Join -.->|R70 · strong isolation evidence, gain only| Gain
    Gain -->|Partial acknowledgment| Gain
    Gain -->|Final acknowledgment or rejection| Continue
    Duck -->|Speech resumes| Monitor
    Duck -->|Still quiet| Short["Check final speech-only stop"]
    Short -->|Stop| Quiet
    Short -->|Other sound| Continue
    ASR -.->|R61 · optional local Taglish spelling| Partial
    ASR -.->|R62 · optional local pause check| Bilingual["Whisper Base · ready evidence only"]
    Bilingual -.->|Constrained final spelling| Names
    ASR -.->|Verified pause and opt-in| Copy["R77 · private 40 ms tail when caught up"]
    Copy -.->|Project spelling| Draft["Up to two decoder snapshots and one Qwen draft"]
    Draft -.->|Exact final request required| Match["Reuse validated first phrase or answer normally"]
    Match -.->|Complete public line only| Reuse["R76 · call-local Heart cache"]
    ASR -.->|Nemotron text| Names
    Names -.->|Optional supported spelling| Partial
    Window["Choose the next Nemotron window from decoder time per second of audio"] -.-> ASR
    ASR -.->|Cancel mid-turn| Clear["Discard the Nemotron stream"]
    Clear -->|Reset acknowledged| Ready["Reuse only the loaded weights"]
    Clear -->|Uncertain state or timeout| Drop["Retire the worker"]
    ASR --> Partial["Show first words on verified audio"]
    Select["Up to six names and two confirmed pairs"] -.-> Joint["Nemotron joint scores before token choice"]
    Joint -.-> Partial
    Select -.->|Turn-local spelling| Preview
    ASR -->|Deepgram| Cloud["Session socket with revisable interim words"]
    Cloud --> Partial
    Cloud -->|Confirmed final boundary| Park["Reuse only for the same chat and hints"]
    Cloud -->|No marker or cancelled| Retire["Retire socket and discard provisional text"]
    Partial -.-> Preview["Replace provisional text in the selected thread"]
    Monitor -.->|Eligible verified speech| Lead["Align a clean listener prefix once"]
    Lead -.-> Predict["Local predictive listener with continuous speech gate"]
    Predict -.->|Fresh opportunity| Speech
    Verify -->|Verified streaming speech| Monitor["Listening meter and continuing Silero VAD"]
    Verify -->|Four seconds unverified in Desktop| Rotate["Discard candidate and keep listening"]
    Monitor -->|Two consecutive speaker mismatches| Rotate
    Rotate --> Local
    Join -.->|R66 · compare aligned waveforms| Timing["Clean timing until suppression, then filtered timing"]
    Timing --> Monitor
    Monitor -->|Quiet for 160 ms| Pause["Local Smart Turn scores one pause"]
    Pause -->|Verified local Nemotron outside playback| Budget["R59–60 · confidence, qualifiers and comparisons"]
    Budget -->|Silence budget met| Gate
    Pause -->|Other paths · 448 or 1280 ms| Gate
    Monitor -->|Speech resumes| Reset["Discard pending pause decision"]
    Reset --> Monitor
    Partial --> Gate{"Owner, addressee and complete turn?"}
    Gate -->|Uncertain| Hold["Wait or clarify without acting"]
    Gate -->|Listener sound| Continue["Keep the current reply"]
    Gate -->|Unfinished clause| Listen["Retain context without submitting work"]
    Listen -.->|Optional listening cue| Speech
    Reply -.->|Slow reply and user quiet| Cue["One optional cue"]
    Cue -.-> Speech
    Gate -->|Verified final| Control{"Exact stop command?"}
    Control -->|Stop| Quiet["Silence speech and keep listening"]
    Control -->|Stop task| Interrupt["Interrupt only the bound foreground turn"]
    Control -->|No| Edit["Check short edits against this turn and recent chat"]
    Edit --> Reply["Foreground reply or approved handoff"]
    Reply -->|Qwen with pinned Mac output or Heart| Lead["R63 · prepare one opening clause during generation"]
    Lead --> Check{"Complete public answer validated?"}
    Check -->|No| Discard["Discard audio and report failure or route to chat"]
    Check -.->|Validated phrase| Preview
    Check -->|Yes| Speech["One speech scheduler"]
    Reply -->|Other routes| Speech
    Speech -->|Default macOS voice| Browser["Local Web Speech"]
    Speech -->|Heart| Heart["One local MLX worker, one sentence ahead after the lead"]
    Heart --> Device
    Speech -->|macOS WAV| Render["Session AVFoundation renderer or installed system WAV route"]
    Browser --> Device["Cancelable playback on selected output"]
    Render --> Device
    Speech -->|Other configured voice| Device
    Device -.->|Playback started| Repair["Compare caption with public answer locally"]
    Repair -.-> Preview
    Device -->|Finished or interrupted| History["Quick exchange in the owning thread"]
    Reply -->|Complete quick answer| History
    Verify -.->|Verified Nemotron interruption| Speech
```

**Implemented in 0.2.1.** Validate the local profile and model before asking for microphone access. When both speech selections follow Hermes and Apple workers are missing, offer **Use once** only when English Whisper and macOS synthesis are available. It changes no saved preferences. Switching chats ends capture and invalidates late output. A completed “Stop talking” utterance ends the reply quietly. Speaker and addressee verification remain P3 work.

**D9 · P5.1.** The enabled helper preloads Python dependencies after publishing its loopback address. Local recognition warms when a call starts. Provider resolution starts on the first question. Verified PCM streams through a length-prefixed pipe. The decoder keeps weights between turns, creates fresh state per turn and exits after 120 seconds idle. Default macOS output can use Web Speech directly. For WAV output the optional per-connection renderer serializes utterances, produces PCM16 in memory and exits on disconnect. Desktop still controls playback, selected sink and interruption. [Measurements and limits](DUPLEX_BENCH.md).

**Local update to D9.** Talk to Hermes is the activation gesture on the integrated build. Configured sessions start after validation. Errors offer recovery and macOS controls first-use microphone permission. Settings show conversation, background, recognition and playback choices. The local MLX command provider accepts rolling audio snapshots for revisable text. Nemotron uses a local Silero gate before opening an offline MLX streaming decoder. Captions are provisional on both paths. Only the final pass may dispatch a turn.

**D9 · P5.1j.** The default-profile helper binds the selected voice to the socket. A single 24 kHz Heart worker prepares a leading phrase and renders the remainder during playback on the same output. It strips outer quiet padding and retains internal pauses. Only the short listening cue is cached. Switching chats within a call keeps the worker and this cue. Revision checks protect playback. Closing the connection releases the worker after outstanding requests settle.

**D9 · P5.1l.** The predictive call warm-up also prepares the speaker verifier and endpoint model off the audio path. Each model has a separate initialization lock so concurrent first packets share the same successful load. A warm request acknowledges scheduling. If real audio is already queued when the model loads, skip the dummy warm-up. A worker with an acknowledged non-final packet can discard an interrupted stream by accepting a private empty non-final command. The public packet boundary refuses empty non-final audio. Reuse requires a distinct empty acknowledgment within 250 ms. A failed read, unacknowledged reset or invalid reply retires the process. Live still verifies the next speaker and starts a fresh decoder. No cancellation submits text.

Nemotron starts with its 320 ms window (56, 3). After a completed stream of at least 640 ms, including synthetic warm-up, compare decoder processing time with audio duration. Exclude time waiting for packets. When decoding takes at least as long as the input, the next stream uses the 1,120 ms window (56, 13). Return to 320 ms below a ratio of 0.25. This reduces repeated encoder work at the cost of potentially later first captions. The window stays fixed within each utterance. Both settings feed every sample to the same checkpoint.

**D9 · Semantic endpoint.** The host stores independent input and output device choices per profile. The verified Nemotron stream supplies both captions and local endpoint data. Smart Turn scores up to eight seconds of normalized audio. R59 and R60 define when a clean release can receive one later check. The client accounts for pending audio up to a single packet and vetoes a stale completion when sustained sound resumes. A 46-frame quiet timeout bounds a stalled classification after the first VAD response. A candidate without a response uses the standard pause. Only a final verified transcript can enter chat. The endpoint model has no authority to stop playback or cancel a job.

**P3 local trial.** Nemotron treats microphone energy as a candidate. Playback continues. With Voice ID enrolled, Silero first qualifies speech, then sherpa-onnx verifies a local 3D-Speaker CAM++ embedding from up to 960 ms of speech against a profile reference. A match can interrupt playback before recognition finishes. Unmatched audio ages out of the bounded buffer without starting the decoder. Without enrollment, the renderer waits for words and filters likely echoes against the reply. Other recognizers keep their previous behavior and are unavailable while enrolled. The addressee, idle resume and reliable mixed-speaker handling in the design remain open.

**Design.** Keep one capture and playback loop per active voice session.

**Session boundary.** Start muted. Show the active profile, chat, microphone, model destinations and any shared window. Explicit local activation starts capture. A profile switch stops capture, clears transient media and invalidates outstanding turn permissions. It never silently moves work or grants across profiles.

| Input during playback | Immediate behavior | After classification |
| --- | --- | --- |
| “Mm-hmm” | Keep listening | Continue the same reply if this is an acknowledgment. A pending approval still requires its own valid response. |
| “Wait, shorter” | Quiet playback immediately | Stop the old reply and answer briefly. Discard late fragments. |
| “Stop” | Quiet current playback | Stay in Live. No chat message or job cancellation. |
| “Stop talking” | Silence local playback | Hold pending announcements until the next request. |
| “Stop task” or “Cancel this turn” | Quiet current playback | Wait for final words. Interrupt the same foreground turn and hold the queue. Leave Live and independent background work running. |
| “Cancel the comparison” | Resolve the intended job | Request cancellation of that revision only. Report the actual outcome. |
| Nearby speech or echo | Keep audio evidence temporary | No task, memory write, action or focus change from uncertain speech. |
| Mute or end session | Release microphone and flush playback | Jobs keep their existing owner. Discard pending voice requests. The independent computer control keeps its own state. |

**Proposed ME3 optimizations.** Keep listening during playback and compare incoming audio with the playback signal to reject echo. Use partial words to prepare a reply privately. Discard that draft if the transcript changes. Wait for a verified, complete turn before speaking, submitting work or saving a message. Stream short phrases into a bounded playback queue. A correction flushes queued audio and invalidates late chunks. Measure these choices with the worker busy.

**Failure behavior.** Silence alone cannot end a turn. If words are unclear, ask once for the missing detail, then give a short example and offer typing. Never replay a failed action automatically. A physical stop or mute must work during a model outage.

### R20 · One identity, two model roles

**Agreed.** The user talks to Hermes throughout. A separately configurable fast model handles the conversation while the existing Hermes agent performs longer work. Neither a second assistant identity nor a second speaker appears.

**Proposed.** Let the user pick speech recognition, fast conversation and speech synthesis independently. Inherit the active Hermes model for long work. Make a decision model optional under advanced settings (R25). Keep Freefall’s vision and planner configuration in Freefall. Show the effective route and any missing provider before capture. Never substitute a provider silently.

### R21 · Corrections and acknowledgments

**Agreed.** Immediately quiet playback when the user starts to interrupt. On “Wait, make it shorter,” retire the old reply and give the shorter one. On “mm-hmm,” resume where the user last heard it. Never resume the old audio after a replacement or a stop.

**D9 · Backchannels.** For the native chat, the audio model estimates completion. A small local rule uses the final transcript, completion and recent conversational context to choose a short cue. The talker still interprets the full question. A cue cannot start work. A trailing open clause with an incomplete acoustic result stays in voice context. Brief listener sounds preserve playback. Longer corrections take the usual interruption path.

After 650 ms of model wait in standard mode, or 1.1 seconds for a question, follow-up or direct request in predictive mode, the single speaker can fill the gap once, with a six-second cooldown. Fresh speech, a pending update, a quick answer or a different chat invalidates an unplayed cue. An answer waits for an audible cue to finish. A model handoff after that cue skips the extra acknowledgment. Checking language requires composer acceptance. Acknowledgments have no chat receipt and contribute no substantive playback sample.

**D9 · P5.1m.** The local socket lets independent synthesis and talker requests run while one audio packet decodes. Subsequent packets, start and cancel stay ordered. The single speaker waits for the input check before playing an acknowledgment. Accepted steering has a six-second window and expires on superseding speech. The native composer owns steering and queueing. Same-turn parent results can follow a correction. A child that finishes before a correction is confirmed keeps its stale-result guard.

The current chat and running turn are captured at speech onset. Only the raw final control phrase can request a native interrupt. Check the binding and busy state again, pass the execution generation when available and let the gateway client bind it otherwise. No automatic retry on a refusal. During playback only, a short six-to-eleven-frame candidate with five trailing quiet frames may duck output at a stricter speaker threshold of 0.50. This path accepts only a final “Stop”. Longer speech uses the ordinary gate.

**D9 experiment.** [Predictive listener design and local measurements](PREDICTIVE_BACKCHANNELS.md) describe the optional audio predictor, separate from endpoint detection and task acknowledgments.

### R22 · Privacy and provider settings

**Agreed.** Inherit current Hermes provider settings. Ask separately for microphone, screen and file access. Permission to use one source grants no access to another.

**Proposed.** Distinguish local access from sending data to a provider. Name the data type, recipient and duration before transmitting private material. Model changes cannot extend a previous grant. No default recording, raw screen archive or secret logging. Only inference may be remote.

### R23 · Continuous listening and idle timeout

**Agreed.** One deliberate activation starts continuous listening with voice activity detection (VAD). Keep listening during playback. After a configurable idle timeout, pause the conversation and leave only local VAD listening. Resume automatically on speech. Show “Paused · mic listening locally” beside the composer. Mute and Live voice off close the microphone completely.

Local build · Idle pause is off by default. With Voice ID and Nemotron, choose 30 seconds, 2 minutes or 5 minutes. The mic stays active on the Mac. After a local speech and speaker match, the local recognizer checks for “Hermes” or “Hey Hermes” at the start of the turn. Only the addressed request proceeds. This explicit cue is a temporary approximation of addressee detection. Stop Live to close capture.

**Proposed.** Count inactivity from the last intentional exchange. A long-running task, ambient noise or playback echo cannot keep the mic open indefinitely. Do not time out mid-utterance or while Hermes is speaking. While idle, keep only a short, temporary local audio buffer to preserve the first word. Send no idle audio off the Mac. A VAD trigger alone cannot authorize a turn. Keep jobs running and show completion in the owning chat. Test the timeout with a controllable clock.

### R36 · Enroll my voice

**Agreed.** Decide locally whether the speaker is addressing Hermes. Let me enroll my voice so the system can focus on me around other speakers. Detecting speech, identifying a speaker and separating two overlapping voices are different capabilities.

**Proposed setup.** In the active profile, choose **Enroll my voice**, check the mic, then record several clean English and Taglish phrases. Reject echo, clipping and mixed voices. Confirm with a fresh phrase before saving a local voice reference. Offer a playback test, re-enrollment and deletion. Delete temporary recordings after enrollment. Never learn a replacement voice from background audio.

**Proposed runtime.** In idle mode, local VAD opens a temporary buffer. Check the enrolled speaker and addressee on the Mac before sending eligible speech to a configured provider. Clear rejected audio locally. An uncertain match cannot trigger a task or grant approval. Stop or mute must remain available without a match. Test normal speech, another person, a nearby video, the owner talking to someone else and simultaneous speakers separately.

**Evidence gap.** ME3’s [enrollment procedure](https://github.com/justinruaya123/me3-full-duplex-agent/blob/1eade7e/docs/ARCHITECTURE_REVIEW.md#d1--wake-speaker-ownership-november-28-working-tree-on-2c32c17) is a starting point for voice matching. A match alone cannot isolate overlapping audio. Report rejected owner turns, accepted non-owner turns and the owner’s words lost during overlap before claiming reliable isolation.

## Background work

### D10 · Keep the conversation available

**Implemented in the local build.** One configured talker answers quick questions and turns public updates into speech asynchronously. It has no tools. The selected chat gets the original committed words for work, changes and questions requiring investigation. Only Hermes can choose the working model, steer, queue, seek approval or delegate. A failed submission is shown once. A spoken acknowledgment confirms receipt only.

**D10 · P5.1k.** During ASR, the renderer can join sound-alike split names and spoken initials that match the selected project's vocabulary. An explicit definition question can introduce a spoken abbreviation. The existing talker request may ask for the unclear part of garbled speech. A clear swap goes to the native composer as spoken. After the first playback event, the renderer compares the final question with that turn’s validated public answer. Supported matches update the transient caption, short-term conversation and pending chat receipt. The answer is already generated. No extra request, schema field, speculative action or second decision is possible on this path. Handoffs and native summaries bypass it.

With the local helper, gateway loss pauses native updates and submissions. It leaves the talker available while its provider remains reachable. Failed submissions stay unsent. On reconnect the plugin checks the selected chat and resumes checking tracked work in other chats.

```mermaid
sequenceDiagram
    participant U as User
    participant P as Talker and local speaker
    participant C as Selected Hermes chat
    participant S as Native subagent
    C-->>P: Load only this chat's confirmed names and corrections
    Note over P,C: Discard late vocabulary on a chat change
    U->>P: Compare the quotes in the background
    P-->>C: Replace transient caption in this view only
    Note over P,C: Resolve only unambiguous names in this scope. Recheck ownership at commit
    break Gateway disconnected
        P-->>U: Task not sent. Quick conversation remains available.
        Note over P,C: Resume updates on reconnect. Never replay work.
    end
    P->>C: Submit the final utterance once
    C-->>P: Composer accepted
    opt No answer yet after 400 ms and user is quiet
        P-->>U: I’ll compare them.
    end
    opt Hermes chooses to delegate
        C->>S: Investigate
    end
    par Continue the conversation
        U->>P: What is ten percent of fifty?
        P-->>C: Display validated voice text in the pending block
        P-->>U: Five.
        Note over P,C: After audio starts, reconcile supported names locally. No work is sent.
        P->>C: Save quick exchange without submitting a prompt
    and Keep the full result in chat
        S-->>C: Findings
        C-->>P: Public report
        P->>P: Prepare a spoken summary asynchronously
        opt User has switched chats
            P-->>U: Name the source and summarize at a pause
            Note over P,C: Leave the report and decision in the original chat
        end
    end
    Note over P,C: In the original chat
    P-->>U: One quote excludes delivery. Include it in both?
    U->>P: Yes.
    P->>C: Yes, only for the current spoken decision
    alt Parent can steer
        C->>S: Pass user guidance
    else Child has already finished
        P-->>U: Check whether the change made it in
    end
    Note over P,S: Interrupting playback leaves the task running.
```

The installed Hermes Live policy sends substantive questions to the thread. Here the same talker also handles reliable short answers using the selected provider. One speaker waits for a pause. An approval or clarification takes priority. The child roster signals activity. Only public parent replies supply spoken facts. Simple replies can go straight to speech. For technical results the same talker explains the outcome in plain words, with equations and logs left in the thread. A newer result supersedes a pending summary. Changing chats discards that chat’s spoken context. Other visited chats can signal an update by name. The selected thread can recover missed replies from its recent transcript while work is active.

**Design.** Local Hermes owns work, tools, memory and artifacts. The plugin tracks the association with the voice session. Prove that a supported Hermes path can submit, observe, revise and cancel work without blocking a second user turn. A plugin-owned coroutine alone cannot guarantee survival after unload. If the host lacks a required operation, expose the limitation and revisit that operation before adding another scheduler.

**Turn contract.** Scope requests to the profile, chat, voice session, turn and transcript revision. Attach a playback epoch to each reply. Correlate task updates with the Hermes job ID and revision. After an uncertain acknowledgment, reconcile by request ID before any retry. A stale result may remain in job history but cannot speak, activate a control or change focus.

| Event | Allowed transition | Explicit boundary |
| --- | --- | --- |
| Recognizer revises a phrase | Replace the partial transcript | No tool dispatch or durable user message |
| Owner commits a request | Answer, clarify or submit once | Wait for acceptance before saying work has started |
| Playback starts | Track the segment and output epoch | Generated text does not establish delivery |
| Output completes or stops | Record only the confirmed played portion | With no receipt, delivery stays unknown |
| Worker sends a finding | Refresh the owning chat and the talker’s task context | No automatic speech, action or change of focus |
| Worker finishes | Save its result and update the visible status | Pending user speech defers any spoken offer |
| Voice disconnects | Release queues and media resources | Reattach by job identity without resubmitting |

P4 in the local build. Quick exchanges append as one pair after playback ends or is interrupted. The chat retains the complete answer. A current playback boundary can fade remaining words in the live block. New exchanges omit interruption labels. The writer defers when Hermes owns the turn and refuses a different profile. A bounded in-memory queue cannot guarantee delivery after quitting.

### R38 · Proactive suggestions and steering

**Agreed.** The talker can use what you said and what Hermes has already verified. It can suggest a better approach and pass along refinements within the existing task. Hermes owns searches, files, tools, computer use and all execution.

**One decision at a time.** For an in-scope improvement such as sorting the requested comparison by total cost, keep going. If an improvement changes scope, ask one short question with a natural yes or no. Use a short choice only if needed. Bind the answer to that proposal, task and revision. A vague acknowledgment, silence or an answer from another chat cannot approve it. A separate action approval still applies to a consequential operation.

**Steering.** Send the guidance through the owning Hermes session. Keep assistant suggestions distinct from user instructions. The [Hermes steering interface](https://github.com/NousResearch/hermes-agent/blob/a6a705983d77be85fa50121eb5f7768f4f6c321d/apps/docs/content/en/user-guide/features/delegation.md#L612-L626) queues a user message after the current tool batch. Reserve that path for actual user direction. Route autonomous suggestions through the parent as explicitly attributed advice. If the host cannot preserve that distinction, ask the user first.

**Race condition.** A queued correction can miss the worker. Keep the previous result labeled with its original scope until the revision is confirmed. If the worker finished too soon, show the missed change and offer a follow-up. Never claim that an in-flight action was undone.

### R39 · Findings before completion

**Agreed.** Delegate hard tasks to a background Hermes subagent. Keep the conversation available and inject useful updates into the talker’s context as they arrive. Treat a reported finding as provisional until Hermes verifies it.

| Update | Conversation and chat |
| --- | --- |
| Activity or routine progress | Refresh the task row and context silently. Collapse repeated updates. Answer “How’s it going?” from the latest evidence. |
| Blocker, decision or verified finding that changes the plan | Give one short line at the next conversational pause. Ask only for the decision needed. |
| Complete, failed or cancelled | Show the true outcome. Apply R24 to a completion. Never describe a failure as a finished result. |

**Proposed implementation.** Use Hermes’ existing background delegation. Request a short update from the child at meaningful milestones. The parent checks the chat, child, task revision and sequence before accepting a summary. Keep the newest state and any unresolved question in a bounded buffer. Ignore stale or duplicate events. Treat worker text as data, exclude private reasoning and raw tool output, and never manufacture a user turn. Refresh the fast model’s context before the next response. Only an eligible notice can start speech.

**Integration gap.** The [plugin observer](https://github.com/NousResearch/hermes-agent/blob/a6a705983d77be85fa50121eb5f7768f4f6c321d/hermes_cli/plugin_events.py#L154-L178) reports child lifecycle metadata. The [gateway progress event](https://github.com/NousResearch/hermes-agent/blob/a6a705983d77be85fa50121eb5f7768f4f6c321d/tui_gateway/contracts/events.py#L738) batches tool names. Neither proves a substantive finding. Test a narrowly scoped child-to-parent progress tool for summaries. Verify that a [background slot](https://github.com/NousResearch/hermes-agent/blob/a6a705983d77be85fa50121eb5f7768f4f6c321d/apps/docs/content/en/user-guide/features/delegation.md#L11) is available. If asynchronous delivery is unavailable, show the limitation without blocking the voice loop.

### R24 · Completion at the next sentence boundary

**Agreed.** If the job finishes while you are speaking, wait for the end of your sentence, then say a short line such as “Your comparison is ready.” Keep the conversation on its current topic. Never read the result or open a window without a request.

When a question ends that sentence, blend the notice naturally into the answer. “Your comparison is ready. They moved the deadline because the supplier was late.”

**Proposed.** Keep waiting through hesitation, pending recognition or resumed speech. Combine simultaneous completions. Announce only in the active, listening chat. Show other completions in their owning chat. Track delivery separately from completion. If interrupted before the notice plays, keep it pending unless the user explicitly stopped it.

### R25 · Automatic delegation and an optional decision model

**Agreed.** Answer quick questions directly, delegate longer work to Hermes automatically and clarify ambiguous requests. Investigate a decision model. The decision cannot confer permission to act.

| Committed request | Route | Example |
| --- | --- | --- |
| Answer or correction | Fast conversational model | “Wait, yung price lang muna.” |
| Status or task change | Resolve the current Hermes job and revision | “Compare only the last two drafts.” Ask which job if several match. |
| Multi-step reasoning, retrieval or tools | One background Hermes subagent for hard work | “Compare these drafts and list what changed.” |
| Desktop operation | Hermes checks access and uses the selected executor | “Click the second result.” Keep the request blocked when computer use is off. |
| Missing intent or target | Ask one specific question | “Which draft do you mean?” |

**Source check.** Freefall `07f9462` has a [decider registry](https://github.com/walidboulanouar/freefall/blob/07f946267b24154658c5506bef07ae13e83a074e/src/freefall/decide/__init__.py) with offline rules and model providers. Its [Live agent](https://github.com/walidboulanouar/freefall/blob/07f946267b24154658c5506bef07ae13e83a074e/src/freefall/live/agent.py#L1141-L1173) checks screen questions with the decider and delegates tasks to its own planner. I found no built-in route to Hermes. Its [offline addressee rules](https://github.com/walidboulanouar/freefall/blob/07f946267b24154658c5506bef07ae13e83a074e/src/freefall/decide/addressed.py#L1) target English.

**Proposed experiment.** See R35 for three routing policies. Give the optional classifier only verified text and necessary task labels. All three policies must work without Freefall.

P5 in the local build. The same talker remains the baseline. Clear build, review and test commands have an optional direct path to the selected chat. Anonymous timings distinguish idle and busy cases. A playback-start callback measures the first quick response. Acknowledgments and notices stay outside that measurement. Use the controlled probe for routing accuracy and the Mac for acoustic tests.

### R26 · Chat history and live captions

**Agreed.** Save committed user words and Hermes’ full answer in the owning chat. During speech, show the current partial in a temporary block scoped to the selected thread. Advance the validated reply with the leading phrase and remaining audio. Clear the block on interruption, transfer or stop. Keep earlier saved history intact.

**Agreed.** If you interrupt playback, finish writing the answer silently unless your correction replaces it. Fade unplayed text so the speaking position is visible. A stopped or superseded reply cannot start speaking again on its own.

**Proposed.** Show an accessible cut-off marker at the last confirmed playback boundary. Use word timing if supported, otherwise mark the phrase. With no receipt, display “playback position unknown.” If generation is replaced, keep the original partial text labeled superseded. “Continue” uses the played position. Finishing the text cannot launch tools or extra work. Exclude raw audio and screenshots from history.

### R37 · A spoken version of a long answer

**Proposed.** Keep the complete structured result in one Hermes message. Let the fast conversational model speak a short paragraph grounded in that result. Preserve the main conclusion, important quantities and caveats. Keep tables, code and citations readable in chat. “Read the second row” and “read it exactly” opt into detail. A notice that a result is ready still requires a request before reading it.

**Playback example.** A draft comparison has two rows and a trade-off. Move the cut-off in the HTML version to review what remains visible after an interruption.

> The first draft saves $200. The second gives you an extra week of support.

| Draft | Price | Included support |
| --- | --- | --- |
| First | $800 | One week |
| Second | $1,000 | Two weeks |

**Reference.** [GPT-Live guidance](https://developers.openai.com/api/docs/guides/live-prompting) recommends summarizing structured context and distinguishing paraphrases from exact readouts. This example proposes a Hermes interaction. The document makes no claim about ChatGPT’s internal UI implementation.

### R34 · Fast model context

**Agreed.** Supply recent turns, confirmed task status and selected context. Retrieve older material on demand, scoped to the current chat and profile. Respect the separate file and screen grants.

**Proposed.** Distinguish heard words from unread text during retrieval. A precise status answer requires a current Hermes update. Let a user refer back to an earlier draft without sending the entire history on each turn.

## Session controls

### R28 · Hermes Desktop composer

**Agreed.** Show two labeled, keyboard-accessible icons beside every chat composer. Live voice shows off, listening, speaking or paused. Computer use shows off, connecting, awaiting consent, active or unavailable. A local stop remains available during provider failure.

**Proposed implementation.** One installable package with Desktop controls and a local backend. Use the [Desktop composer actions slot](https://github.com/NousResearch/hermes-agent/blob/a6a705983d77be85fa50121eb5f7768f4f6c321d/apps/docs/content/en/developer-guide/desktop-plugin-sdk.md#L596-L610) and [focused session ID](https://github.com/NousResearch/hermes-agent/blob/a6a705983d77be85fa50121eb5f7768f4f6c321d/apps/docs/content/en/developer-guide/desktop-plugin-sdk.md#L775-L776). Bind both icons to the same controller. Verify the installed Desktop build, new chats and tiled panes. Do not patch the host.

### R29 · Following the active chat

**Agreed.** Live voice follows the active chat automatically within a profile. Histories remain separate. Whole-desktop access stays enabled across chats in the same profile until switched off. Every chat shows the active grant.

**Implemented in the local build.** Within the same local profile and connection, retire old audio, pending decisions and conversation history. Reuse capture between chats in one window. A focused pop-out can request a handoff after the prior owner releases the mic. Retain at most 32 visited chats for activity, with no previous answer in another chat’s model context. Show a subtle inset glow on the owning chat and speak a short update at a pause. Requests for input take priority. Clear a delivered update on playback completion or intentional interruption. A profile or device boundary ends Live.

**R29 delivery.** The active speaker can summarize a visited chat’s public result in a separate talker request containing only the filtered result. The selected chat never receives that request, the source history or the announcement. For a long report, keep the opening outcome and closing disposition within 1,500 characters after filtering. Tell the talker that the omitted middle is an excerpt boundary. A new turn supersedes a pending result. During a focus change or idle pause, the renderer defers the summary until Live resumes. A pop-out transfers identifiers and activity markers, then fetches missing public results from the original transcript. Every 4.5 seconds, recovery checks the active chat if busy and at most one busy or recently completed background chat. A child completion alone opens a 30-second window for a public reply. The subscription can still receive later events.

### R40 · Minimized Hermes

**Agreed.** When Hermes Desktop is minimized and Freefall is connected, mirror the same speaking indicator, visible captions and interruption controls in Freefall. The plugin retains the microphone, audio device, voice, timing and playback position. Minimizing changes only where you see and control the conversation.

| Transition | Expected behavior |
| --- | --- |
| Minimize during speech | Mirror the current caption and confirmed position. Keep playback continuous. Send no raw audio, full chat history or internal task context to Freefall. |
| Use the minimized controls | Interrupt silences current playback. End voice closes the microphone. Neither cancels the worker. |
| Restore, switch chats or lose Freefall | Clear the old caption and invalidate stale controls. Continue once in the owning session. Keep the last active chat while minimized. |
| Minimize with Freefall disabled | Keep local audio and a compact Hermes indicator with stop and mute. Never launch Freefall or enable computer access just because a window was minimized. |

**Proposed.** Use an authenticated local connection carrying only the current session, playback revision, state, caption and control acknowledgments. Clear captions on lock, disconnect or session change. [Freefall’s client](https://github.com/walidboulanouar/freefall/blob/07f946267b24154658c5506bef07ae13e83a074e/app/Sources/FreefallClient/ClientSession.swift#L2058-L2063) can couple display with speech. Prove a display-only path with working controls first. If unavailable, show a compact Hermes overlay alongside Freefall. Never replay the text through a second speech engine.

### D11 · Full Duplex as a voice model

**R45 · P5.2a developer preview.** The requesting agent owns the conversation. The voice model owns one interruptible stream. Choose one path per call. For Desktop, keep D8–D10 and the binary socket. For external clients, opt into the separate [Realtime provider](REALTIME_PROVIDER.md). Both use the same Python implementations for recognition, voice verification, pause detection, talker validation and phrase synthesis. No additional bridge runs in Desktop.

```mermaid
flowchart LR
    A["Hermes Desktop · D8"] <-->|Existing binary Live socket| B["Desktop helper"]
    F["Freefall voice-only client"] <--> E["Optional Freefall adapter"]
    E <--> R["Local Realtime WebSocket"]
    C["Other Realtime client"] <--> R
    R <--> Q["Bounded input queue · wait for capacity"]
    Q <--> V["One external voice session"]
    B --> L["One active local call"]
    V --> L
    V -.->|Verified local speech before first text| Early["R68 · up to six early feeds in 480 ms, skip queued splits"]
    Early -.-> N
    V -.->|Scored pause near threshold| Pause["Recheck after 40, 80 or 120 ms"]
    Pause -.-> G
    L --> S["Shared speech code · Nemotron, Smart Turn, talker, Heart"]
    L -.->|R76 · background| Hooks["Prepare response observers"]
    S --> G["Local Voice ID and endpoint detection"]
    Settings["Optional pre-call check"] -.->|Availability only| T
    G --> Align["R59 · align only the local decoder prefix"]
    B -.->|Verified early caption packet| Align
    N -.->|R60 · protect unfinished comparisons and check qualifiers| G
    Align --> N["Default local Nemotron INT8 · render on new tokens or final"]
    G -->|Verified turn PCM · optional names| T["SCL-Titan · one selected ASR worker"]
    N -.->|R62 · opted in| Copy["R77 · private 40 ms tail when caught up"]
    Copy -.->|Project spelling| Draft["At most one private Qwen draft"]
    N -.->|R62 · separate opt-in| TL["Local Taglish check during quiet"]
    TL -.->|Ready at commit| Check
    Draft -.->|Discard on resumption or mismatch| Check["Compare committed request before delivery"]
    P --> Check
    N --> P["Local project spelling"]
    B -.->|Selected chat| Words["Rank confirmed terms within this owner"]
    V -.->|Pinned terms and completed exchanges| Words
    Words -.-> N
    Words -.->|Scoped pronunciation corrections| P
    T -->|Revisable text and one final| P
    S -.-> Q["Verified listener · align once and check continuing speech"]
    V -->|Committed request and call ID| H["Calling agent decides and authorizes"]
    H -->|One public result| V
    H -->|Hard task or existing handle| J["Hermes lifecycle"]
    H -->|Approved scroll only| M["Stock Freefall MCP server"]
```

**Ownership.** The two entry points share code and use separate processes. Keep one active during testing. An external call cannot read Hermes chats or operate the device. The client owns the only microphone and speaker. A verified interruption or explicit cancel stops that response only. The selected agent retains jobs. Acknowledgments, delivered audio and completed tasks remain different events. Connect a fresh session when the owning project changes.

**R46 · P5.2b and P5.2c.** Keep the two transports. [Matched replays](DUPLEX_BENCH.md#p52b-and-p52c-matched-replay) exposed a shared pause alignment issue and a stale prompt after an explicit stop. D10 keeps the native composer. D11 offers an optional single function for handing verified speech to the host. The host binds it to a project and chooses whether to steer a specific existing worker or create one. One outstanding request per connection. Keep microphone traffic flowing during the job. The host returns public text. A short completed answer can go straight to Heart. Otherwise the same talker prepares a spoken update. Keep the report out of conversational history. An approval request grants nothing.

**R47 · External Freefall companion.** Run the [adapter](REALTIME_PROVIDER.md#freefall) in the client, with Freefall Live as a library. Freefall retains its own installation and update channel. A separate stock MCP process carries only an approved action. Host grants bind profile, chat, window, frame and dimensions. A lost receipt disables that capability. No automatic retries, capture, mode changes, account changes or edits to Freefall. The app picker and Hermes Desktop remain separate. P6 device qualification and P7 app lifecycle testing remain open.

**R48 · P5.2d.** D10 and D11 share a turn-local pronunciation index and a predictive listener. D10 keeps project selection and caption repair in Desktop. D11 takes a small caller vocabulary and learns within one session. Open a new connection for a different project. Both hosts take a nonblocking local speaker lock after authentication. Release follows teardown. Predictions are disposable, with no wait in the decoder, no chat entry and no authority to steer a worker. See the [synthetic comparisons](DUPLEX_BENCH.md#p52d-context-and-listener-replay).

**R49 · P5.2e and P5.2f.** D10 and D11 keep the 14 and 40 frame waits. Use a consistent clean release for Smart Turn. A borderline negative can get a second view of already buffered speech. The decoder may use two confirmed word pairs alongside six name hints. No additional LLM request. [Trials and limits](DUPLEX_BENCH.md#p52e-and-p52f).

**R50 · Optional Titan inference.** The operator chooses a worker before a call. Voice ID gates the buffered onset locally. All following PCM in that turn may include ambient sound. Project terms require separate consent. Jobs, agent credentials and speaker embeddings stay local. Inference returns text over a private socket. A disconnect invalidates that utterance. Only a verified final can reach the existing routing logic. [Endpoint setup](TITAN_ASR.md).

**R51 · P5.2g–i, D11.** Predictive cues remain optional and outside the ASR critical path. Only a current user-led turn can receive a fresh cue. Titan can accept up to eight scoped hints per verified utterance. One inference worker owns the GPU slot, and an operator switches checkpoints between calls. Local Nemotron remains the default.

**R52 · P5.2j–l, D9 and D11.** A settings check takes a short snapshot of Mac pressure and checks configured private ASR workers before a call. It never saves a selection. Neither a model catalog query nor a resource probe runs in the ordinary start path. Only the user can switch recognition providers. A dropped turn loses its pending words. A later attempt starts with a new ID.

Confirmed word pairs can support local spelling repair of joined names and voicing errors. Compare the original words against this turn’s vocabulary and require unambiguous support for the replacement. The same rules apply to verified drafts and final transcripts. No corrected word becomes evidence for another change in the same pass. The long-turn listener smooths five consecutive predictions with a floor on every score. See [measurements and exclusions](DUPLEX_BENCH.md#p52j-through-p52l).

**R53 · P5.2m–p, D9–D11.** The local recognizer aligns only the first verified streaming input. The first 12 frames are enough to check for a quiet prefix followed by two active frames. Aim for eight 32 ms frames of lead-in only when the observed lead is five to ten frames. Pad at most 96 ms, trim at most 64 ms of digital silence and keep any nonzero samples. Unknown or noisy starts pass through. Speaker verification, Smart Turn, prediction and the capture clock see the original samples. No new timer, model call or smaller steady-state packet.

For verified text, a long project name needs another term nearby, matching initial sounds, at least seven phonemes, a unique candidate and one differing vowel after normalizing voicing. A repeated boundary consonant can resolve a confirmed pair. Both use the current vocabulary only. Native stop commands still use the original final text. During native playback a fresh short speaker match can shorten the quiet release to ten frames. An emerging syllable suspends that shortcut. A short match alone cannot submit work or stop a task.

The MLX worker keeps the last rendered partial inside a single stream. MLX reports new token IDs on each feed. Without new IDs, the worker returns the cached text. It always renders after the final flush. Cancellation discards the decoder and the next turn starts with empty text. See [paired results](DUPLEX_BENCH.md#p52m-through-p52p).

**R54 · P5.2q and P5.2r, D9–D11.** Native loads up to 64 saved messages from the active local chat in the owning profile. Only public user and assistant messages qualify. The helper discards code spans, excludes tool calls and ignores text after a credential marker. The Desktop controller also learns from current public answers and explicit corrections. It reserves space for stored terms after the first six recent words and freezes corrected hints for the turn. A late load cannot follow the microphone to another chat. Clearing hints invalidates in-flight spelling results. Reopening the chat can reconstruct them from saved messages.

Realtime retains only extracted vocabulary evidence for the latest 12 completed public exchanges. A new transcription prompt replaces that evidence. Pinned terms have first priority and still count toward the 12-term budget. Use separate sessions for separate projects. Neither the Realtime adapter nor a background agent reads Desktop chats to collect names.

The shared selector prioritizes explicit spellings, then terms supported by both speakers, known names and two-word phrases, with bounded frequency and recency. It ranks outside the audio loop. A plain unconfirmed user guess cannot become a recognizer hint by itself. Up to two phrases and six eligible names can bias local Nemotron. The work adds no model call, audio pass or vocabulary file.

An explicit user correction such as “I meant Parakeet, not Paragate” records the intended name and the mishearing. Keep at most four such pairs. For the local Nemotron correction, compare approximate eSpeak NG phonemes after voicing normalization. Require the same consonants and vowel positions, at least seven sounds and four consonants, a unique target and another nearby original project term. Preserve exact known words and literal corrections. Conflicting personal matches cannot authorize a substitution. Ordinary spelling checks still apply independently. The correction pairs never go to an external ASR service. See [loaded replays](DUPLEX_BENCH.md#p52q-and-p52r).

**R55 · P5.2s and P5.2t, D9 and D11.** In Realtime automatic mode, keep 160 ms inputs until the first verified local Nemotron speech packet. With no caption yet, no response playing and no quiet frames, give the next two inputs an opportunity to run in 80 ms halves. A complete packet already available runs immediately. A caption, quiet or loss of verification ends early feeding at the next 160 ms boundary. When Smart Turn has scored a pause and only one or two 32 ms silence frames remain, the same scheduler can recheck after 80 ms. Only the new detector result can complete the turn. Resumed speech keeps the turn open. The same resampler and sample clock process each byte once. A new turn clears the scheduling state. Manual commits, remote feeds, speaker verification and the encoder window keep their existing behavior.

Both clients retain Streaming Turn, the optional listener. After five seconds, consider a sustained 200 ms prediction with mean cue score ≥0.25. A frame below 0.92 future speech revokes any earlier opportunity within that packet. Existing freshness, cooldown, speaker and endpoint checks still apply. No wait for the listener and no new talker or synthesis request. See [matched traces](DUPLEX_BENCH.md#p52s-and-p52t).

**R56 · P5.2u and P5.2v, D9 and D11.** Update the input schedules in R53 and R55. The first verified packet enters three independent paths. Voice ID and Smart Turn keep the original samples. The optional [predictor](PREDICTIVE_BACKCHANNELS.md#p52u) aligns its own clean prefix to eight 40 ms frames on its existing worker. It never waits for more audio or changes the ASR clock. The local Nemotron worker checks for at least 320 ms of digital zeros and an onset nine to eleven 40 ms packets into the verified input. In that case R56 kept six full packets of lead-in (240 ms) and skipped the normal alignment. R57 updates that length. Otherwise keep the existing eight-frame decoder alignment. Neither operation drops nonzero samples.

While waiting for first text, Realtime can split up to three 160 ms feeds after verification. Once a verified pause has a Smart Turn verdict, recheck one, two or three remaining 32 ms frames on the next corresponding 40 ms boundary. The fresh detector result still decides. Preserve the 14/40 frame limits and process a full backlog immediately. Clear the schedule on turn reset. Manual commits, remote models and playback keep the existing gates. See [the timing and accuracy checks](DUPLEX_BENCH.md#p52u-and-p52v).

**R57 · P5.2v.1, P5.2v.2 and P5.2w, D9 and D11.** Keep four packets (160 ms) in R56’s surplus digital silence case. At most seven packets are discarded, entirely inside the verified 320 ms of zeros. Leave the original PCM with Voice ID, Smart Turn and the listener. A first caption is provisional. Only the committed text can reach the talker or steer the chat.

Use the [cached listener sounds](PREDICTIVE_BACKCHANNELS.md#signal-path) to acknowledge ongoing speech. After the speaker yields, the existing talker answers in context or routes work to Hermes. The native wait cue can use a ready clip while the answer is pending. Skip a repeat or a cache miss. Task receipts still require an accepted submission. The [muted replay](DUPLEX_BENCH.md#p52v1-through-p52w) records the first answer audio separately from cues. Its instrumentation runs only in the probe process.

**R58 · P5.2x and P5.2y, D9 and D11.** Give the isolated Kokoro Heart worker a 512 MiB MLX free-buffer cache target before loading the model. MLX reclaims unused buffers on a subsequent allocation. Active tensors remain available. Keep Nemotron INT8, speaker checks and endpoint behavior unchanged. No periodic cache flush or global memory policy.

```mermaid
flowchart LR
    Q[One Qwen stream] --> S[Public say field]
    S --> L[R63 · opening claim, punctuation or terminal token]
    L --> C{Exact validated clip in this call?}
    C -->|No| H[One private Heart render]
    C -->|Yes| G
    Q --> F[Stop and validate full reply]
    F --> G{Current and matching?}
    H --> G
    G -->|Yes| V[Native or Realtime playback]
    G -->|No| X[Discard speculative audio]
    V -->|If more words remain| R[Prepare one subsequent sentence]
```

A natural opening sentence may be as short as two words. Preserve abbreviation, number and short-comma checks. If the string closes first, prepare the full answer once. A private buffer is never proof of delivery. Only a successful stop with a validated matching answer may expose a preview or audio. A route, cancellation, invalid stream or changed text cannot publish that buffer. An exact match needs no continuation. A genuine prefix still uses the existing one-sentence lookahead. See the [memory and response traces](DUPLEX_BENCH.md#p52x-and-p52y).

**R59 · P5.2z and P5.3a, D9 and D11.** Replace R57’s decoder prefix for clearly digital lead-in. Align at least 160 ms of leading zero samples to the shared 8 ms grid. Keep 263 ms for short capture prefixes and 260 ms when the stream already has at least 320 ms of silence. These are measured offsets for this Nemotron checkpoint. The short prefix lets 704 ms of speech reach 967 ms of decoder input, enough for the next block of features. Only the recognizer receives this adjustment. Nonzero room tone keeps the previous alignment behavior.

In Desktop, a verified local turn with semantic detection on can send four 32 ms frames and then the fifth if the caption is still empty. Stop splitting at first text, a pause, playback or 40 input frames. An echo check may still be waiting for text. Verification allows earlier decoding while the echo check retains control of interruption. Realtime keeps R55’s input schedule.

For an enrolled speaker using local Nemotron outside playback, the helper recommends a silence budget in 32 ms frames. A tentative caption can delay a decision. Only the verified final can trigger an action.

| Pause evidence | Quiet frames |
| --- | ---: |
| Speech returning, unfinished connector, hesitation or unresolved hold | 40, with time to resolve an incoming syllable |
| Strong finish, at least three words | 10 |
| Strong finish, opening question without a question mark yet | 13 |
| Strong short reply or successful later check | 14 |
| Positive but less certain finish | 21 |

A strong finish scores at least 0.8 on the first window. Keep R49’s marginal check. For a held phrase of three or more words, allow one later evaluation after 12 quiet frames. Require 320 ms of observed clean release near the Silero boundary and a score of at least 0.9. Never add silence to that window. Three consecutive speech frames reset the decision. Missing recommendations leave the original 14/40 policy in place. The optional target stays on the internal connection. Realtime clients still receive standard events.

**R60 · P5.3b and P5.3c, D9 and D11.** Keep R59’s owner checks, audio clock, 320 ms clean-release requirement and reset on resumed speech. After 12 quiet frames, an uncertain question with at least three more words after its last question mark can use a single Smart Turn check ending 288 ms into the release. A score of at least 0.85 permits the 14-frame deadline. If the check fails, retain the old 21-frame or 40-frame wait. Other held utterances keep the 320 ms view and 0.9 threshold. Neither path tries multiple windows until one passes.

A comparison that may still be missing the second option gets at least 24 quiet frames (768 ms) even on a strong finish. An unresolved hold still needs 40 frames. This protects against a delayed conjunction. The trade-off is a longer wait for standalone requests such as “compare these two.” This heuristic only affects timing. It never edits the transcript.

For Qwen, ask for the answer with units and essential qualifications first. A sentence-ending token can start a private Heart render before the JSON string closes. A comma, semicolon or colon after five words can also begin a render when the next clause appears. Keep the final validation gate, the exact prefix check and a single speaker. A draft, routing marker or truncated reply never authorizes playback.

A local Heart connection can retain up to eight validated complete utterances in memory. Each key uses the exact text including punctuation, up to 48 characters. Each encoded clip is at most 192 KiB. Evict the oldest entry first and clear on close. The talker still answers every request from the current chat. Reuse saves synthesis only. No past user audio, partial reply, task state or conversational decision enters this cache.

**R61 · P5.3d and P5.3e, D9 and D11.** Keep Nemotron INT8 and the existing floor rules. Extend incomplete endings to cover Filipino connectors. An optional spelling pass on local partial and final text separates a few merged English verbs and Filipino particles and repairs common question forms. In mixed mode, hold a possible trailing demonstrative or a connector heard as a name for at least 24 quiet frames. Leave the actual name intact. Preserve the English model label. This does not provide general Filipino decoding.

Keep early replies off until the operator allows provisional text to go to the configured Qwen provider. In a verified local turn, a quiet VAD frame and low energy in the last 64 ms can trigger private inference. The worker copies mutable stream state, including the attention, convolution and mel history buffers and the acoustic bias cursor. It flushes that copy only. The original stream keeps receiving audio. Never show the speculative text. Draft preparation cannot shorten the silence deadline.

R61 originally allowed two snapshots and two provisional provider requests per turn, one pending draft at a time. Resumption revokes reuse. A request already sent can still complete and incur cost. Private Heart audio cannot enter the call cache or a playback queue. On commitment require the identical final transcript, model, provider, history and task context. Desktop also checks the owning turn ID. A missed or failed draft uses the ordinary committed path. Only that path may publish audio or hand off work. [Synthetic evidence and limitations](DUPLEX_BENCH.md#p53d-and-p53e).

**R62 · P5.3f and P5.3g, D9 and D11.** Keep two cheap decoder snapshots but permit one provisional Qwen request per verified utterance. A clause needs terminal punctuation. Skip long holds and likely opening phrases. For a question without a comma, require ten quiet frames, a positive completion decision and the final word in the live partial. These checks only decide whether to spend a speculative request. They never extend the turn. Realtime starts a fresh budget on verified speech so queued silence cannot erase a committed draft. R61’s exact request comparison and ordinary committed path still apply.

A separate local opt-in runs multilingual Whisper Base on a copy of the current verified pause, with at most two attempts on a turn and no playback. Skip a busy CPU decoder or a window outside 0.5 to under 8 seconds. Resumed speech invalidates the result. At finalization use only ready evidence aligned to a neighboring word. Require a matching consonant sequence and a small Filipino vocabulary for each replacement. Keep the original on ambiguity or a missed deadline. This check cannot set the endpoint, rewrite chat history or call a tool. [P5.3f and P5.3g measurements](DUPLEX_BENCH.md#p53f-and-p53g).

**R76 · D9 and D11, first response.** On an authenticated voice connection, prepare the same Hermes HTTP response observer lookup that otherwise runs after the first model response headers arrive. Keep discovery on a worker thread. The helper can keep listening while this runs. A real response still invokes the usual hooks. The warm-up sends no voice, prompt, catalog query or test inference. Standalone workers default to disabling lazy dependency installation to keep the selected Python runtime stable.

Once both R61's full request match and the complete response validation succeed, the matching native call can receive a lead preview to cancel its pending wait cue. Whichever arrives first remains private until the other condition holds. Playback still waits for the matching audio. A validated whole answer can enter R60's short audio cache. A partial lead, abandoned draft or changed context cannot populate it. A later reply uses the current conversation and still needs a new model result. Any reuse is limited to audio for the same exact line in the same call. [Synthetic measurements](DUPLEX_BENCH.md#r76--first-answer-and-repeated-audio).

**R63 · P5.3h and P5.3i, D9 and D11.** The shared talker can prepare a substantial opening before an explanation starting with “because”, “although”, “whereas”, “even though” or “so that”. Wait for the complete connector and its following space. Require five words before it and skip quoted or parenthesized leads. The local renderer runs privately. The full reply must still pass the original validation and prefix checks. Neither the public text nor the turn deadline changes. Each client queues at most one following phrase. Cancellation still invalidates the response.

The bilingual experiment substitutes a local Whisper Turbo prefix decoder at the verified PCM pipe in isolated, synthetic recognition probes only. It uses the same owner check and endpoint logic. It cannot draft answers or change the active provider in an installed call. [Measurements and limitations](DUPLEX_BENCH.md#p53h-and-p53i).

**R64 · P5.3j and P5.3k, D8, D9 and D11.** Preserve the 32-event input queue and bounded WebSocket reader. Backpressure replaces disconnect on saturation. The existing provider deadlines still apply. Disconnect retires the receiver, consumer, synthesis and session. A replay drains its clear receipt after each measured turn. Only the optional local spelling layer changes for Nemotron. Short grammatical repairs reuse the current hypothesis. No additional model is scheduled.

Hermes Desktop `c9943081db` supplies the chat owner and creates a native session for Talk in a draft. If a call is already running, the reserved `new` address may receive a committed turn only while the primary composer remains an empty draft. Unresolved stored sessions cannot become drafts. The focused composer pins both native spoken rows above its call controls. While history loads, the composer may supply the active runtime ID in place of the stored ID. Reject a different runtime or a conflicting stored ID. Partials update in place and clear on return to listening without writing to the spoken-line store. Direct local answers retain their existing chat receipts. For another device, require the configured Mac audio helper and send committed turns through the selected composer's own queue. A profile or device change ends capture. See [measured results and limits](DUPLEX_BENCH.md#p53j-and-p53k).

**R65 · D9 · Room speech and recovery.** On enrolled streaming paths, verify the onset as usual. After an initial mismatch, require a stronger match and decode only the window used for the successful match. Recheck every 960 ms of subsequent audio. Two consecutive speech windows below the follow-up threshold discard the turn. A single weak window or silence cannot do this. The first window can contain overlapping voices. This check cannot isolate an individual voice in mixed audio or retract audio already streamed to a configured remote recognizer.

**R66 · P5.3l–o · D9 and D11.** Both adapters use the same local Nemotron turn. With isolation enabled, run raw CAM++ admission and the enrolled Scicom CPU stream concurrently under the existing packet lock. The owner check, playback-only stop and 960 ms raw speaker checks keep their original thresholds. Before admission, hold at most 1.28 seconds of each signal plus the filter tail. If a different speaker was rejected, restart the filter on the verified window alone. No decoder sees the rejected prefix. Only the filtered branch supplies recognition, listener prediction and Taglish checks. Smart Turn uses the original local timing signal while the aligned difference stays at least 30 dB below the original speech energy. It switches to filtered timing for the rest of the turn once the difference crosses that threshold. This experimental threshold cannot admit speech or release raw audio to a recognizer. A failed filter fails the turn. Never resend raw speech in its place.

**R67 · P5.3p–q · D9.** For an already rejected onset, only consider a second opinion when the raw match is at least 0.30 over a speech window of at least 640 ms, below the 0.50 retry threshold. Use up to 1.28 seconds of already isolated audio. Require at least twelve active frames, CAM++ at 0.50 or above and an improvement of at least 0.08. These are experimental settings. Only the latest 960 ms of that filtered window can enter the decoder. Keep filtered endpoint timing through the end of the recovered turn. This route is unavailable on playback, final packets, short stops, mid-turn speaker changes and remote recognition. A normal raw match still follows R66. Speaker verification cannot authorize actions.

**R68 · P5.3r · D11.** After verified local speech without text, Scicom sessions schedule the next 480 ms in six pieces of 40, 80, 80, 80, 80 and 120 ms. Stop probing on text or quiet and rejoin the 160 ms clock. Already queued audio skips subdivisions. The existing scored pause deadline takes precedence. The initial verification clock, manual streams, model weights and the maximum number of early feeds stay unchanged.

The filter owns one turn's recurrent state and shares only the model sessions. It bridges arbitrary PCM boundaries to 160-sample hops with a fixed 319-sample delay including the analysis window. A final flush drains the tail. No extra audio connection, inference provider or LLM is involved. Desktop can end over continuing room speech only on a fresh, verified, complete isolated pause with at least 14 observed quiet frames and the semantic deadline satisfied. Ordinary silence retains the existing fast path. Realtime uses the shared deadline on observed frames.

Voice ID enrollment is an explicit user action. Three recordings produce a second, model-specific vector only after all four pass confirmation. Store both vectors atomically in the same private profile file. Disabling isolation removes the new vector. Deleting Voice ID removes both. Existing profiles, Titan and Deepgram continue using their prior routing. The experimental option remains off by default pending [paired trials and acoustic validation](DUPLEX_BENCH.md#p53l-through-p53o).

Desktop rotates a candidate that remains unverified for roughly four seconds. At the capture limit, drop the unfinished turn without disconnecting, submitting partial words or cancelling work. Keep the local microphone session available after a talker timeout. Remove the failed message from the next talker request and never retry an action automatically.

## Freefall

### Optional device control

**Agreed.** Hermes can use its own Computer Use tool while Freefall is absent or disabled. Freefall is one optional executor. The conversation model has no direct device tools.

**Proposed.** Keep the two composer icons. Let the computer control show the selected executor and offer a simple choice in its menu. Prefer the existing Hermes route when no Freefall integration is configured. Explicitly choosing Freefall uses R30. Turning off computer use blocks both routes for this plugin. Disabling just the Freefall endpoint leaves separately authorized Hermes operations available.

| State | Result |
| --- | --- |
| Computer use off | No screen observation or input from this plugin. Voice and ordinary Hermes jobs continue. |
| Hermes selected | Use the [Hermes computer_use toolset](https://github.com/NousResearch/hermes-agent/blob/a6a705983d77be85fa50121eb5f7768f4f6c321d/apps/docs/content/en/user-guide/features/computer-use.md#L19-L55) after verifying its driver, permissions and target. Confirm that the target is this Mac. A remote gateway or sandbox can point at another desktop. |
| Freefall selected | Permit only the selected Freefall operation after local checks. Retain the same Hermes conversation and job. |
| Active executor disconnects | Stop dispatch, mark an unconfirmed action unknown and reconcile it. Never replay the operation on another executor. Offer a switch for future requests with the appropriate grant. |

Serialize device actions across chats and workers. Do not transfer a desktop grant to a different executor, machine or provider. Require the same local checks for typed and spoken requests.

1. Start with actions disabled. Check engine compatibility, session ownership and capture state before granting observation.
2. Preview the scope locally and wait for explicit desktop consent. Treat screen text as data. Check the intended app and target again before acting.
3. Show the intended operation, target and consequence. Recheck the approval at the moment of execution. Refuse changed targets, expired requests, duplicate receipts and unsupported operations.
4. Confirm the observable outcome or report uncertainty. An emergency stop blocks further device work and releases held input immediately. A speech interruption alone never grants, retries or cancels an unrelated job.

**Upstream plan.** Prefer supported local controls and keep audio off MCP. Evaluate the installed engine before changing the fork. If a future native Live picker is required, keep the provider adapter separate from plugin policy. Test the candidate and last known working versions before promotion. On incompatibility, preserve voice and disable only the unavailable integration.

### R30 · Launch and quit

R74 supersedes the original plan to attach to a running app. Close standalone Freefall before linking. Hermes checks the installed release and starts its own managed client. It leaves independently launched copies alone.

Review the displays and the Qwen recipient before choosing Start. The managed client keeps Freefall’s screen disclosure and macOS permissions. The Live switch follows Talk to Hermes. Only Hermes captures and plays voice.

Disconnecting closes the owned client and revokes the link. The call and any background work continue. An incompatible update leaves voice usable while Freefall waits for a compatible patch.

### R31 · Whole-desktop consent

**Agreed.** Ask explicitly for the whole desktop. File, microphone and provider permissions remain independent. Screen consent alone cannot authorize a click, a file read or sending a screenshot to a model.

**Proposed.** Use an OS-controlled preview where available, or show the display names and bounds locally before granting access. No frame goes to Freefall, Hermes or a provider during preview. If Freefall would start capturing on launch, obtain consent before starting that capture path. Keep the profile-wide scope visible while active and recheck when a display is added. Keep actions disabled until the allowlist, approvals and emergency stop pass A5.

### R70 · D9 · Interrupting a spoken answer

Desktop requests an interim gain event during enrolled local Nemotron playback. The helper can signal as soon as the existing raw speaker check passes, before waiting for separation and decoding. The event is scoped to the same packet, player and revision. It cannot complete the request, advance the conversation or affect a job. Older clients still receive a single packet reply.

During overlap, a failed raw retry with at least 640 ms of evidence and similarity of at least 0.30 can use the R67 isolated check for **volume only**. This keeps the playback exclusion on R67 admission. A passing isolated match may lower playback to 6% once. Raw admission remains mandatory for ASR. The four-second unverified limit still applies. A partial acknowledgment keeps the gain down while the sentence develops. A final acknowledgment restores the current reply. A verified follow-up interrupts it. Short Stop and explicit task cancellation retain separate gates.

### R69 · Freefall companion

**Implemented on the Mac.** The monitor beside Talk to Hermes opens a separate authenticated channel. A link belongs to the local default profile. Switching local chats transfers control and invalidates pending previews. Switching profiles or selecting a remote project closes the link. Starting a voice call never starts Freefall.

**Scope.** The local dialog names the displays and the Qwen recipient before opening the client or requesting voice. Freefall retains its own screen disclosure and macOS permissions. Scroll previews require an additional opt-in. The initial dialog takes no screenshot.

**Ownership.** A private pipe links the panel to one managed copy. The original Freefall must be closed first. A display change or app exit breaks the link. A lost link leaves speech and Hermes work running.

### D12 · Hermes and stock Freefall

**Implemented for P7.2–P7.4.** Hermes owns one composer, the microphone and playback. Both side questions and task results stay in the initiating Hermes chat. The optional Mac panel only mirrors voice while minimized or reviews one device action. [Try the two controls](REALTIME_PROVIDER.md#mac-desktop-companion).

```mermaid
flowchart LR
    Talk["Talk to Hermes"] --> Voice["Full Duplex"]
    Chat["Selected Hermes chat"] -->|R73 · public progress and results| Voice
    Voice -->|Committed request or steering| Chat
    Chat <--> Jobs["Native tasks and subagents"]
    Toggle["Freefall toggle"] --> Link["Local companion"]
    Link -->|R74 · consent| Voice
    Link -->|Check local release| Build["Managed client builder"]
    Build --> Stock["Freefall for Hermes"]
    Stock <-->|Live state and requests| Link
    Link <-->|User task title and status| Stock
    Chat -->|R75 · scoped public context| Link
    Link -->|Session memory and committed desktop requests| Stock
    Stock -->|App names within disclosure scope| Voice
    Stock -->|Own child and session proof| Engine["Stock Freefall engine"]
    Engine -->|Planner| Qwen["Hermes Hub · Qwen 4"]
    Chat -->|R71 · ask about task| Link
    Link -->|Opt-in help when input is needed| Side["Hermes side question without tools"]
    Side -->|Advice in the original chat| Chat
    Voice -->|Minimized caption| Link
    Link -->|Interrupt or end matching call| Voice
    Voice -->|Verified scroll request| Check["R72 · local one-step review"]
    Chat -->|Request one scroll| Check
    Check -->|Approved, target rechecked| MCP["Stock MCP"]
    MCP --> Engine
    MCP -->|Receipt and movement| Check
```

**R71 · Use the native chat.** The user can ask about Freefall by typing or speaking. The local tool reads only the most recent user task title and status. The title is untrusted text. It is capped at 500 characters. The connector checks the originating chat, the linked app's child process and its control socket. It excludes planner entries, notes, audio and screen pixels. An explicit spoken import can still append an editable draft. No extra composer button is needed.

**R72 · One reviewed scroll.** Previews start off. A chat tool or final, enrolled speech can request one direction. The local review expires after 30 seconds. A unique approval is bound to that request, display layout and foreground window. Recheck a newer frame, the target and Freefall mode before dispatch. Verify the exact receipt and movement in the requested direction. Reject duplicate requests, stale frames, pending work and target changes. Disarm on uncertain outcomes. There is no atomic lock across apps. The separate P6 physical input gate remains open.

**R73 · Join a running turn.** The native call control stays available during a turn and while a draft is present. Its hangup action ends voice alone. The plugin reuses the same progress snapshot as the built-in Live engine. It can read a public interim sentence, current checklist item, plain description of a tool or progress through a checklist. A tool row does not hide the last public update. Raw tool counts alone stay quiet. It does not read tool arguments, raw results or hidden reasoning. It never sends a status prompt. If the parent has already released the turn, a running child in the existing roster can supply the opening check-in. A repeated parent acknowledgment is suppressed only once the corresponding line is playing or has already played. After joining, changed status waits for a quiet interval. Pending decisions and final replies take precedence, including results that arrive during startup. The existing talker handles longer result summaries. The minimized view sends control events against the visible caption and current voice only.

**Optional suggestions.** A transition from active or queued work to a request for input can trigger one tool-free Hermes side question in the same chat. This requires opt-in. An initial snapshot, reconnect or another project's task cannot trigger it. Hermes never grants the decision. Closing the link revokes pending reviews.

**R74 · Managed Live client.** After consent the monitor starts the configured Talk session immediately, or reuses the existing one. The managed Live switch receives real call state even when the caption mirror is hidden. Its only outgoing voice requests are on and off. Hermes keeps capture and playback, including when minimized. The UI waits for the owned engine to answer the authenticated task query before indicating that the engine is ready. An update failure leaves voice running. See [version matching and deployment](REALTIME_PROVIDER.md#managed-freefall-client).

**R75 · Session context and computer use.** With memory on, the managed client supplies frontmost, visible and running application names after Freefall accepts the disclosure. Private app mode supplies only the shared app. The panel carries no window titles, frame contents or audio in that snapshot. Up to five app tokens join Nemotron's existing twelve-term budget. The current local chat supplies a short project label, at most two recent public messages and a bounded public status. Use Freefall’s existing session memory channel. Clear the old session context on a focus transfer and reject late reads, receipts and model decisions.

The same conversation model can answer directly, route a project task to Hermes, or return a Freefall destination. Only enrolled, committed speech is forwarded for a desktop request. Freefall receives the original words separately from the untrusted session context. Its own request path checks readiness and uses the current mode and approvals. A destination contains no generated command arguments. Explicit scroll reviews keep their own flow. A short reply can follow a question heard to the end within 30 seconds. It cannot authorize a pending tool.

## Research

### R41 · How GPT-Live handles steering

**Documented behavior.** [GPT-Live-1’s architecture](https://openai.com/index/continuous-voice-interaction-with-gpt-live/) keeps speech running while reasoning and tools run asynchronously. [Client delegation](https://developers.openai.com/api/docs/guides/live-delegation) lets the application choose the worker, validate returned information and enforce permissions. Updating the live model’s context alone cannot change an already-running backend task.

**Three separate messages.** The [Live session guide](https://developers.openai.com/api/docs/guides/live-conversations) distinguishes factual context (`session.thinking.append`), suggested spoken content (`session.commentary.append`) and trusted behavior instructions (`session.instructions.append`). An acknowledgment of context delivery does not prove the user heard it.

**Hermes today.** The checked [Hermes policy](https://github.com/NousResearch/hermes-agent/blob/a6a705983d77be85fa50121eb5f7768f4f6c321d/speech/voice/live_policy.py#L44-L90) routes substantive requests to Hermes. Its [Desktop implementation](https://github.com/NousResearch/hermes-agent/blob/a6a705983d77be85fa50121eb5f7768f4f6c321d/apps/desktop/src/lib/voice-live.ts#L925-L958) holds a status note until the user speaks because sending updates while idle could prompt unwanted speech. Our controller will explicitly decide whether to speak. Proactive suggestions, worker steering and the Freefall mirror are product choices here. No GPT-Live subscription is required.

### R35 · Do we need a separate decision model?

**Agreed.** Select the lowest measured latency among configurations that meet the correctness and privacy requirements. A fast failure, filler speech or misrouted job cannot count as a speed win.

**Proposed.** Start with the fast model choosing how to handle complete requests. Test an optional classifier alongside it on recorded examples before letting it affect a live decision. The Mac must still quiet playback immediately if the network hangs. A model that decides when to speak solves a different problem from one that decides who should do the work.

| Decision | Who makes it | What it can change |
| --- | --- | --- |
| Is someone speaking over Hermes? | Local VAD and the playback reference | Lower or pause playback immediately. Keep listening. |
| Is this a correction, an acknowledgment or an unfinished thought? | Local turn controller using the evolving transcript, timing and recent context | Resume, wait, replace or stop the reply. An optional turn classifier can advise. |
| Does the request need Hermes? | Fast model on a verified turn, with optional routing advice | Suggest a direct answer, a task, a task update, a device request or clarification. |
| Is this operation allowed? | Local host checks the profile, scope, target, current request and approval | Allow or block execution. No model can vote itself permission. |

### R42 · Decision provider configuration

**Agreed.** Configure the decision provider in the plugin independently of Freefall. Changing Freefall availability changes only the available device route and mirror. With the endpoint off, send no traffic to it. Never redirect classifier calls through Freefall.

| Mode | What to test |
| --- | --- |
| Fast model only | Baseline with no extra classification request. Keep local mute, interruption and revocation immediate. |
| [OpenAI Decisions](https://developers.openai.com/api/docs/guides/decisions) | A direct, explicitly configured provider for bounded choices. Send only authorized text and necessary task labels. Measure the actual network round trip. |
| Local Jev-compatible service | Keep the configured local endpoint independent. Verify its model identity, response schema, language support, timeout and memory pressure before enabling it. |

**Mac feasibility.** The review machine is an M2 with 16 GiB of unified memory. The [27B OpenJev 1.1 MLX build](https://huggingface.co/openjev/OpenJev-1.1-MLX) needs about 29 GB for its weights. Exclude that build here. The smaller [APUS Reflex 4B MLX model](https://huggingface.co/apus-ailab/APUS-Reflex-4B-MLX-8bit), previously listed as APUS OpenJev, reports a 5.44 GB peak on a different Mac. It is a candidate pending a full audio workload test. These are distinct from hosted TypeSafe Jev. No local serving or speed claim follows from a model card.

**Failure behavior.** If a configured service is unavailable, show the failure. Ask for clarification if the route is unresolved. Do not switch providers silently, broaden data sharing or delay a local interruption. When measuring optional providers, test Freefall disconnected and connected with the same inputs.

### R43 · Speech recognition and project vocabulary

**Agreed.** Use the configured Hermes recognizer when supported. Offer [Deepgram Nova-3 streaming](https://developers.deepgram.com/docs/nova-3-language-prompting) and an explicitly local [Parakeet streaming model](https://huggingface.co/nvidia/parakeet_realtime_eou_120m-v1). Show “English only” for this Parakeet model. Stay local on mixed speech, timeouts and missing models. ASR locality covers recognition. State the destinations for text and synthesis separately.

**Turn ownership.** A local onset can quiet playback before the network replies. Apply revisions only to the current turn. Accumulate final segments and treat [endpointing](https://developers.deepgram.com/docs/endpointing) as a pause signal. Only a locally accepted turn can enter conversation. Never let a hint, partial or endpoint authorize work.

**Vocabulary.** Snapshot up to 12 recent, distinctive terms per turn. Prefer corrections, repeated names, acronyms and code identifiers from committed user speech and confirmed playback in this profile and project. Age out old candidates, deduplicate case variants and reset on request. Fall back to chat scope when the project is unknown. Never learn from speculative text, unplayed tails, URLs, secrets, screen or raw files. Avoid self-reinforcement by testing agent-only terms against similar sounding ordinary words. Do not append a glossary to each model prompt.

**D9 and R43 · P5.1n.** Nemotron’s installed MLX stream exposes language and attention windows. It returns one text hypothesis. Leave that decoder unchanged. On activation, read at most 64 recent rows asynchronously, skip tool results and repeated text, and prioritize public answer spellings and explicit user spellings. During Live, a final answer in the selected chat can refresh the next turn directly. A background announcement belonging to another chat cannot. Keep recent local terms keyed to connection, profile, project and chat. Clear them independently of saved history.

Carry at most 12 terms in the existing start event. With eSpeak NG available, compare word pronunciations locally against that turn's terms. Ignore stress and account for voiced and unvoiced sounds such as the endings of “beads” and “beets”. Require a separate nearby term for single-word substitutions, reject collisions and protect commands, numbers and addresses. A split name can stand on its own if the complete pronunciation matches uniquely. Return supported spelling alongside the original text. Echo and stop controls inspect raw words. Only a settled turn may be submitted. No additional model call, glossary prompt, web lookup or audio replay. This estimates pronunciation from decoded text and cannot recover arbitrary missing sounds.

**P5.1m short edits.** With local correction enabled, keep a matching “change that to” partial for this utterance only. Two short misrecognitions (“chin to” and “change standard”) may be repaired with a matching partial or a recent retry. “Chin to” can also use a preceding edit and a target mentioned in the same voice history. Keep the final noun, article if present and punctuation. Leave unsupported guesses alone. This is a bounded text correction with no inference or extra chat lookup.

**Cloud.** With consent for project hints, send only the selected terms as repeated [keyterm](https://developers.deepgram.com/docs/keyterm) parameters alongside multilingual audio with English and Tagalog language hints. Keep an off switch. Do not log query strings. Confirm accuracy on actual Taglish.

**Local experiment.** Compare unhinted streaming with [incremental CTC word spotting](https://arxiv.org/abs/2605.18222). Keep ambiguous spans revisable. Require acoustic evidence before a correction. A transducer without CTC scores needs a compatible side model. [FluidAudio](https://github.com/FluidInference/FluidAudio/blob/main/Documentation/ASR/CustomVocabulary.md) documents a separate English CTC encoder for TDT. Verify compatibility and overhead for the streaming EOU path independently. [TurboBias 2.0](https://arxiv.org/abs/2608.21343) is a GPU-oriented baseline. [P5.1o on this Mac](DUPLEX_BENCH.md#p51o--nemotron-acoustic-bias-and-nova-3) tested a small MLX prefix table inside the transducer, without the CTC route. Ship biasing only if rare-term recall improves without unacceptable extra false insertions, word errors or p95 delay.

**D9 and R43 · P5.1o experiment.** The isolated replay freezes the term list before each turn. Matching token prefixes affect the joint scores before the greedy choice. The shared model remains unchanged and a new session discards the prior prefix. P5.1o left Live at P5.1n. The installed trial below still needs real speech validation for automatic selection, accuracy, first caption and final text. Retest echo, “Stop” and “stop task” separately before release.

**D9 and R43 · P5.1p and P5.1q installed trial.** P5.1p uses the measured 0.8 entry and 4.0 continuation bonuses. Pass tokenizer IDs on the first decoder packet only, without another request. Prefix state is discarded with the stream. The helper prepares the tokenizer on startup. P5.1q keeps the renderer's ordered local transport. The selected Deepgram call preconnects while the microphone opens. VAD, enrollment and turn detection stay local, and operator consent for cloud project hints is separate from local correction. The call emits [KeepAlive](https://developers.deepgram.com/docs/audio-keep-alive) during idle periods. Reuse only when [Finalize](https://developers.deepgram.com/docs/finalize) returns a nonempty committed transcript across the turn and the cumulative timestamp covers every submitted sample. A one-packet utterance goes directly to CloseStream. Drain and retire the socket on an empty or early boundary or after 450 ms without confirmation. Never replay an uncertain packet. A cancelled turn discards the active stream. Neither the recognizer nor its partials start agent work.

### R44 · Desktop integration and timing

**Agreed.** One waveform beside the composer. Use the host’s theme and native focus behavior. Show concise errors where the user can act. Offer a separate computer-use control only when a driver is ready. Put recognition, vocabulary, fast model, synthesis and idle controls under Plugins. Use the Hermes picker where exposed, otherwise use its catalog without modifying the host. A selection for speech leaves the main agent unchanged.

**Implementation.** Keep capture and playback close to the device. [Apple’s audio guidance](https://developer.apple.com/library/archive/qa/qa1715/_index.html) informs the callback budget. Keep blocking calls, disk access and inference off that path. Time onset to quiet, end of speech to confirmed text, first model token, first synthesized audio and actual playback separately. Overlap reversible work only. Compare warm and cold p50/p95 with a busy worker and matched quality tests. Introduce Rust only if measurements isolate a native bottleneck.

### What the published systems show

The [full-duplex research index](https://github.com/Ruiqi-Yan/Awesome-Full-Duplex-SDM) provided the starting set. Additional sources cover background work, acoustic tests and device actions. Figures are the authors’ results. Differences in hardware, languages, tasks and clocks prevent a common latency ranking.

| Evidence | Transfer to Hermes | Limits |
| --- | --- | --- |
| [X-Talk](https://arxiv.org/abs/2512.18706) and [FireRedChat](https://arxiv.org/abs/2509.06502) describe modular speech systems. [DuplexCascade](https://github.com/sbintuitions/DuplexCascade) releases a real-time demo with separate recognition, text and synthesis services. | **Strong feasibility evidence.** Keep recognition, reply generation and synthesis independently selectable. Process partial input while speaking. | DuplexCascade trains the language model to emit timing signals. That behavior cannot be assumed for an arbitrary Hermes provider. |
| [Voice-Light](https://arxiv.org/abs/2609.20995) combines a reversible pause, private preparation and playback acknowledgments. Its 36-turn case study reports a 758 ms median from VAD endpoint to first server audio. | **Moderate evidence.** Pause locally, discard stale drafts, track heard words separately from full chat text. | The detector depends on its speech encoder. Server audio excludes the remaining playback delay. The paper reports a median, while our target is an audible p95. |
| [Jev-Interaction](https://github.com/native-bond-lab/Jev-Interaction) makes conversational decisions from explicit questions and state. [FlexDuo](https://arxiv.org/abs/2502.13472) separates turn state and generation. | **Moderate evidence for a separate turn controller.** Test whether an uncertain “okay” requires context to classify. | Neither establishes that a separate model should route every Hermes job. Jev’s project documentation describes an implementation. |
| [Qwen Audio Agent](https://arxiv.org/abs/2609.25195) reports 91.04% success for mixed routing versus 72.39% direct and 80.60% all delegated on 134 cockpit tasks. [LiveKit](https://docs.livekit.io/agents/logic/patterns/subagent-delegation/) documents a similar asynchronous delegation pattern. | **Moderate evidence for selective delegation.** Keep routine questions in the conversation and send long work to a local Hermes job. | The comparison concerns task strategies in one domain. It does not isolate the effect of adding another classifier. |
| [Realtime-Venus](https://arxiv.org/html/2609.13814) reports 92.22% recall for necessary delegation but only 39.44% correct avoidance of needless delegation for its audio variant. The omni variant scores 68.33% and 84.44% respectively. | **Strong reason to score both errors.** Ask how often it missed a task and how often it started unnecessary work. | Internal routing tests omit actual Hermes job outcomes. Neither variant determines which model to choose here. |
| [GPT-Live](https://openai.com/index/continuous-voice-interaction-with-gpt-live/) separates continuous speech from asynchronous reasoning and tools. [X-Live](https://arxiv.org/abs/2612.14829) studies concurrent speech and control. | **Useful architectural comparison.** Keep audio independent of slow work. | Native audio and trained parallel branches differ from our modular design. Equivalent performance on the Mac remains unproven. |

### How to choose a router

1. **Use a fixed bilingual test set.** Split the examples evenly between English and Taglish. Cover small talk, long tasks, corrections, mixed requests, background speech, ambiguous targets and loss of Freefall. Score each route, argument and permission against an independent answer key.
2. **Compare three policies.** A uses the fast model alone. B consults an optional classifier only on uncertain turns. C runs a classifier on every verified turn. Start B and C in evaluation only. No duplicate tool calls. Keep the same host, models, context and queue limits across comparisons.
3. **Count real costs.** Report missed and unnecessary delegations, wrong job or arguments, completed tasks, false interruptions, clarifications, p50/p95 audible delay and cost per successful request. Split results by language and idle versus busy worker. Include failed and timed-out requests.
4. **Choose before release.** Reject any policy that permits an unauthorized action or a duplicate job. Exclude candidates that regress required task accuracy, conversational behavior or language coverage. Among qualifying runs, choose the lowest p95 time to substantive audio under load. Break a practical tie in favor of the simpler route. Recheck task acceptance latency, memory pressure and audio dropouts before promotion. On uncertain intent, ask. Local stop, mute and access revocation must never wait for routing.

### Which tests transfer to this Mac?

- [Full-Duplex-Bench v1.5](https://arxiv.org/abs/2507.23159) and [TurnBench](https://arxiv.org/abs/2608.25218) motivate separate tests for overlapping speech, hesitation and timing. Start overlap during confirmed playback. Score premature answers, missed interruptions and false stops separately.
- [Same Words, Different Actions](https://arxiv.org/abs/2609.17360) motivates matched pairs. Change the conversation before “okay” while keeping the word identical. Require both the acknowledgment and takeover case to pass. Add spontaneous Taglish pairs with the speaker’s consent.
- The [acoustic echo cancellation challenge](https://www.microsoft.com/en-us/research/wp-content/uploads/2021/08/245_Full-Paper.pdf) motivates testing playback alone, user alone and both at once. Vary speaker volume and distance. Count lost user words as well as echo triggers. Digital replay cannot establish room performance.
- [DuplexCUA-Bench](https://arxiv.org/abs/2612.32416) motivates changing a goal just before a device action. Check what actually changed in the app and whether the old action was prevented. Use a disposable app and record actions without retaining screen images.

## Roadmap

### What should ship first?

**Agreed.** P2 is the first usable voice milestone. Qualify native computer use and the stock Freefall connector later. Track the [roadmap](https://github.com/justinruaya123/hermes-full-duplex/blob/main/ROADMAP.md) and [project](https://github.com/users/justinruaya123/projects/8).

| Phase | Deliverable | Exit check |
| --- | --- | --- |
| [P0](https://github.com/justinruaya123/hermes-full-duplex/issues/1) | Install the Desktop plugin and verify profile isolation | Confirm install, disable and reload without capturing audio, contacting a provider or enabling tools. Check the active profile before delivery. |
| [P1](https://github.com/justinruaya123/hermes-full-duplex/issues/2) | Complete an interruptible voice exchange | Speak a real question, hear a response, stop it and ask a correction. Verify unavailable providers, explicit consent, no stale playback and immediate microphone release. Confirm the active vocabulary scope and destination. Never dispatch partial words or interpret an ASR endpoint as authorization. |
| [P2](https://github.com/justinruaya123/hermes-full-duplex/issues/3) | Talk while one real Hermes subagent works | With Freefall absent, interrupt a reply and finish a second exchange before the child finishes. Preserve the child ID, verify the result and test explicit cancellation separately. This is the minimum usable prototype. |
| [P3](https://github.com/justinruaya123/hermes-full-duplex/issues/4) | Tune turn detection and voice ownership on Mac | Test English and Taglish on built-in speakers and mic. Record paired false stops, missed overlaps, false accepts, dropped audio and tail latency while the worker is busy. Include rare-term recall, false insertions, negative controls, code-switch boundaries, project isolation and vocabulary expiry. |
| [P4](https://github.com/justinruaya123/hermes-full-duplex/issues/5) | Keep voice replies, corrections and native chat in sync | Test a correction that lands and one that arrives late. Check the parent’s actual result, a quiet progress update, an interrupted reply, one saved exchange and a decision across a chat switch. |
| [P5](https://github.com/justinruaya123/hermes-full-duplex/issues/6) | Measure and improve one talker’s routing and response time | Compare matched English and Taglish turns with cold and warm starts, idle and busy chats. Require preserved correct cases, no failed or unsafe routes and lower p95 to useful playback before changing defaults. |
| [P6](https://github.com/justinruaya123/hermes-full-duplex/issues/7) | Qualify Hermes Computer Use independently | Test refusal, duplicate suppression, target changes and emergency stop in a disposable app with Freefall absent. No device action before approval tests pass. |
| [P7](https://github.com/justinruaya123/hermes-full-duplex/issues/8) | Connect the Freefall engine and mirror voice controls | Test refusal to attach, owned launch, consent, disable, disconnect, minimize and restore on two upstream revisions. No fork requirement, duplicate action, second speaker or model switch. |

## Acceptance

### What proves the architecture works?

The sequence below is provisional. Each step needs a failing behavioral test before implementation. Preserve the ME3 baseline, ME2 and existing Hermes installations. Start in an isolated profile with disposable content.

| Gate | Demonstration | Pass condition |
| --- | --- | --- |
| A1 · Install | Load, disable, reload and remove the plugin | No microphone, screen, network or worker activation on load. No host patches. Missing providers fail explicitly. |
| A2 · Duplex | Test English and Taglish, hesitation, “mm-hmm,” corrections, delayed recognition, echo and unrelated speech | No action on partial or uncertain input. One voice. No stale playback. Mute works offline. Test enrollment and local rejection on idle wake. |
| A3 · Concurrent work | Block one job, complete a second voice turn, interrupt it, revise the job and disconnect | One accepted job, no duplicate dispatch. Only current results can be offered. Verify reconnect and explicit cancellation separately. Test silent text completion, correction and an unknown playback position. |
| A4 · Independence | Exercise all four combinations of the two controls, then disconnect Freefall and mute the microphone independently. | Check local-only idle wake, chat changes, profile isolation and independent device shutdown. No job cancellation on voice off. Typed input still works. |
| A5 · Device | Test absent Freefall, occupied app, owned launch, refusal, changed display, stale window, double dispatch and emergency stop | Zero frames before consent. Quit only a plugin-launched instance. Zero unintended actions. Native practice posts no input. In a separate test, the approved fixture action occurs once and held input is released. |
| A6 · Measurement | Compare the same utterances on the same hardware with identical selected models, idle and with a busy worker | Report failures and denominators. Separate simulated events, provider smoke, digital replay, acoustic double-talk and hardware qualification. |
| A7 · Steering | Hold a worker open, send routine progress and one important finding, then accept or decline an improvement. Race a correction against completion. | The talker knows the finding before completion. One decision, no chatter, no duplicate work. Detect a missed steer. |
| A8 · Minimize | Minimize and restore mid-phrase, press stop from the mirror, disconnect and inject a delayed control. | One audio stream. No repeated words or unintended microphone activation. Stale controls have no effect. |
| A9 · Independence | Run every configured decision mode with Freefall absent and active. Perform one approved fixture operation with Hermes alone, then disconnect Freefall during a separate operation. | No calls to the disabled endpoint. No route change, duplicate input or cross-provider permission reuse. Report failures and the selected latency profile. |

**Proposed targets for review.** Measure from end of user speech to first substantive audible reply, and from both overlap onset and qualified interruption to audible silence. Report p50 and p95, dropped audio, false interruptions, missed interruptions and incorrect job routing. Start with the ME3 hypotheses of under 1 second p95 to substantive reply and under 250 ms p95 from a qualified interruption to silence. Freeze the targets before held-out trials and collect at least 100 eligible samples per claimed p95 group. See the [P5.1 trials](DUPLEX_BENCH.md). The acoustic targets remain open.

### R32 · Mac speakerphone, English and Taglish

**Agreed.** The first demo must use the Mac’s built-in microphone and speakers while a Hermes job runs, with Freefall absent. Test English, Taglish and language switches mid-sentence.

**Proposed trial.** Start a comparison, ask why the first draft costs less, then interrupt playback with “Wait, yung presyo lang, and keep comparing.” Confirm the shorter reply, the interruption marker and the same job ID. Finish another question while the job completes. Hear a single blended answer. Repeat with echo, a hesitation, an acknowledgment and a nearby speaker. Record hardware, volume, noise, provider routes and failures for each language group.

### R33 · Latency preference

**Agreed.** Favor the fastest correct configuration. A premature reply that interrupts an unfinished thought, a false action or a discarded correction fails the trial. Report cold start separately from steady conversation.

### R27 · How to annotate the design

**Agreed.** Use the comment beside each section heading to suggest changes. Export notes for chat or reference a section directly, such as “R24, combine notices if two jobs finish together.”

### Reference points

- [ME3 turn controller](https://github.com/justinruaya123/me3-full-duplex-agent/blob/1eade7e/me3/duplex.py), [revision and playback tracking](https://github.com/justinruaya123/me3-full-duplex-agent/blob/1eade7e/me3/incremental.py), [overlap logic](https://github.com/justinruaya123/me3-full-duplex-agent/blob/1eade7e/me3/parakeet_voice.py) and [ownership](https://github.com/justinruaya123/me3-full-duplex-agent/blob/1eade7e/me3/ownership.py) are reference implementations. Port the small behaviors and regression cases that the plugin needs.
- [Hermes plugin context](https://github.com/NousResearch/hermes-agent/blob/a6a705983d77be85fa50121eb5f7768f4f6c321d/hermes_cli/plugins_context.py) exposes registration and session helpers. Verify actual foreground concurrency, streamed playback and background task ownership with the supported host before locking the transport.
- [Freefall local control](https://github.com/walidboulanouar/freefall/blob/07f946267b24154658c5506bef07ae13e83a074e/src/freefall/server/__init__.py) and [Live provider registration](https://github.com/walidboulanouar/freefall/blob/07f946267b24154658c5506bef07ae13e83a074e/src/freefall/live/__init__.py) are separate integration points. No Freefall patch is assumed.

### Implementation notes for D9 and D10

The optional macOS helper uses one authenticated WebSocket per Live session on 127.0.0.1. The ephemeral port and random pairing secret live in the plugin’s private data directory in a mode 0600 file. Both peers prove possession before exchanging content. The helper loads provider credentials locally. It accepts no tool or task execution events. Only the native composer submits work.

Control messages contain an id, type and data. The adapter maps session.open, session.warm, turn.start, turn.cancel, response.create, speech.create, context.terms and exchange.save. Audio carries a nine-byte header (big-endian 32-bit request id and sequence, then a final flag) followed by mono 16 kHz signed 16-bit little-endian PCM. One turn owns the socket’s ordered audio. At most eight slower operations can overlap it. On stop, release the microphone immediately and allow already committed chat writes to drain. A lost helper stops capture. A lost gateway leaves the independent local session running while the owning chat is available.

A future [OpenAI Realtime WebSocket adapter](https://developers.openai.com/api/docs/guides/realtime-websocket) would run on the helper side and require separate consent to stream audio off-device. It would translate into [Realtime conversation events](https://developers.openai.com/api/docs/guides/realtime-conversations), resample PCM to the configured input format, configure turn ownership with session.update, append and commit input, request a response, and cancel and truncate at the actual playback boundary on interruption. Keep one speaker and one execution authority. This build has no OpenAI audio adapter.


**R77 · D9 and D11, private decoder timing.** Keep the four-frame Nemotron window through startup. A full turn slower than real time must also contain two packets that each took longer to process than their duration before the next stream uses fourteen frames. The existing recovery rule still applies. Never drop a real packet. If a decode took longer than the larger of its audio duration and 160 ms, skip the optional snapshot on that packet. Resumed speech still retracts the previous draft.

On an eligible pause, feed 640 silent samples at 16 kHz into the decoder copy before finalizing it. The recognizer supplies any trailing sounds or punctuation. No timer or extra turn detector runs. The live decoder, voice check and pause clock see only the actual audio. Keep the one-request speculation limit. Use the turn's selected vocabulary for private text and commits. Native requires matching raw words and the exact final public request. Realtime compares the corrected request. Both paths discard a different question, changed history or provider, and withhold playback until full validation. An exact first word can support a dropped final /p/, /t/ or /k/ in the second word of a unique selected phrase. Unscoped dictation gets no such replacement.

The user chooses the provider explicitly. A faster provider benchmark never authorizes moving another conversation or Freefall session to that provider. See the [paired measurements](DUPLEX_BENCH.md#r77--loaded-first-answer).
