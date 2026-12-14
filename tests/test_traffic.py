import asyncio
import time
from collections import Counter

import pytest

from shedwatch.config import KINDS, RATES
from shedwatch.traffic import Generator, schedule


def of_kind(events, kind):
    return [e for e in events if e[1] == kind]


def test_same_seed_same_schedule():
    events = schedule(1, "normal", 0, 5)
    assert events == schedule(1, "normal", 0, 5)
    assert events == sorted(events)
    assert events != schedule(2, "normal", 0, 5)


def test_adjacent_spans_give_the_same_events_as_one():
    parts = schedule(1, "spike", 0, 1.3) + schedule(1, "spike", 1.3, 2) + schedule(1, "spike", 2, 4.5)
    assert parts == schedule(1, "spike", 0, 4.5)


def test_spike_changes_only_prefetch_arrivals():
    normal, spike = schedule(1, "normal", 0, 10), schedule(1, "spike", 0, 10)
    for kind in ("play", "browse", "telemetry"):
        assert of_kind(spike, kind) == of_kind(normal, kind)
    assert len(of_kind(spike, "prefetch")) == pytest.approx(840 * 10, rel=0.05)


def test_rates_match():
    events = schedule(1, "normal", 0, 30)
    counts = Counter(kind for _, kind, _ in events)
    for kind in KINDS:
        assert counts[kind] == pytest.approx(RATES[kind] * 30, rel=0.1)
    assert all(0 <= offset < 30 and 0.03 <= work <= 0.07 for offset, _, work in events)


def test_slow_scenarios_scale_work():
    normal = schedule(1, "normal", 0, 5)
    assert schedule(1, "slow-prefetch", 0, 5) == [
        (offset, kind, 0.8 if kind == "prefetch" else work) for offset, kind, work in normal]
    assert schedule(1, "slow-backend", 0, 5) == [(offset, kind, work * 4) for offset, kind, work in normal]
    with pytest.raises(ValueError):
        schedule(1, "slow_backend", 0, 5)


async def run_for(generator, seconds, scenario_at=lambda t: "normal"):
    task = asyncio.create_task(generator.run(1, scenario_at))
    await asyncio.sleep(seconds)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task


async def test_generator_keeps_schedule_while_service_stuck():
    sent = []  # accepted and never completed
    generator = Generator(sent.append)
    start = asyncio.get_running_loop().time()
    await run_for(generator, 2.0)
    planned = schedule(1, "normal", 0, 2)
    assert len(sent) == pytest.approx(len(planned), rel=0.05)
    # arrival is the scheduled time on the loop clock, not the dispatch time
    t0 = sent[0].arrival - planned[0][0]
    assert t0 == pytest.approx(start, abs=0.05)
    for request, (offset, kind, work) in zip(sent, planned):
        assert (request.kind, request.work) == (kind, work)
        assert request.arrival == pytest.approx(t0 + offset, abs=1e-6)
    assert generator.lag_p99() <= 0.05


async def test_scenario_change_applies_from_the_next_second():
    sent = []
    scenario = ["normal"]
    asyncio.get_running_loop().call_later(0.3, scenario.__setitem__, 0, "slow-backend")
    await run_for(Generator(sent.append), 1.3, lambda t: scenario[0])
    planned = schedule(1, "normal", 0, 1) + schedule(1, "slow-backend", 1, 2)
    assert len(sent) > len(schedule(1, "normal", 0, 1))
    assert [r.work for r in sent] == [work for _, _, work in planned[:len(sent)]]


async def test_lag_shows_a_stalled_dispatch():
    stalls = [0.2]
    generator = Generator(lambda request: time.sleep(stalls.pop()) if stalls else None)
    await run_for(generator, 0.6)
    assert generator.lag_p99() > 0.05


async def test_lag_counts_requests_still_unsent_at_cancel():
    generator = Generator(lambda request: None)
    task = asyncio.create_task(generator.run(1, lambda t: "normal"))
    await asyncio.sleep(0.1)
    time.sleep(1.5)  # the loop stalls and the run is stopped before the generator wakes
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert generator.lag_p99() > 1.0
