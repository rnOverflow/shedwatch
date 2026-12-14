import time

from scripts import report
from shedwatch import runner, traffic
from shedwatch.config import KINDS, SCENARIOS
from shedwatch.metrics import Metrics
from shedwatch.service import Service

SHORT = {"normal": 1.0, "stress": 3.0, "recovery": 1.0}


def test_each_scenario_gives_figures():
    for scenario in SCENARIOS:
        result = runner.run("levels", scenario, 1, **SHORT)
        assert result["valid"], (scenario, result)
        assert result["error"] is None
        assert 0 <= result["lag_p99"] <= result["lag_max"]
        assert all(result["stress"]["success"][kind] is not None for kind in KINDS)
        assert result["stress"]["ok_per_s"] > 0


def test_invalid_run_has_no_figures(monkeypatch):
    submit, stalls = Service.submit, [0.5]

    def stalled(service, request):
        if stalls:
            time.sleep(stalls.pop())  # blocks the loop, so the generator falls behind
        submit(service, request)

    monkeypatch.setattr(Service, "submit", stalled)
    result = runner.run("limit", "normal", 1, **SHORT)
    assert result["lag_p99"] > 0.05
    assert result["lag_max"] >= result["lag_p99"]
    assert (result["valid"], result["stress"], result["error"]) == (False, None, None)


def test_crashed_or_empty_run_is_invalid(monkeypatch):
    done = Metrics.done

    def raise_on(bad):
        def patched(metrics, kind, arrival, outcome, latency):
            if outcome == bad:
                raise RuntimeError(bad)
            done(metrics, kind, arrival, outcome, latency)
        return patched

    # "ok" is reported from a service task, "rejected" from inside submit, in the generator task.
    for outcome, hard in (("ok", False), ("rejected", True)):
        monkeypatch.setattr(Metrics, "done", raise_on(outcome))
        result = runner.run("levels", "normal", 1, hard, **SHORT)
        assert (result["valid"], result["stress"]) == (False, None)
        assert result["error"] == f"RuntimeError('{outcome}')"

    monkeypatch.setattr(Metrics, "done", done)
    monkeypatch.setattr(traffic, "schedule", lambda *args: [])
    result = runner.run("limit", "normal", 1, **SHORT)
    assert (result["valid"], result["stress"], result["error"]) == (False, None, None)


def fake_run(seed, play, p99, lag_max, valid=True):
    stress = {"success": {"play": play, "browse": 0.5, "prefetch": 0.25, "telemetry": None},
              "ok_per_s": 100.0 * seed, "rejected_per_s": 0.0, "play_p99": p99}
    return {"strategy": "limit", "hard": False, "scenario": "spike", "seed": seed, "valid": valid,
            "lag_p99": 0.007 if valid else 0.08, "lag_max": lag_max, "error": None,
            "stress": stress if valid else None}


def test_table_shows_invalid_count():
    runs = [fake_run(1, 0.9, 0.2, 0.012), fake_run(2, 0.8, None, 0.015),
            fake_run(3, 1.0, 0.1, 0.301, valid=False)]
    text = report.render(runs, seeds=(1, 2, 3), normal=10.0, stress=30.0, recovery=10.0)
    [row] = [line for line in text.splitlines() if line.startswith("| limit ")]
    assert [cell.strip() for cell in row.strip("|").split("|")] == [
        "limit", "85.0 (80.0-90.0)", "50.0 (50.0-50.0)", "25.0 (25.0-25.0)", "-",
        "150 (100-200)", "200 (200-200), 1 of 2 runs", "1 of 3", "301"]
    assert "Seeds: 1, 2, 3" in text
    assert "10 s normal, 30 s stress, 10 s recovery" in text
    assert "stress phase only" in text
