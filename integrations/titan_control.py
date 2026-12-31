"""Manage one private WSL model. Run in ~/hermes-asr with the NeMo interpreter."""
import argparse
import fcntl
import json
import os
from pathlib import Path
import shutil
import subprocess
import time

if __package__:
    from .titan_asr import MODELS
else:
    from titan_asr import MODELS

PORTS = dict(unified=19160, eou=19161, nemotron=19162, whisper=19163)


def health(name):
    from websockets.sync.client import connect
    url = f"ws://127.0.0.1:{PORTS[name]}/v1/asr/stream"
    headers = {"Authorization": "Bearer " + Path("token").read_text().strip()}
    with connect(url, additional_headers=headers, proxy=None, open_timeout=3, close_timeout=1) as ws:
        data = json.loads(ws.recv(timeout=3))
        if (data.get("type"), data.get("model"), data.get("version"), data.get("sample_rate")) != (
                "ready", MODELS[name], 1, 16000):
            raise RuntimeError("Unexpected ASR worker")
        return data


def busy(name):
    return bool(subprocess.check_output(["ss", "-ntH", "state", "established",
                                         "sport", "=", ":" + str(PORTS[name])]).strip())


def headroom():
    free = min(shutil.disk_usage(p).free for p in (".", "/mnt/c"))
    gpu = int(subprocess.check_output(["nvidia-smi", "--id=0", "--query-gpu=memory.free",
                                       "--format=csv,noheader,nounits"]))
    ram = int(Path("/proc/meminfo").read_text().split("MemAvailable:")[1].split()[0])
    if free < 5 * 2**30 or ram < 3 * 2**20 or gpu < 3072:
        raise RuntimeError("Low storage, available memory or GPU headroom")


def activate(name):
    # Operator switches start a fresh restart budget. Automatic retries stay bounded.
    subprocess.run(["systemctl", "--user", "reset-failed", "hermes-titan.service"], check=True)
    temp = Path("active.next")
    temp.write_text(name + "\n")
    temp.replace("active")
    subprocess.run(["systemctl", "--user", "restart", "hermes-titan.service"], check=True)
    for _ in range(90):
        time.sleep(1)
        try:
            print(json.dumps(health(name)), flush=True)
            return
        except (OSError, TimeoutError):
            continue
    raise RuntimeError("Model failed to become ready")


def switch(old, new):
    if busy(old):
        raise RuntimeError("End the current ASR session first")
    headroom()
    subprocess.run(["./run", "check", new], check=True)
    try:
        activate(new)
    except Exception:
        activate(old)
        raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["health", "switch"])
    parser.add_argument("model", nargs="?", choices=PORTS)
    args = parser.parse_args()
    os.umask(0o077)
    with open("switch.lock", "a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        old = Path("active").read_text().strip()
        if args.action == "health":
            print(json.dumps(health(old)))
        elif args.model:
            switch(old, args.model)
        else:
            parser.error("Specify a model")
