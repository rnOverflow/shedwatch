import asyncio

from shedwatch.service import Request, Service


def now():
    return asyncio.get_running_loop().time()


def make(strategy):
    done = []
    service = Service(strategy, on_done=lambda request, outcome, latency: done.append(
        (request, outcome, latency)))
    return service, done


def request(work, kind="play", ago=0.0):
    return Request(kind, now() - ago, work)


def outcomes(done):
    return [outcome for _, outcome, _ in done]


async def drain(done, count):
    async with asyncio.timeout(3):
        while len(done) < count:
            await asyncio.sleep(0.005)


async def test_never_more_than_20_in_service():
    service, done = make("none")
    start = now()
    for _ in range(200):
        service.submit(request(0.02))
    assert (service.in_use, service.queued) == (20, 180)
    while len(done) < 200:
        assert service.in_use <= 20
        await asyncio.sleep(0.001)
    assert now() - start >= 0.19  # 10 rounds of 20
    assert (service.in_use, service.queued) == (0, 0)


async def test_queue_is_fifo():
    service, done = make("none")
    for _ in range(19):
        service.submit(request(0.5))
    service.submit(request(0.02))
    queued = [request(work) for work in (0.03, 0.02, 0.01)]
    for item in queued:
        service.submit(item)
    await drain(done, 4)
    assert [item for item, _, _ in done[1:4]] == queued
    await service.close()


async def test_late_request_reports_late_and_held_its_slot():
    service, done = make("limit")
    for _ in range(20):
        service.submit(request(1.2))
    await asyncio.sleep(1.1)  # past the deadline, work still running
    assert (service.in_use, done) == (20, [])
    service.submit(request(0.01))
    assert outcomes(done) == ["rejected"]
    await drain(done, 21)
    assert outcomes(done[1:]) == ["late"] * 20


async def test_queued_request_latency_counts_from_arrival():
    service, done = make("none")
    for _ in range(20):
        service.submit(request(0.05))
    service.submit(request(0.05, kind="browse", ago=0.3))
    await drain(done, 21)
    item, outcome, latency = done[-1]
    assert (item.kind, outcome) == ("browse", "ok")
    assert latency >= 0.39  # 0.3 before submit, 0.05 queued, 0.05 work


async def test_rejected_reports_at_once():
    service, done = make("limit")
    for _ in range(20):
        service.submit(request(0.5))
    extra = request(0.5, ago=0.1)
    service.submit(extra)
    [(item, outcome, latency)] = done
    assert (item, outcome) == (extra, "rejected")
    assert 0.1 <= latency < 0.2
    assert (service.in_use, service.queued) == (20, 0)
    await service.close()


async def test_close_silences_callbacks():
    service, done = make("none")
    for _ in range(30):
        service.submit(request(0.02))
    await service.close()
    service.submit(request(0.02))
    await asyncio.sleep(0.06)
    assert done == []
    assert (service.in_use, service.queued) == (0, 0)


async def test_play_first_reserves_the_play_peak_of_the_last_second():
    service, done = make("play-first")
    for _ in range(5):
        service.submit(request(0.01))
    await drain(done, 5)
    for _ in range(20):
        service.submit(request(0.01, kind="prefetch"))
    assert service.in_use == 15
    await asyncio.sleep(1.05)
    for _ in range(20):
        service.submit(request(0.01, kind="prefetch"))
    assert service.in_use == 20
    await service.close()


async def test_levels_sees_slow_completions_for_one_second():
    service, done = make("levels")
    service.submit(request(0.01, ago=0.3))
    await drain(done, 1)
    service.submit(request(0.01, kind="prefetch"))
    assert outcomes(done) == ["ok", "rejected"]
    await asyncio.sleep(1.05)
    service.submit(request(0.01, kind="prefetch"))
    assert service.in_use == 1
    await service.close()
