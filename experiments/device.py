"""Offline approval rehearsal. Deliberately contains no driver or screen API."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Scope:
    profile: str
    machine: str
    executor: str
    provider: str
    displays: tuple[str, ...]


@dataclass(frozen=True)
class Step:
    scope: Scope
    chat: str
    job: str
    app: str
    window: str
    frame: str
    operation: str


class DeviceGate:
    """One instance per simulated desktop. All chats share its single action slot."""

    def __init__(self):
        self.pending = self.grant = self.reviewed = None
        self.in_flight = self.unknown = None
        self.sequence = 0
        self.epoch = 0

    def preview(self, scope):
        self.stop()
        if (self.unknown or scope.machine != "this-device" or not scope.displays
                or not scope.provider or not scope.profile or not all(scope.displays)
                or scope.executor not in {"hermes", "freefall"}):
            raise PermissionError("Check the local target and unresolved actions")
        self.pending = scope

    def consent(self, scope, *, accepted):
        if not self.pending or self.pending != scope:
            self.stop()
            raise PermissionError("Preview this scope first")
        self.pending = None
        self.grant = scope if accepted is True else None

    def visible(self, scope):
        return self.grant is not None and scope == self.grant

    def review(self, step, now):
        if (not self.visible(step.scope) or self.in_flight or self.unknown
                or not all((step.chat, step.job, step.frame, step.window))
                or (step.app, step.operation) != ("FixtureApp", "select-demo-row")):
            raise PermissionError("Only a scoped fixture action can be reviewed")
        self.sequence += 1
        self.reviewed = (self.sequence, step, now)
        return self.sequence

    def simulate(self, ticket, actual, approved, now):
        if not self.reviewed or ticket != self.reviewed[0]:
            return False
        _, expected, issued = self.reviewed
        self.reviewed = None
        if actual.scope != expected.scope:
            self.stop()
            return False
        if (approved is not True or not self.visible(actual.scope) or actual != expected
                or not 0 <= now - issued < 30):
            return False
        self.in_flight = ticket
        return True

    def stop(self):
        self.epoch += 1
        self.pending = self.grant = self.reviewed = None
        if self.in_flight:
            self.unknown, self.in_flight = self.in_flight, None

    def reconcile(self, ticket):
        if not ticket or ticket not in (self.unknown, self.in_flight):
            raise ValueError("Stale receipt")
        self.unknown = self.in_flight = None
