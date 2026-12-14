import pytest

from shedwatch.metrics import Metrics


def test_success_counts_unfinished_as_failed():
    metrics = Metrics(100.0)
    for arrival in (100.1, 100.2, 100.3, 100.4):
        metrics.arrived("play", arrival)
    metrics.done("play", 100.1, "ok", 0.05)
    metrics.done("play", 100.2, "late", 1.2)
    metrics.done("play", 100.3, "rejected", 0.0)  # 100.4 never finishes
    window = metrics.window(0, 2)
    assert window["success"]["play"] == 0.25
    assert window["ok_per_s"] == 0.5
    assert window["rejected_per_s"] == 0.5
    assert window["play_p99"] == 0.05  # the late one is not in it


def test_no_arrivals_gives_none():
    metrics = Metrics(0.0)
    metrics.arrived("browse", 0.5)
    window = metrics.window(0, 1)
    assert window["success"] == {"play": None, "browse": 0.0, "prefetch": None, "telemetry": None}
    assert window["play_p99"] is None


def test_window_is_by_arrival_second():
    metrics = Metrics(10.0)
    for second, latency in ((0, 0.9), (1, 0.05), (2, 0.9)):
        arrival = 10.0 + second + 0.5
        metrics.arrived("play", arrival)
        metrics.done("play", arrival, "ok", latency)  # finishes after the window, still counted in it
    assert metrics.window(1, 2)["play_p99"] == 0.05
    assert metrics.window(1, 2)["ok_per_s"] == 1.0
    assert metrics.window(0, 3)["play_p99"] == 0.9
    with pytest.raises(ValueError):
        metrics.window(0.5, 2)
