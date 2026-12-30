"""Offline policy for local speaker embeddings. No recorder, storage or cloud path."""

import math


def unit(vector):
    length = math.hypot(*vector)
    if not 2 <= len(vector) <= 4096 or not length or not math.isfinite(length):
        raise ValueError("Invalid speaker vector")
    return tuple(x / length for x in vector)


def similarity(a, b):
    return sum(x * y for x, y in zip(a, b, strict=True))


class LocalWake:
    def __init__(self, profile, *, idle_seconds, minimum_similarity):
        if not profile or not 0 < idle_seconds < math.inf or not 0 < minimum_similarity <= 1:
            raise ValueError("Supply a profile, timeout and calibrated threshold")
        self.profile = profile
        self.threshold = minimum_similarity
        self.timeout = idle_seconds
        self.forget()

    def stop(self):
        self.last_turn = None
        self.paused = False

    def forget(self):
        self.stop()
        self.reference = None

    def clean(self, profile, echo, mixed, clipped):
        return profile == self.profile and echo is False and mixed is False and clipped is False

    def enroll(self, samples, confirmation, **quality):
        if not self.clean(**quality) or not 3 <= len(samples) <= 8:
            raise ValueError("Collect three to eight clean samples")
        vectors = [unit(v) for v in samples]
        reference = unit([sum(col) for col in zip(*vectors, strict=True)])
        if any(similarity(v, reference) < self.threshold for v in vectors + [unit(confirmation)]):
            raise ValueError("Speaker confirmation failed")
        self.stop()
        self.reference = reference

    def start(self, now):
        if self.reference is None:
            raise ValueError("Enroll first")
        self.last_turn = now
        self.paused = False

    def tick(self, now, *, busy):
        if self.last_turn is not None and not busy and now - self.last_turn >= self.timeout:
            self.paused = True
        return self.paused

    def accept(self, now, vector, *, addressed, **quality):
        if self.last_turn is None or addressed is not True or not self.clean(**quality):
            return False
        try:
            if similarity(unit(vector), self.reference) < self.threshold:
                return False
        except (ValueError, TypeError):
            return False
        self.start(now)
        return True
