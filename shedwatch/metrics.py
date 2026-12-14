"""Outcomes counted by the second each request arrived in.

A request that never finishes stays counted as arrived and not ok, so it is a failure. Memory grows
with the seconds of the run, not with the number of requests.
"""

import math
from collections import Counter
from dataclasses import dataclass, field

from shedwatch.config import KINDS


@dataclass
class _Second:
    arrived: Counter = field(default_factory=Counter)  # by kind
    ok: Counter = field(default_factory=Counter)  # by kind
    rejected: int = 0
    play_latency: Counter = field(default_factory=Counter)  # ok play only, whole ms rounded up


class Metrics:
    def __init__(self, t0: float):
        self.t0 = t0
        self._seconds: dict[int, _Second] = {}

    def arrived(self, kind: str, arrival: float) -> None:
        self._second(arrival).arrived[kind] += 1

    def done(self, kind: str, arrival: float, outcome: str, latency: float) -> None:
        second = self._second(arrival)
        if outcome == "rejected":
            second.rejected += 1
        elif outcome == "ok":
            second.ok[kind] += 1
            if kind == "play":
                second.play_latency[math.ceil(latency * 1000)] += 1

    def window(self, a: float, b: float) -> dict:
        """Figures for requests that arrived from `a` to `b` whole seconds after `t0`.

        A request still in flight counts as failed, so end a window at least a deadline in the past.
        """
        if a != int(a) or b != int(b) or b <= a:
            raise ValueError(f"window needs whole seconds with a < b, got {a} to {b}")
        arrived, ok, latency = Counter(), Counter(), Counter()
        rejected = 0
        for k in range(int(a), int(b)):
            if second := self._seconds.get(k):
                arrived += second.arrived
                ok += second.ok
                latency += second.play_latency
                rejected += second.rejected
        return {
            "success": {kind: ok[kind] / arrived[kind] if arrived[kind] else None for kind in KINDS},
            "ok_per_s": ok.total() / (b - a),
            "rejected_per_s": rejected / (b - a),
            "play_p99": _p99(latency),
        }

    def _second(self, arrival: float) -> _Second:
        k = math.floor(arrival - self.t0)
        if k not in self._seconds:
            self._seconds[k] = _Second()
        return self._seconds[k]


def _p99(ms_counts: Counter) -> float | None:
    rank = (99 * ms_counts.total() + 99) // 100
    seen = 0
    for ms in sorted(ms_counts):
        seen += ms_counts[ms]
        if seen >= rank:
            return ms / 1000
    return None
