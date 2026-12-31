# Optional SCL-Titan speech recognition

The default is Nemotron MLX on the Mac. To use the GPU host, select a running SCL-Titan model under **Settings → Plugins → Full Duplex → Recognition**, save, and open a new call. The default profile needs a saved talker, Voice ID, the local helper and Heart or macOS speech. End a call before switching endpoints.

Voice ID gates the start of each turn locally. Once matched, the worker receives the buffered onset and subsequent 16 kHz mono PCM until the turn ends. This includes surrounding sound within the accepted turn. Voice ID does not continuously separate speakers. The Mac keeps enrollment, endpoint decisions, cancellation and speech output. The server receives no chat, task or tool credentials. The same local spelling pass can run on the returned transcript. Project vocabulary stays on the Mac by default.

**Opt-in project hints.** Enable local correction and the separate sharing checkbox for a Titan transducer. Realtime operators can set `DUPLEX_TITAN_HINTS=1` before launch. A client prompt alone cannot enable sharing. Once Voice ID passes, the start message can include two selected name pairs and six individual names. These are plain words visible to the chosen server. Secret-like terms and common command words are filtered, but this cannot identify all sensitive names. Leave it off for private projects. A fresh NeMo boosting graph biases decoding for that utterance. Whisper is excluded. The Mac still reconciles spelling. There is no additional language model request.

## Check Mac and Titan

From the default local profile, open Full Duplex settings and choose **Check Mac and Titan** under Recognition with Live idle. This optional check uses the authenticated helper. It does not start a call, capture sound, send project terms, switch the GPU worker or save any setting. Start your next call as usual. Change Recognition yourself if you want to use the suggested model.

On this Mac, the check reads memory pressure and the median of three system-wide GPU utilization samples 150 ms apart. A warning or critical memory level, a GPU median of at least 85%, or an unavailable local Nemotron can prompt a suggestion for a reachable worker. These are trial thresholds. A missing measurement stays unknown. A brief system-wide reading cannot establish which application is responsible.

Titan checks require an enrolled voice and local speaker verification support. They use the same operator endpoints and authentication as the recognizer. Each probe has a 1.5 s handshake budget. A busy or slow server can appear unavailable. The check uses the helper’s exclusive voice slot briefly. It skips remote inference and never falls back to a vendor.

## Select a worker

| Desktop choice | Realtime server setting | Local port | Implementation |
| --- | --- | ---: | --- |
| Parakeet Realtime EOU | `titan-eou` | 19161 | NeMo streaming, local Smart Turn retains the floor |
| Parakeet Unified | `titan-unified` | 19160 | Buffered RNN-T with 240 ms lookahead |
| Nemotron 3.5 | `titan-nemotron` | 19162 | NeMo cache-aware streaming with English prompt |
| Whisper Turbo | `titan-whisper` | 19163 | Rolling 800 ms snapshots plus a final pass |

For the [Realtime adapter](REALTIME_PROVIDER.md), set `DUPLEX_ASR=titan-eou` in the process environment before launch. The server checks the endpoint and announces the selected recognizer. Leave the variable unset for local Nemotron. Clients cannot change the configured worker through a prompt or session event. A lost connection fails the affected turn. No fallback provider receives the audio.

The local helper reads an optional operator file at `~/.hermes/voice/titan/endpoints.json`. Keys match the table. Each omitted key uses its loopback port and the ME3 v1 path. This example moves EOU to a different SSH-forwarded port.

```json
{"titan-eou":"ws://127.0.0.1:29161/v1/asr/stream"}
```

Use a verified WSS endpoint or a private loopback SSH forward. Configure only endpoints you control. The helper uses the same private bearer token for all four endpoints. Store it outside the checkout at `~/.hermes/voice/titan/token` with mode 0600. The handshake checks version, model and sample rate before audio. Redirects, URL credentials and query strings are rejected.

## Reconnect the existing trial

Ubuntu under WSL runs one user service. It starts when the user manager starts. A Windows reboot can require starting Ubuntu and reconnecting the Mac tunnel. The worker binds only to loopback. Automatic failure recovery is bounded to avoid a restart loop. A broken turn is discarded. Reopen the call after an endpoint failure.

On **Ubuntu**, end the voice session first. The health probe briefly occupies the single connection.

```sh
cd ~/hermes-asr
py="$HOME/me3-parakeet-20261120/nemo-speech/.venv/bin/python"
systemctl --user status hermes-titan
"$py" titan_control.py health
"$py" titan_control.py switch nemotron
"$py" titan_control.py switch eou
```

The other names are `unified` and `whisper`. Switching checks for an established session, the checkpoint and interpreter, 5 GiB free on both C and the WSL filesystem, 3 GiB available RAM and 3 GiB free GPU memory. These are conservative checks for this machine. The launcher replaces the selected name atomically. A failed authenticated readiness check triggers a restart of the previous selection. Check the unit if that also fails. An explicit switch resets the systemd restart count. The client selector never starts a process on Titan.

From the Mac, check the operator-owned SSH connection first. If the tunnel is absent, re-establish the required forwards. Use a configured, trusted SSH alias.

