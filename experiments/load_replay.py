"""Run paced ASR after warmup alongside real, tool-free Hermes generation."""
import json
import secrets
import subprocess
import sys
import time

from dashboard import plugin_api as api

GOAL = (
    "Write a test plan for an English voice assistant. Produce 100 numbered, distinct "
    "voice interactions. For each include a natural utterance, the expected behavior "
    "and a concrete failure condition. Cover corrections, names, background jobs, "
    "interruption and consent. About 30 words per case. Text only. Use no tools."
)


def series():
    # A warm-up, 110 short utterances, long user-led turns and non-owner controls.
    short = ["context", "pair", "negative", "spoken", "topic", "edit", "letters",
             "split", "banana", "terms"]
    names = ["banana"]
    for i in range(11):
        names.extend(short[i % 10:] + short[:i % 10])
        if i in (1, 5, 9):
            names.extend(["weather", "other"])
    return names


def covered(states):
    return bool(states) and all(s == "RUNNING" for s in states)


def run(args):
    from agent.subagent_lifecycle import SubagentLifecycleService

    class TextOnly(SubagentLifecycleService):
        def _run(self, record, goal, parent):
            if record.agent.valid_tool_names:
                raise RuntimeError("Expected a tool-free child")
            return super()._run(record, goal, parent)

    request = api.Work(chat="synthetic", nonce=secrets.token_hex(12), goal=GOAL,
                       dispatch="explicit", provider="openai-codex", model="gpt-6.2-sol")
    parent, _ = api.make_parent(request, lambda *a, **kw: None)
    service = TextOnly(lambda: parent)
    handle = None
    proc = None
    interruptions = "--stops" in args
    extended = "--extended" in args
    if interruptions and extended:
        raise ValueError("Use separate runs for recognition and interruption")
    if extended:
        args.remove("--extended")
        args.extend(["--series", "--cases", *series()])
    job = 0

    def result():
        record = service.result(handle)
        if record.terminal_state.value != "SUCCEEDED" or not record.summary:
            raise RuntimeError("No successful worker result: " + record.terminal_state.value)
        print(json.dumps(dict(event="result", job=job, model=handle.model,
                              calls=record.usage_metadata["api_calls"], chars=len(record.summary),
                              seconds=round(record.completed_at-record.started_at, 2))), flush=True)

    def ensure_worker():
        nonlocal handle, job
        if handle and service.result(handle).ready:
            result()
            handle = None
        if handle is None:
            job += 1
            handle = service.launch(dict(goal=GOAL, role="leaf", model=request.model,
                                         provider=request.provider, correlation_id=secrets.token_hex(12)))
        deadline = time.monotonic() + 12
        while service.status(handle).state.value != "RUNNING":
            if time.monotonic() > deadline or service.result(handle).ready:
                raise RuntimeError("Hermes worker did not start")
            time.sleep(.01)

    try:
        modes = ["native", "realtime"] if args[0] == "both" else [args[0]]
        for mode in modes:
            module = "experiments.realtime_bench" if interruptions else "experiments.context_replay"
            proc = subprocess.Popen([sys.executable, "-m", module,
                                     mode, *args[1:], "--wait-for-load"], text=True,
                                    stdin=subprocess.PIPE, stdout=subprocess.PIPE)
            trial = 0
            states = []
            for line in proc.stdout:
                row = json.loads(line)
                if interruptions and row["event"] == "ready":
                    continue
                if row["event"] in ("ready", "trial"):
                    ensure_worker()
                    if row["event"] == "trial":
                        trial += 1
                        states = []
                    proc.stdin.write("go\n")
                    proc.stdin.flush()
                state = service.status(handle).state.value if handle else None
                states.append(state)
                row.update(mode=mode, worker=state, job=job, trial=trial, covered=covered(states))
                print(json.dumps(row), flush=True)
            if proc.wait() or not handle:
                raise RuntimeError("Replay failed")
            # Paced series report coverage per trial. A handoff on the last
            # prompt is still a transition, and we need the worker receipt.
            if not (interruptions or "--series" in args or "--answers" in args) and not covered(states):
                raise RuntimeError("Replay extended outside the worker interval")
        service.wait(handle, timeout_seconds=150)
        result()
    finally:
        if proc and proc.poll() is None:
            proc.terminate()
            proc.wait()
        if handle and not service.result(handle).ready:
            service.cancel(handle, reason="ASR benchmark ended")
            service.wait(handle, timeout_seconds=10)
        parent.close()


if __name__ == "__main__":
    if len(sys.argv) < 3 or sys.argv[1] not in {"native", "realtime", "both"}:
        sys.exit("Usage: load_replay {native,realtime,both} FOLDER [context_replay options]")
    run(sys.argv[1:])
