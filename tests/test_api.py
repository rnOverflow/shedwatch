import asyncio
import time

import httpx
import pytest

from shedwatch import main, traffic
from shedwatch.config import KINDS
from shedwatch.live import LagWindow, Live
from shedwatch.metrics import Metrics

FIGURES = ("ok_per_s", "rejected_per_s", "play_p99")
ONE_POINT = 2.3  # seconds until a new run has its first settled second


@pytest.fixture
async def client(monkeypatch):
    monkeypatch.setattr(main, "live", Live())
    await main.live.start()
    transport = httpx.ASGITransport(app=main.app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        yield client
    await main.live.stop()


async def control(client, **body):
    response = await client.post("/control", json=body)
    assert response.status_code == 200, response.text


async def snapshot(client):
    return (await client.get("/snapshot")).json()


def generators():
    return [t for t in asyncio.all_tasks() if t.get_coro().__qualname__ == "Generator.run"]


def assert_no_figures(state):
    assert (state["valid"], state["series"]) == (False, [])
    assert [state[name] for name in FIGURES] == [None, None, None]


async def test_unknown_value_is_422_and_changes_nothing(client):
    before, run = await snapshot(client), main.live._run
    for body in ({"strategy": "fifo"}, {"scenario": "flood"}, {"hard": "maybe"},
                 {"hard": "yes"}, {"hard": 1},
                 {"strategy": "levels", "scenario": "flood"}, {"stratgy": "levels"}):
        assert (await client.post("/control", json=body)).status_code == 422, body
    after = await snapshot(client)
    for name in ("strategy", "scenario", "hard"):
        assert after[name] == before[name]
    assert main.live._run is run


async def test_strategy_change_discards_old_requests(client):
    await control(client, strategy="none", scenario="spike")
    await asyncio.sleep(ONE_POINT)
    old = main.live._run
    assert old.service.queued > 500
    assert (await snapshot(client))["series"]

    await control(client, strategy="limit", scenario="normal")
    assert (old.service.queued, old.service.in_use) == (0, 0)
    assert old.task.done()
    state = await snapshot(client)
    assert (state["strategy"], state["series"]) == ("limit", [])
    await asyncio.sleep(ONE_POINT)
    state = await snapshot(client)
    assert [point["t"] for point in state["series"]] == [0]
    assert state["series"][0]["success"]["play"] > 0.9
    assert state["rejected_per_s"] < 20
    assert main.live._run.service.queued == 0

    # Changes that arrive together still leave exactly one generator.
    await asyncio.gather(control(client, strategy="levels"), client.post("/reset"),
                         control(client, hard=True), control(client, strategy="none"))
    assert len(generators()) == 1
    state = await snapshot(client)
    assert (state["strategy"], state["hard"], state["series"]) == ("none", True, [])


async def test_scenario_change_keeps_series(client):
    await asyncio.sleep(ONE_POINT)
    run = main.live._run
    before = (await snapshot(client))["series"]
    assert before
    await control(client, scenario="spike")
    await asyncio.sleep(3.0)  # the spike starts at second 3, settled 1.1 s after it ends
    state = await snapshot(client)
    assert main.live._run is run
    assert state["series"][:len(before)] == before
    assert [state["series"][0]["scenario"], state["series"][-1]["scenario"]] == ["normal", "spike"]
    assert set(state["series"][-1]["success"]) == set(KINDS)


# "ok" is reported from a service task, "rejected" from inside submit in the generator task.
@pytest.mark.parametrize("crash", ["ok", "rejected", "schedule"])
async def test_crashed_task_gives_error_and_no_figures(client, monkeypatch, crash):
    await control(client, strategy="levels", hard=crash == "rejected")
    await asyncio.sleep(ONE_POINT)
    assert (await snapshot(client))["series"]
    done = Metrics.done

    def boom(*args):
        raise RuntimeError("boom")

    def broken_done(metrics, kind, arrival, outcome, latency):
        boom() if outcome == crash else done(metrics, kind, arrival, outcome, latency)

    if crash == "schedule":
        monkeypatch.setattr(traffic, "schedule", boom)
    else:
        monkeypatch.setattr(Metrics, "done", broken_done)
    await asyncio.sleep(1.2)
    state = await snapshot(client)
    assert state["error"] == "RuntimeError('boom')"
    assert_no_figures(state)


async def test_lagging_generator_is_not_valid_until_reset(client):
    await asyncio.sleep(ONE_POINT)
    assert (await snapshot(client))["valid"]
    time.sleep(0.5)  # blocks the loop, so the generator falls behind
    await asyncio.sleep(0.1)
    state = await snapshot(client)
    assert state["error"] is None
    assert_no_figures(state)
    await asyncio.sleep(1.0)
    assert_no_figures(await snapshot(client))
    await client.post("/reset")
    assert (await snapshot(client))["valid"]


def send(lags, second, lag, count=200):
    for _ in range(count):
        lags.record(second, lag)


def test_stall_in_a_long_run_is_invalid_while_it_is_on_the_chart():
    lags = LagWindow()
    for second in range(600):
        send(lags, second, 0.001)
    assert lags.on_time(540)
    send(lags, 600, 1.0)
    assert not lags.on_time(541)
    for second in range(601, 660):
        send(lags, second, 0.001)
    assert not lags.on_time(600)  # the stalled second is the oldest one shown
    assert lags.on_time(601)


def test_hiccup_in_a_new_run_is_allowed_but_a_stall_is_not_diluted_away():
    lags = LagWindow()
    send(lags, 0, 0.001, count=100)
    send(lags, 0, 0.2, count=20)  # 100 ms or so of traffic
    assert lags.on_time(0)
    send(lags, 1, 0.3, count=60)
    assert not lags.on_time(0)
    for second in range(2, 60):
        send(lags, second, 0.001)
    assert not lags.on_time(0)  # under 1% of the samples by now, but still on the chart


async def test_snapshot_right_after_a_long_stall(client):
    await asyncio.sleep(0.3)
    time.sleep(3.5)  # the loop stalls, and the dashboard asks before the generator wakes
    assert main.live.snapshot()["series"] == []
    await asyncio.sleep(0.1)
    assert_no_figures(await snapshot(client))


async def test_page_served(client):
    response = await client.get("/")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/html")
    assert "<canvas" in response.text
    assert "http://" not in response.text and "https://" not in response.text
