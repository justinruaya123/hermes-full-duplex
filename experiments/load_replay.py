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
    covered = True
    try:
        modes = ["native", "realtime"] if args[0] == "both" else [args[0]]
        for mode in modes:
            proc = subprocess.Popen([sys.executable, "-m", "experiments.context_replay",
                                     mode, *args[1:], "--wait-for-load"], text=True,
                                    stdin=subprocess.PIPE, stdout=subprocess.PIPE)
            for line in proc.stdout:
                row = json.loads(line)
                row["mode"] = mode
                if row["event"] == "ready":
                    if handle is None:
                        handle = service.launch(dict(goal=GOAL, role="leaf", model=request.model,
                                                     provider=request.provider, correlation_id=request.nonce))
                    deadline = time.monotonic() + 12
                    while service.status(handle).state.value != "RUNNING":
                        if time.monotonic() > deadline or service.result(handle).ready:
                            raise RuntimeError("Hermes worker did not start")
                        time.sleep(.01)
                    proc.stdin.write("go\n")
                    proc.stdin.flush()
                row["worker"] = service.status(handle).state.value if handle else None
                covered &= row["worker"] == "RUNNING"
                print(json.dumps(row), flush=True)
            if proc.wait() or not handle:
                raise RuntimeError("Replay failed")
        service.wait(handle, timeout_seconds=150)
        result = service.result(handle)
        if result.terminal_state.value != "SUCCEEDED" or not result.summary:
            raise RuntimeError("No successful worker result: " + result.terminal_state.value)
        print(json.dumps(dict(event="result", model=handle.model, calls=result.usage_metadata["api_calls"],
                              chars=len(result.summary), seconds=round(result.completed_at-result.started_at, 2))))
        if not covered:
            raise RuntimeError("Replay extended outside the worker interval")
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
