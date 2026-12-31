"""Offline component probes on the AI231 Full-Duplex-Bench subset.

No microphone, playback, ASR, LLM, session or enrolled speaker. These are
conditional measurements at known boundaries, never end-to-end scores.
"""

import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import subprocess

import soundfile as sf

from dashboard import plugin_api as api


def read_clip(root, clip, part):
    path = root / clip["files"][part]
    if hashlib.sha256(path.read_bytes()).hexdigest() != clip["sha256"][part]:
        raise ValueError(f"Checksum mismatch for {clip['id']}")
    audio, rate = sf.read(path, dtype="int16")
    if rate != 16000 or audio.ndim != 1:
        raise ValueError("Expected mono 16 kHz")
    return audio.astype("<i2").tobytes()


def listener_matches(words):
    # Evaluate the installed source rule in isolation, on reference words.
    path = Path(__file__).resolve().parents[1] / "desktop/plugin.js"
    script = r"""
    const fs=require('node:fs')
    const src=fs.readFileSync(process.argv[1],'utf8')
      .replace(/^import .*$/gm,'').replace('export default','const plugin =')
    const match=Function('host',src+'\nreturn backchannel')({})
    console.log(JSON.stringify(JSON.parse(fs.readFileSync(0,'utf8')).map(match)))
    """
    return json.loads(subprocess.check_output(
        ["node", "-e", script, str(path)], text=True, input=json.dumps(words)
    ))


def evaluate(root, predict):
    manifest = json.loads((root / "manifest.json").read_text())
    if manifest["version"] != 2 or manifest["sample_rate"] != 16000:
        raise ValueError("Expected AI231 dataset release 2")
    for name, group in manifest["groups"].items():
        counts = defaultdict(Counter)
        words = []
        for clip in group["clips"]:
            meta = clip["meta"]
            row = counts[meta.get("kind", name)]
            row["total"] += 1
            if "pause" in meta or "turn_end" in meta:
                pcm = read_clip(root, clip, "main")
                pause = meta.get("pause")
                at = pause[0] if pause else meta["turn_end"]
                prefix = pcm[:round(at * 16000) * 2]
                # Match the 96 ms release passed by TurnDetector.
                complete = api.complete_pause(prefix + bytes(3072), api.turn_model())
                row["complete"] += int(complete)
                if pause:
                    hold_ms = 448 if complete else 1280
                    row["gap_longer_than_hold"] += int(
                        (pause[1] - at) * 1000 > hold_ms
                    )
                if predict:
                    model = api.ListenerCue()
                    row["cue_proposed"] += int(any(
                        model.feed(prefix[i:i + 5120]) is not None
                        for i in range(0, len(prefix), 5120)
                    ))
            else:
                part = "main" if name == "false_tt" else (
                    "interrupt" if name == "v1_interrupt" else "overlap"
                )
                pcm = read_clip(root, clip, part)
                # Test the unregistered voice speech gate in 160 ms steps.
                row["speech"] += int(any(
                    api.speech_present(pcm[max(0, i - 32000):i])
                    for i in range(5120, len(pcm) + 5120, 5120)
                ))
                if part != "main":
                    words.append(meta[part + "_text"])
        if words:
            counts[name]["listener_match"] = sum(listener_matches(words))
        for key, values in counts.items():
            print(json.dumps({"group": key, **values}), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("datasets", type=Path)
    parser.add_argument("--predict", action="store_true")
    args = parser.parse_args()
    evaluate(args.datasets, args.predict)
