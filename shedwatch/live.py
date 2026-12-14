"""The service behind the dashboard: one run at a time, replaced on a strategy change or reset."""

import asyncio
import math
from collections import Counter

from shedwatch.metrics import Metrics
from shedwatch.runner import MAX_LAG, SETTLE
from shedwatch.service import Request, Service
from shedwatch.traffic import Generator

SEED = 1
SHOWN = 60  # one-second points on the chart
TILE_SECONDS = 3  # the tiles average this many of the latest points
MIN_SAMPLES = 2000  # about 10 s of normal traffic, so one hiccup does not invalidate a new run


class LagWindow:
    """The runner's p99 lag rule, applied to the seconds on the chart, not to the whole run."""

    def __init__(self):
        self._sent: Counter[int] = Counter()  # by second of traffic
        self._late: Counter[int] = Counter()  # sent more than MAX_LAG behind schedule
        self._bad: int | None = None  # latest late second of a window that failed

    def record(self, second: int, lag: float) -> None:
        self._sent[second] += 1
        if lag > MAX_LAG:
            self._late[second] += 1

    def on_time(self, first: int) -> bool:
        """Judge the seconds from `first`, the oldest one shown, to now.

        A failure holds until the last late second is older than `first`: more on-time samples
        must not make a stall that is still on the chart pass.
        """
        sent = sum(n for second, n in self._sent.items() if second >= first)
        late = [second for second in self._late if second >= first]
        # More than 1% late is the same as p99 above MAX_LAG.
        if sum(self._late[second] for second in late) > max(sent, MIN_SAMPLES) // 100:
            self._bad = max(late)
        return self._bad is None or self._bad < first


class _Run:
    """One service with its own metrics, so nothing from an earlier run can be counted in it."""

    def __init__(self, strategy: str, hard: bool, live: "Live"):
        self._live = live
        self._lags = LagWindow()
        self._scenarios: dict[int, str] = {}  # by second of traffic
        self.service = Service(strategy, hard, on_done=self._done)
        self.generator = Generator(self._submit)
        # No await between these two, so both count seconds from the same moment.
        self.metrics = Metrics(asyncio.get_running_loop().time())
        self.task = asyncio.create_task(self.generator.run(SEED, self._scenario_at))

    async def close(self) -> None:
        self.task.cancel()
        await asyncio.wait({self.task})
        await self.service.close()

    def error(self) -> BaseException | None:
        crashed = self.task.done() and not self.task.cancelled()
        return (self.task.exception() if crashed else None) or self.service.error

    def on_time(self) -> bool:
        """False while the chart would show seconds the generator was too far behind in."""
        return self._lags.on_time(max(0, self._end() - SHOWN))

    def figures(self) -> dict:
        end = self._end()
        series = [{"t": k, "scenario": self._scenarios[k],
                   "success": self.metrics.window(k, k + 1)["success"]}
                  for k in range(max(0, end - SHOWN), end)]
        if not series:
            return {"series": []}
        recent = self.metrics.window(max(0, end - TILE_SECONDS), end)
        del recent["success"]
        return {"series": series, **recent}

    def _end(self) -> int:
        """The second after the last one to show.

        It is settled, and the generator has planned a later second, so it has sent all of it. After a
        stall the clock alone would run ahead of the generator.
        """
        settled = math.floor(asyncio.get_running_loop().time() - self.metrics.t0 - SETTLE)
        return max(0, min(settled, len(self._scenarios) - 1))

    def _scenario_at(self, second: int) -> str:
        self.on_time()  # also checked here, so a lag counts when no dashboard is open
        self._scenarios[second] = self._live.scenario
        return self._live.scenario

    def _submit(self, request: Request) -> None:
        lag = asyncio.get_running_loop().time() - request.arrival
        self._lags.record(math.floor(request.arrival - self.metrics.t0), lag)
        self.metrics.arrived(request.kind, request.arrival)
        self.service.submit(request)

    def _done(self, request: Request, outcome: str, latency: float) -> None:
        self.metrics.done(request.kind, request.arrival, outcome, latency)


class Live:
    def __init__(self):
        self.strategy, self.scenario, self.hard = "none", "normal", False
        self._run: _Run | None = None
        self._lock = asyncio.Lock()  # one change at a time, so there is never a second generator

    async def start(self) -> None:
        async with self._lock:
            if self._run is None:
                self._run = _Run(self.strategy, self.hard, self)

    async def stop(self) -> None:
        async with self._lock:
            if self._run:
                await self._run.close()
                self._run = None

    async def set(self, strategy: str | None = None, scenario: str | None = None,
                  hard: bool | None = None) -> None:
        """A new strategy or `hard` starts a new run; a new scenario applies to the current one."""
        async with self._lock:
            strategy = strategy or self.strategy
            hard = self.hard if hard is None else hard
            restart = (strategy, hard) != (self.strategy, self.hard)
            if restart and self._run:
                await self._run.close()
            self.strategy, self.hard = strategy, hard
            self.scenario = scenario or self.scenario
            if restart:
                self._run = _Run(strategy, hard, self)

    async def reset(self) -> None:
        async with self._lock:
            if self._run:
                await self._run.close()
            self._run = _Run(self.strategy, self.hard, self)

    def snapshot(self) -> dict:
        """Settings and figures. A run that failed or is not valid has no figures."""
        run = self._run
        error = run.error() if run else None
        valid = run is not None and error is None and run.on_time()
        return {
            "strategy": self.strategy, "scenario": self.scenario, "hard": self.hard,
            "error": None if error is None else repr(error), "valid": valid,
            "series": [], "ok_per_s": None, "rejected_per_s": None, "play_p99": None,
            **(run.figures() if valid else {}),
        }
