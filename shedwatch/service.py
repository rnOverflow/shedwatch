"""The simulated service: a fixed number of worker slots and a deadline per request.

Times come from `loop.time()`. Each event costs constant time (amortised), however long the queue.
"""

import asyncio
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass

from shedwatch.config import DEADLINE, SLOW
from shedwatch.policies import State, admit

WINDOW = 1.0  # seconds of history behind play_peak and slow_share


@dataclass(frozen=True)
class Request:
    kind: str
    arrival: float  # scheduled, in loop.time()
    work: float


class Service:
    def __init__(self, strategy: str, hard: bool = False, *,
                 on_done: Callable[[Request, str, float], None]):
        self.strategy = strategy
        self.hard = hard
        self.in_use = 0
        self.error: BaseException | None = None  # the first one raised by a service task
        self._on_done = on_done
        self._queue: deque[Request] = deque()
        self._tasks: set[asyncio.Task] = set()
        self._closed = False
        self._play_in_use = 0
        # (time, level) where play in service dropped from `level`; levels strictly decrease.
        self._play_drops: deque[tuple[float, int]] = deque()
        self._completions: deque[tuple[float, bool]] = deque()  # (time, was slow)
        self._slow = 0

    @property
    def queued(self) -> int:
        return len(self._queue)

    def submit(self, request: Request) -> None:
        if self._closed:
            return
        now = asyncio.get_running_loop().time()
        state = State(self.in_use, self._play_in_use, self._play_peak(now), self._slow_share(now))
        decision = admit(self.strategy, request.kind, state, self.hard)
        if decision == "run":
            self._start(request)
        elif decision == "queue":
            self._queue.append(request)
        else:
            self._on_done(request, "rejected", now - request.arrival)

    async def close(self) -> None:
        self._closed = True
        self._queue.clear()
        for task in self._tasks:
            task.cancel()
        await asyncio.gather(*self._tasks, return_exceptions=True)
        self.in_use = self._play_in_use = 0

    def _start(self, request: Request) -> None:
        self.in_use += 1
        if request.kind == "play":
            self._play_in_use += 1
        task = asyncio.create_task(self._serve(request))
        self._tasks.add(task)
        task.add_done_callback(self._finished)

    def _finished(self, task: asyncio.Task) -> None:
        self._tasks.discard(task)
        if not task.cancelled() and task.exception():
            self.error = self.error or task.exception()

    async def _serve(self, request: Request) -> None:
        await asyncio.sleep(request.work)
        now = asyncio.get_running_loop().time()
        latency = now - request.arrival
        self.in_use -= 1
        if request.kind == "play":
            self._record_play_drop(now)
            self._play_in_use -= 1
        self._completions.append((now, latency > SLOW))
        self._slow += latency > SLOW
        # No await since the slot was freed, so no newcomer can overtake the queue.
        if self._queue:
            self._start(self._queue.popleft())
        self._on_done(request, "late" if latency > DEADLINE else "ok", latency)

    def _record_play_drop(self, now: float) -> None:
        while self._play_drops and self._play_drops[-1][1] <= self._play_in_use:
            self._play_drops.pop()
        self._play_drops.append((now, self._play_in_use))

    def _play_peak(self, now: float) -> int:
        while self._play_drops and self._play_drops[0][0] < now - WINDOW:
            self._play_drops.popleft()
        earlier = self._play_drops[0][1] if self._play_drops else 0
        return max(self._play_in_use, earlier)

    def _slow_share(self, now: float) -> float:
        while self._completions and self._completions[0][0] < now - WINDOW:
            self._slow -= self._completions.popleft()[1]
        return self._slow / len(self._completions) if self._completions else 0.0
