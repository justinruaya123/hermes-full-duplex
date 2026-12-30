"""Rehearse stock-app ownership and a silent, local Hermes companion.

No process, RPC, audio, or capture APIs. A return value is a simulated decision.
"""

from dataclasses import dataclass

VERSIONS = (
    "07f946267b24154658c5506bef07ae13e83a074e",
    "548a00995765f6f5c8c3d8b6a3b9ddf98026ba88",
)


@dataclass(frozen=True)
class Instance:
    pid: int
    started: int
    version: str


class Companion:
    def __init__(self, gate):
        self.gate = gate
        self.instance = self.scope = self.control = None
        self.owned = False
        self.sequence = 0

    def connect(self, instance, scope, *, launched):
        if (self.instance or instance.version not in VERSIONS or instance.pid <= 0
                or instance.started <= 0 or scope.executor != "freefall"):
            raise ValueError("Unsupported instance or active connection")
        self.gate.preview(scope)
        self.scope = scope
        self.instance = instance
        self.owned = launched is True

    def mirror(self, profile, chat, epoch, caption):
        self.restore()
        if not self.scope or self.scope.profile != profile or not self.gate.visible(self.scope):
            return None
        self.sequence += 1
        self.control = (self.sequence, profile, chat, epoch, self.gate.epoch)
        return {"token": self.sequence, "caption": caption[:4000], "speaking": True}

    def interrupt(self, token, profile, chat, epoch):
        if (not self.gate.visible(self.scope)
                or self.control != (token, profile, chat, epoch, self.gate.epoch)):
            return False
        self.restore()
        return True

    def restore(self):
        self.control = None

    def disconnect(self, current):
        self.restore()
        if self.scope and self.scope in (self.gate.grant, self.gate.pending):
            self.gate.stop()
        quit_owned = self.owned and self.instance == current
        self.owned = False
        self.instance = self.scope = None
        return "quit" if quit_owned else "detach"