```sh
socket="$HOME/.hermes/voice/titan/tunnel"
ssh -S "$socket" -O check SCL-Titan
# Run only when the check reports no active master.
ssh -fNT -M -S "$socket" -o BatchMode=yes -o ExitOnForwardFailure=yes \
  -o ServerAliveInterval=30 -o ServerAliveCountMax=3 \
  -L 127.0.0.1:19160:127.0.0.1:19160 -L 127.0.0.1:19161:127.0.0.1:19161 \
  -L 127.0.0.1:19162:127.0.0.1:19162 -L 127.0.0.1:19163:127.0.0.1:19163 SCL-Titan
```

Close only that tunnel with `ssh -S "$socket" -O exit SCL-Titan`. The Windows SSH host forwards loopback to the WSL listeners. No public ports or firewall changes are needed.

## Worker dependencies

[GPU worker](../integrations/titan_asr.py) runs from a private directory containing a matching `token` file. The worker contains the streaming protocol and decoder. It has no dependency on the Windows project checkout. Copy `integrations/titan_asr.py` and `integrations/titan_control.py` into `~/hermes-asr`, install [the launcher](../integrations/titan-worker.sh) there as `run` with mode 0700, and install [the unit](../integrations/hermes-titan.service) under `~/.config/systemd/user/`. Set up the local checkpoints and Python environments referenced by the launcher. On first setup, create a private `active` file containing `eou`, run `systemctl --user daemon-reload` and then `systemctl --user enable --now hermes-titan`. The invocation is `python titan_asr.py NAME CHECKPOINT PORT`. Use the local NeMo Speech environment for the three RNN-T models and faster-whisper with CUDA for the Whisper directory. The trial used NeMo Speech revision `c294b0b`, PyTorch 2.12.0+cu132 and websockets 15.0.1. Keep the token out of arguments, logs and Git.

The test reused Parakeet Unified and Whisper Large v3 Turbo on Titan. Two NVIDIA checkpoints were added and verified against the repository LFS SHA-256 before loading.

| Checkpoint | SHA-256 |
| --- | --- |
| [Parakeet EOU 120M](https://huggingface.co/nvidia/parakeet_realtime_eou_120m-v1/tree/a7e2b4629593dce0ec19f600e00e9904353fda2d) | `6603a22a53b7c1a4bac4736cb24628fb568a7102ba931a28c799e2e72f109893` |
| [Nemotron 3.5 Streaming 0.6B](https://huggingface.co/nvidia/nemotron-3.5-asr-streaming-0.6b/tree/ea30d66debe3740a08b573244286791d423d6b3e) | `210214ed94039bf6bfbb9a047c7fa289628db75b103e2bf6381fa78285436a74` |

## Synthetic GPU comparison

In the earlier P5.2f trial all four models were resident on the RTX 4080 SUPER. Requests ran sequentially through the SSH tunnel. The Mac sent six synthetic English clips at speech rate to each model. The first partial column measures the first nonempty result observed at a 160 ms poll boundary, including 320 ms initial silence. Flush measures end request to final text. The test bypasses Voice ID, local Smart Turn, correction, the talker and TTS. These are transport and worker measurements.

| Worker | Median first partial | Median flush | Exact sentences |
| --- | ---: | ---: | ---: |
| Parakeet Realtime EOU | 962.5 ms | 151 ms | 3/6 |
| Whisper Turbo rolling | 1,042 ms | 163 ms | 4/6 |
| Nemotron 3.5 | 1,122.5 ms | 90 ms | 4/6 |
| Parakeet Unified | 1,441.5 ms | 105.5 ms | 3/6 |

[Per-clip results](titan-results.csv) compare whole sentences ignoring case and punctuation, with canonical references for “Bok Choy”, “Redis Cache”, “MLX” and “ASR”. Directly recognized project names still need work. The separate end-to-end controller smoke used EOU with temporary synthetic enrollment. Both paths committed four of four Samantha clips, corrected “Compare Redis Cache and Bok Choy”, recognized “Change that to a vegetable” and rejected Daniel. Native returned “beads” for “beats” on the cash-price control.

After [generating synthetic clips](DUPLEX_BENCH.md#p52d-context-and-listener-replay), test a running endpoint with these commands. No real microphone or speaker is used.

```sh
"$HERMES_PYTHON" -m experiments.titan_replay .review/probe --models titan-eou
"$HERMES_PYTHON" -m experiments.context_replay native .review/probe --ws "$WS_WRAPPER" --asr titan-eou --cases banana context negative edit other
"$HERMES_PYTHON" -m experiments.context_replay realtime .review/probe --asr titan-eou --cases banana context negative edit other
```

## P5.2i single-worker trial

The host had 140 GiB free on the physical Windows volume. The Ubuntu virtual filesystem reported 831 GiB free. Growth is constrained by the physical volume. The four workers each passed an authenticated handshake and three paced synthetic utterances in sequence. Switching back to EOU initially exceeded the service start limit. Resetting the retry budget on an explicit switch restored selection. The [matched workload replay](DUPLEX_BENCH.md#p52g-through-p52i) measures the voice clients separately from direct worker timings.
