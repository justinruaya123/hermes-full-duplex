"""One-shot Nova-3 control. Only synthesizes the fixed, public test list."""

import asyncio
import getpass
import json
import sys
import warnings
import time
from pathlib import Path

from dashboard.plugin_api import Deepgram, deepgram_url
from experiments.acoustic_bias import TERMS, score, synth, synthetic
from experiments.acoustic_score import timings


class Probe(Deepgram):
    first = None
    first_final = None

    def accept(self, event):
        super().accept(event)
        if event["type"] != "Results":
            return
        if event["channel"]["alternatives"][0]["transcript"].strip():
            elapsed = (time.perf_counter() - self.start) * 1000
            if self.first is None:
                self.first = elapsed
            if self.text and self.first_final is None:
                self.first_final = elapsed


async def measure(key, pcm, terms):
    from websockets.asyncio.client import connect

    probe = Probe(terms)
    begin = time.perf_counter()
    probe.socket = await connect(
        deepgram_url(terms), additional_headers={"Authorization": "Token " + key},
        open_timeout=8, close_timeout=1, max_size=262144, proxy=None,
    )
    try:
        probe.start = time.perf_counter()
        probe.reader = asyncio.create_task(probe.receive())
        for offset in range(0, len(pcm), 5120):
            chunk = pcm[offset:offset + 5120]
            end = offset + len(chunk)
            await asyncio.sleep(max(0, probe.start + end / 32000 - time.perf_counter()))
            text = await probe.feed(chunk, end == len(pcm))
        tail = (time.perf_counter() - probe.start) * 1000 - len(pcm) / 32
        return dict(raw=text, first=probe.first, first_final=probe.first_final,
                    connect=(probe.start - begin)*1000, tail=tail, duration=len(pcm) / 32)
    finally:
        await probe.close()


async def run(folder, key):
    # No arbitrary audio paths, profile terms or private chat history.
    cases = list(synthetic("test"))
    output = folder / "nova.jsonl"
    with output.open("x") as log:
        for i, (voice, group, ref) in enumerate(cases):
            pcm = await asyncio.to_thread(synth, voice, ref)
            if (folder / f"test{i}.pcm").read_bytes() != pcm:
                raise ValueError("Synthesis differs from local trial")
            data = await measure(key, pcm, TERMS[group])
            print(json.dumps(dict(i=i, group=group, ref=ref, **data)), file=log, flush=True)
            print(f"Completed {i+1} of {len(cases)}", flush=True)
    return [json.loads(s) for s in output.read_text().splitlines()]


def compare(key, folder):
    try:
        rows = asyncio.run(run(folder, key))
    except Exception as exc:
        code = getattr(getattr(exc, "response", None), "status_code", None)
        (folder / "cloud-status").write_text(f"{type(exc).__name__} {code}")
        raise
    errors, total, hits, count, false = map(sum, zip(*(
        score(x["ref"], x["raw"], TERMS[x["group"]]) for x in rows)))
    result = [f"Nova-3 WER {errors}/{total} ({errors / total:.2%}), "
              f"context hits {hits}/{count}, false terms {false}"]
    for field in ("connect", "first", "first_final", "tail"):
        values = [x[field] for x in rows if x[field] is not None]
        result.append(f"{field} median/p95 {timings(values)} ms ({len(values)} clips)")
    print(*result, sep="\n")
    (folder / "nova.txt").write_text("\n".join(result) + "\n")


if __name__ == "__main__":
    if not sys.stdin.isatty():
        sys.exit("Use a private terminal")
    warnings.simplefilter("error", getpass.GetPassWarning)
    folder = Path(sys.argv[1])
    if not (folder / "test35.pcm").is_file() or (folder / "nova.jsonl").exists():
        sys.exit("Prepare a new local trial directory first")
    key = getpass.getpass("Deepgram API key (hidden) > ").strip()
    if not key or any(c.isspace() for c in key):
        sys.exit("Missing or invalid input")
    try:
        compare(key, folder)
    except Exception as exc:
        sys.exit(f"Trial failed ({type(exc).__name__}). See cloud-status for HTTP status.")
    finally:
        del key
