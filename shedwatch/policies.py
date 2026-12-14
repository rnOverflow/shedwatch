"""Admission policies: given the service state, run, queue or reject a request."""

from dataclasses import dataclass

from shedwatch.config import KINDS, SLOTS, STRATEGIES

THRESHOLDS = {"telemetry": 0.60, "prefetch": 0.70, "browse": 0.85}
HARD_THRESHOLD = 0.10


@dataclass(frozen=True)
class State:
    in_use: int
    play_in_use: int
    play_peak: int
    slow_share: float
    limit: int = SLOTS


def admit(strategy: str, kind: str, state: State, hard: bool = False) -> str:
    """Return "run", "queue" or "reject". `hard` applies to `levels` only."""
    if strategy not in STRATEGIES:
        raise ValueError(f"unknown strategy: {strategy!r}")
    if kind not in KINDS:
        raise ValueError(f"unknown kind: {kind!r}")

    if state.in_use >= state.limit:
        return "queue" if strategy == "none" else "reject"

    if strategy == "play-first" and kind != "play":
        reserved = max(0, state.play_peak - state.play_in_use)
        if state.limit - state.in_use <= reserved:
            return "reject"

    if strategy == "levels":
        threshold = HARD_THRESHOLD if hard else THRESHOLDS.get(kind)
        # Play has no threshold unless hard: it is only refused when full.
        if threshold is not None and max(state.in_use / state.limit, state.slow_share) >= threshold:
            return "reject"

    return "run"
