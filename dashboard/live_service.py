"""Enable or remove the optional macOS helper using the Hermes venv Python."""

import os
import plistlib
import subprocess
import sys
from pathlib import Path


LABEL = "local.hermes.full-duplex"
DOMAIN = f"gui/{os.getuid()}"
PLIST = Path.home() / "Library/LaunchAgents" / (LABEL + ".plist")
DATA = Path.home() / "Library/Application Support/Hermes/plugin-files/data/hermes-full-duplex"


def launch(*args, check=True):
    return subprocess.run(["/bin/launchctl", *args], check=check,
                          stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)


def install(enable):
    script = Path(__file__).with_name("realtime.py").absolute()
    if enable:
        # Fail before modifying an existing installation on a wrong interpreter.
        import realtime
        realtime.api.require_enabled()
        if not realtime.api.nemotron_ready():
            raise SystemExit("Configure Nemotron first.")
    if PLIST.exists():
        if plistlib.loads(PLIST.read_bytes()).get("Label") != LABEL:
            raise SystemExit("Launch agent name conflict.")
        if launch("print", DOMAIN + "/" + LABEL, check=False).returncode == 0:
            launch("bootout", DOMAIN + "/" + LABEL)
        PLIST.unlink()
    (DATA / "live.json").unlink(missing_ok=True)
    if not enable:
        return
    PLIST.parent.mkdir(parents=True, exist_ok=True)
    spec = {
        "Label": LABEL,
        "ProgramArguments": [sys.executable, "-B", "-s", str(script)],
        "RunAtLoad": True,
        "KeepAlive": {"SuccessfulExit": False},
        "ThrottleInterval": 15,
        "ProcessType": "Interactive",
        "EnvironmentVariables": {"PATH": "/usr/bin:/bin:/opt/homebrew/bin"},
    }
    with PLIST.open("xb") as output:
        plistlib.dump(spec, output)
    launch("bootstrap", DOMAIN, str(PLIST))


if __name__ == "__main__":
    if sys.platform != "darwin" or sys.argv[1:] not in (["enable"], ["disable"]):
        raise SystemExit("On macOS run live_service.py enable or disable")
    os.umask(0o077)
    install(sys.argv[1] == "enable")
