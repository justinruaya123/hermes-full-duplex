#!/bin/bash
set -eu
cd "$HOME/hermes-asr"
export TMPDIR=/dev/shm OMP_NUM_THREADS=2 HF_HUB_OFFLINE=1 PYTHONUNBUFFERED=1
unset PYTHONPATH
nemo=${NEMO_ROOT:-$HOME/me3-parakeet-20261120}
bmo=${WHISPER_ROOT:-$HOME/bmo-hailo8-20261203}
py=$nemo/nemo-speech/.venv/bin/python
name=$(cat active)
if [ "${1:-}" = check ]; then name=$2; fi
case "$name" in
  unified) model=$nemo/parakeet-assets/parakeet-unified-en-0.6b.nemo; port=19160;;
  eou) model=models/parakeet_realtime_eou_120m-v1.nemo; port=19161;;
  nemotron) model=models/nemotron-3.5-asr-streaming-0.6b.nemo; port=19162;;
  whisper)
    model=$bmo/host-models/whisper-turbo; port=19163; py=$bmo/cuda-smoke/bin/python
    export PYTHONPATH=$PWD/deps
    libs=${CUDA_LIBS:-$HOME/me3-chatterbox-20261121/source/.venv/lib/python3.11/site-packages/nvidia}
    export LD_LIBRARY_PATH=$libs/cublas/lib:$libs/cudnn/lib;;
  *) echo 'Unknown ASR model' >&2; exit 2;;
esac
if [ "${1:-}" = check ]; then test -x "$py" && test -r "$model";exit;fi
exec "$py" titan_asr.py "$name" "$model" "$port"
