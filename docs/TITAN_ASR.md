# Optional SCL-Titan speech recognition

The default is Nemotron MLX on the Mac. To use the GPU host, select a running SCL-Titan model under **Settings → Plugins → Full Duplex → Recognition**, save, and open a new call. The default profile needs a saved talker, Voice ID, the local helper and Heart or macOS speech. End a call before switching endpoints.

Voice ID gates the start of each turn locally. Once matched, the worker receives the buffered onset and subsequent 16 kHz mono PCM until the turn ends. This includes surrounding sound within the accepted turn. Voice ID does not continuously separate speakers. The Mac keeps enrollment, project vocabulary, endpoint decisions, cancellation and speech output. The server receives no chat, task or tool credentials. The same local spelling pass can run on the returned transcript. The remote models do not receive the MLX decoder hints.

## Select a worker

| Desktop choice | Realtime server setting | Local port | Implementation |
| --- | --- | ---: | --- |
| Parakeet Realtime EOU | `titan-eou` | 19161 | NeMo streaming, local Smart Turn retains the floor |
| Parakeet Unified | `titan-unified` | 19160 | Existing ME3 buffered RNN-T worker |
| Nemotron 3.5 | `titan-nemotron` | 19162 | NeMo cache-aware streaming with English prompt |
| Whisper Turbo | `titan-whisper` | 19163 | Rolling 800 ms snapshots plus a final pass |

For the [Realtime adapter](REALTIME_PROVIDER.md), set `DUPLEX_ASR=titan-eou` in the process environment before launch. The server checks the endpoint and announces the selected recognizer. Leave the variable unset for local Nemotron. Clients cannot change the configured worker through a prompt or session event. A lost connection fails the affected turn. No fallback provider receives the audio.

The local helper reads an optional operator file at `~/.hermes/voice/titan/endpoints.json`. Keys match the table. Each omitted key uses its loopback port and the ME3 v1 path. This example moves EOU to a different SSH-forwarded port.

```json
{"titan-eou":"ws://127.0.0.1:29161/v1/asr/stream"}
```

Use a verified WSS endpoint or a private loopback SSH forward. Configure only endpoints you control. The helper uses the same private bearer token for all four endpoints. Store it outside the checkout at `~/.hermes/voice/titan/token` with mode 0600. The handshake checks version, model and sample rate before audio. Redirects, URL credentials and query strings are rejected.

## Reconnect the existing trial

The trial uses transient user services on Ubuntu under WSL. The Mac tunnel and services do not restart automatically on reboot. The staged launcher `~/hermes-asr/run` uses the existing ME3 checkout and individual virtual environments. Run these commands on **Ubuntu** to inspect or restart EOU. Start only a stopped unit.

```sh
cd ~/hermes-asr
systemctl --user is-active hermes-asr-eou
systemd-run --user --unit=hermes-asr-eou --collect "$PWD/run" eou
```

Other launcher arguments are `unified`, `nemotron` and `whisper`. Use matching service names. Stop a worker with `systemctl --user stop hermes-asr-eou`. Keep a single model resident on the tested host until it has more free disk and RAM headroom. Concurrent loads caused substantial WSL paging.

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

[GPU worker](../integrations/titan_asr.py) runs from a private directory containing a matching `token` file. Put ME3's `asr-stream` directory on the worker's `PYTHONPATH` for its existing `server`, `protocol`, `decoder` and `chunking` modules. The invocation is `python titan_asr.py NAME CHECKPOINT PORT`. Use the local NeMo Speech environment for the three RNN-T models and faster-whisper with CUDA for the Whisper directory. The trial used NeMo Speech revision `c294b0b`, PyTorch 2.12.0+cu132 and websockets 15.0.1. Keep the token out of arguments, logs and Git.

The test reused Parakeet Unified and Whisper Large v3 Turbo on Titan. Two NVIDIA checkpoints were added and verified against the repository LFS SHA-256 before loading.

| Checkpoint | SHA-256 |
| --- | --- |
| [Parakeet EOU 120M](https://huggingface.co/nvidia/parakeet_realtime_eou_120m-v1/tree/a7e2b4629593dce0ec19f600e00e9904353fda2d) | `6603a22a53b7c1a4bac4736cb24628fb568a7102ba931a28c799e2e72f109893` |
| [Nemotron 3.5 Streaming 0.6B](https://huggingface.co/nvidia/nemotron-3.5-asr-streaming-0.6b/tree/ea30d66debe3740a08b573244286791d423d6b3e) | `210214ed94039bf6bfbb9a047c7fa289628db75b103e2bf6381fa78285436a74` |

## Synthetic GPU comparison

All four models were resident on the RTX 4080 SUPER. Requests ran sequentially through the SSH tunnel. The Mac sent six synthetic English clips at speech rate to each model. The first partial column measures the first nonempty result observed at a 160 ms poll boundary, including 320 ms initial silence. Flush measures end request to final text. The test bypasses Voice ID, local Smart Turn, correction, the talker and TTS. These are transport and worker measurements.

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
