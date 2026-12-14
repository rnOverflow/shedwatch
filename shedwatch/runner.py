"""One measured run: normal traffic, a stress phase, then normal again."""

import asyncio

from shedwatch.config import DEADLINE
from shedwatch.metrics import Metrics
from shedwatch.service import Request, Service
from shedwatch.traffic import Generator

MAX_LAG = 0.05  # p99 dispatch lag above this makes a run invalid
SETTLE = DEADLINE + 0.1  # wait after the last arrival, so every request is past its deadline


def run(strategy: str, scenario: str, seed: int, hard: bool = False,
        normal: float = 10.0, stress: float = 30.0, recovery: float = 10.0) -> dict:
    """Phase lengths are whole seconds. `stress` in the result is None if the run is invalid."""
    return asyncio.run(_run(strategy, scenario, seed, hard, normal, stress, recovery))


async def _run(strategy, scenario, seed, hard, normal, stress, recovery) -> dict:
    sent = 0

    def submit(request: Request) -> None:
        nonlocal sent
        sent += 1
        metrics.arrived(request.kind, request.arrival)
        service.submit(request)

    def scenario_at(second: float) -> str:
        return scenario if normal <= second < normal + stress else "normal"

    service = Service(strategy, hard, on_done=lambda request, outcome, latency: metrics.done(
        request.kind, request.arrival, outcome, latency))
    generator = Generator(submit)
    metrics = Metrics(asyncio.get_running_loop().time())
    task = asyncio.create_task(generator.run(seed, scenario_at))
    try:
        await asyncio.wait({task}, timeout=normal + stress + recovery)  # returns early on a crash
        task.cancel()
        await asyncio.wait({task})
        error = None if task.cancelled() else task.exception()
        if error is None:
            await asyncio.sleep(SETTLE)
    finally:
        await service.close()
    error = error or service.error

    lag = generator.lag_p99()
    valid = error is None and sent > 0 and lag <= MAX_LAG
    return {
        "valid": valid,
        "lag_p99": lag,
        "lag_max": generator.lag_max(),
        "error": None if error is None else repr(error),
        "stress": metrics.window(normal, normal + stress) if valid else None,
    }
