"""Open-loop traffic: arrivals follow a seeded schedule whatever the service is doing.

Offsets are seconds from the start of the run.
"""

import asyncio
import math
import random
from collections import Counter, deque
from collections.abc import Callable

from shedwatch.config import KINDS, RATES, SCENARIOS
from shedwatch.service import Request

TICK = 0.005  # how often the generator wakes


def schedule(seed: int, scenario: str, start: float, end: float) -> list[tuple[float, str, float]]:
    """(offset, kind, work) for start <= offset < end, sorted.

    Each kind and each whole second has its own generator, so adjacent spans give the same events
    as one long span, and a scenario changes only what it names.
    """
    if scenario not in SCENARIOS:
        raise ValueError(f"unknown scenario {scenario!r}")
    events = []
    for kind in KINDS:
        rate = 840.0 if scenario == "spike" and kind == "prefetch" else RATES[kind]
        for second in range(math.floor(start), math.ceil(end)):
            rng = random.Random(f"{seed}:{kind}:{second}")
            gap = rng.expovariate(rate)  # Poisson arrivals
            while gap < 1.0:
                offset = second + gap
                work = rng.uniform(0.03, 0.07)  # always drawn, so no scenario shifts the arrivals
                if scenario == "slow-backend":
                    work *= 4
                elif scenario == "slow-prefetch" and kind == "prefetch":
                    work = 0.8
                if start <= offset < end:
                    events.append((offset, kind, work))
                gap += rng.expovariate(rate)
    events.sort()
    return events


class Generator:
    def __init__(self, submit: Callable[[Request], None]):
        self._submit = submit
        self._lags: Counter[int] = Counter()  # dispatch lag in whole ms, rounded up

    async def run(self, seed: int, scenario_at: Callable[[float], str]) -> None:
        """Submit the schedule until cancelled.

        `scenario_at` is asked once per second of traffic, when that second starts.
        """
        loop = asyncio.get_running_loop()
        self._lags.clear()
        t0 = loop.time()
        due: deque[tuple[float, str, float]] = deque()
        second = 0

        def plan(now: float) -> None:
            nonlocal second
            while second <= now:
                due.extend(schedule(seed, scenario_at(second), second, second + 1))
                second += 1

        try:
            while True:
                now = loop.time() - t0
                plan(now)
                while due and due[0][0] <= now:
                    offset, kind, work = due.popleft()
                    self._record_lag(loop.time() - t0 - offset)
                    self._submit(Request(kind, t0 + offset, work))
                await asyncio.sleep(TICK)
        except asyncio.CancelledError:
            # Requests that were due and never sent are lag too: leaving them out would flatter.
            now = loop.time() - t0
            plan(now)
            for offset, _, _ in due:
                if offset <= now:
                    self._record_lag(now - offset)
            raise

    def lag_p99(self) -> float:
        """99th percentile of dispatch lag over the whole run, in seconds."""
        rank = (99 * self._lags.total() + 99) // 100
        seen = 0
        for ms in sorted(self._lags):
            seen += self._lags[ms]
            if seen >= rank:
                return ms / 1000
        return 0.0

    def lag_max(self) -> float:
        """Largest dispatch lag of the run, in seconds."""
        return max(self._lags, default=0) / 1000

    def _record_lag(self, lag: float) -> None:
        self._lags[math.ceil(lag * 1000)] += 1
