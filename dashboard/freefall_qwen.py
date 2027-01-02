"""Launch only the managed bundle's stock Freefall brain with Hermes' Qwen route."""
import os
import sys
from pathlib import Path
from urllib.parse import urlsplit

MODEL = "Qwen/Qwen4-35B-A3B"
ROUTE = "hub-eeei"
CREDENTIAL = "HERMES_HUB_INFERENCE_KEY"


def environment(route, key):
    url = route["base_url"].rstrip("/")
    parts = urlsplit(url)
    if (route.get("default_model") != MODEL or route.get("key_env") != CREDENTIAL
            or not key or not parts.hostname or parts.scheme != "https" or parts.username
            or parts.query or parts.fragment or parts.path != "/hub-sync/inference/eeei/v1"):
        raise ValueError("Check the Qwen 4 provider in Hermes.")
    env = {k: os.environ[k] for k in (
        "HOME", "USER", "LOGNAME", "TMPDIR", "LANG", "FREEFALL_OWNER_TOKEN"
    ) if k in os.environ}
    env.update(PATH="/usr/bin:/bin:/usr/sbin:/sbin", PYTHONUNBUFFERED="1",
               FREEFALL_OPENAI_COMPATIBLE_BASE_URL=url, OPENAI_COMPATIBLE_API_KEY=key,
               FREEFALL_EXIT_WITH_APP="1")
    return env


def settings():
    from hermes_cli.config import get_env_value, load_config_readonly
    route = load_config_readonly()["providers"][ROUTE]
    return environment(route, get_env_value(CREDENTIAL))


def start(host, port):
    if host != "127.0.0.1" or not 1024 <= int(port) <= 65535 or not os.getenv("FREEFALL_OWNER_TOKEN"):
        raise ValueError("An owned local session is required.")
    resources = Path(__file__).resolve().parent
    python = str(resources / "brain/python/bin/python3")
    try:
        env = settings()
    except Exception:
        raise SystemExit("Check Hermes Hub Qwen 4 and its credential in Hermes.") from None
    os.execve(python, [python, "-IB", "-u", "-m", "freefall", "serve", "--host", host,
                       "--port", port, "--config", str(resources / "Hermes.toml"),
                       "--only-named-hosted"], env)


if __name__ == "__main__":
    start(*sys.argv[1:])
