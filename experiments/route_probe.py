"""Compare one configured Hermes talker with the Desktop fast paths. Never submit."""
import argparse
import json
import resource
import subprocess
import sys
from pathlib import Path
from time import perf_counter

from dashboard.plugin_api import Question, reply

# Evaluate the exact same pure helpers as the Desktop bundle, with no host.
HELPERS = r"""
const fs = require('node:fs')
const src = fs.readFileSync('desktop/plugin.js','utf8')
  .replace(/^import .*$/gm,'').replace('export default','const plugin =')
const {routeHint,needsContext}=Function(src+'\nreturn {routeHint,needsContext}')()
require('node:readline').createInterface({input:process.stdin}).on('line',line=>{
  const {prompt,response}=JSON.parse(line)
  const start=performance.now()
  const chat=prompt ? !!routeHint(prompt) : needsContext(response)
  console.log(JSON.stringify([chat,performance.now()-start]))
})
"""


def check(worker, **payload):
    print(json.dumps(payload), file=worker.stdin, flush=True)
    return json.loads(worker.stdout.readline())


def infer(worker, provider, model, prompt, fast):
    overhead = 0
    if fast:
        direct, overhead = check(worker, prompt=prompt)
        if direct:
            return "chat", overhead
    start = perf_counter()
    result = reply(Question(native=True, model=model, provider=provider,
                            messages=[dict(role="user", content=prompt)]))
    elapsed = 1000 * (perf_counter() - start)
    if result.get("route") == "chat":
        return "chat", elapsed + overhead
    chat, duration = check(worker, response=result["text"])
    return ("chat" if chat else "quick"), elapsed + overhead + duration


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("provider")
    parser.add_argument("model")
    parser.add_argument("--cases", type=Path, default=Path("experiments/route_cases.tsv"))
    parser.add_argument("--setup", required=True)
    args = parser.parse_args()
    cases = [line.split("\t", 2) for line in args.cases.read_text().splitlines() if line]
    if not cases or any(language not in ("en", "taglish") or label not in ("quick", "chat")
                        or not prompt.strip() for language, label, prompt in cases):
        parser.error("Expected language, label, prompt as tab-separated fields")
    with subprocess.Popen(["node", "-e", HELPERS], text=True,
                          stdin=subprocess.PIPE, stdout=subprocess.PIPE) as worker:
        try:
            # Keep process initialization out of the warm sample distribution.
            started = perf_counter()
            infer(worker, args.provider, args.model, "What is two plus five?", False)
            print(f"First handler call: {perf_counter()-started:.3f} s", file=sys.stderr)
            for index, (lang, target, prompt) in enumerate(cases):
                for fast in (bool(index % 2), not bool(index % 2)):
                    route = "fast" if fast else "talker"
                    try:
                        answer, elapsed = infer(worker, args.provider, args.model, prompt, fast)
                        outcome = "correct" if answer == target else "incorrect"
                    except Exception:
                        outcome, elapsed = "failed", None
                    if outcome != "correct":
                        print(f"{index} {route} {outcome}", file=sys.stderr)
                    rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
                    mb = rss / (1024 ** 2 if sys.platform == "darwin" else 1024)
                    print(json.dumps(dict(case=index, route=route, setup=args.setup,
                                          evidence="routing", language=lang, start="warm",
                                          load="idle", result=outcome, asr_ms=None,
                                          decision_ms=elapsed, reply_ms=None, rss_mb=mb)), flush=True)
        finally:
            worker.stdin.close()


if __name__ == "__main__":
    main()
