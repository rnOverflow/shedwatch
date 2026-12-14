import pytest

from shedwatch import config
from shedwatch.policies import State, admit


def state(in_use=0, play_in_use=0, play_peak=0, slow_share=0.0):
    return State(in_use, play_in_use, play_peak, slow_share)


def decisions(strategy, s, hard=False):
    return {kind: admit(strategy, kind, s, hard) for kind in config.KINDS}


def test_none_queues_when_full():
    assert set(decisions("none", state(in_use=19)).values()) == {"run"}
    assert set(decisions("none", state(in_use=20)).values()) == {"queue"}


def test_limit_rejects_any_kind_when_full():
    assert set(decisions("limit", state(in_use=19)).values()) == {"run"}
    assert set(decisions("limit", state(in_use=20)).values()) == {"reject"}


def test_play_first_reserves_recent_play_slots():
    busy = state(in_use=14, play_in_use=2, play_peak=8)
    assert admit("play-first", "prefetch", busy) == "reject"
    assert admit("play-first", "play", busy) == "run"

    quiet = state(in_use=14, play_in_use=2, play_peak=2)
    assert admit("play-first", "prefetch", quiet) == "run"

    assert set(decisions("play-first", state(in_use=20)).values()) == {"reject"}


def test_levels_sheds_lowest_first():
    assert decisions("levels", state(in_use=13)) == {
        "play": "run", "browse": "run", "prefetch": "run", "telemetry": "reject"}
    assert decisions("levels", state(in_use=17)) == {
        "play": "run", "browse": "reject", "prefetch": "reject", "telemetry": "reject"}
    assert set(decisions("levels", state(in_use=20)).values()) == {"reject"}


def test_levels_latency_signal():
    assert decisions("levels", state(slow_share=0.75)) == {
        "play": "run", "browse": "run", "prefetch": "reject", "telemetry": "reject"}


def test_hard_sheds_play_too():
    assert set(decisions("levels", state(in_use=1), hard=True).values()) == {"run"}
    assert set(decisions("levels", state(in_use=2), hard=True).values()) == {"reject"}
    assert set(decisions("levels", state(slow_share=0.1), hard=True).values()) == {"reject"}


def test_unknown_names_raise():
    with pytest.raises(ValueError):
        admit("random", "play", state())
    with pytest.raises(ValueError):
        admit("none", "search", state())


@pytest.mark.parametrize("in_use, rejected", [
    (11, set()),
    (12, {"telemetry"}),
    (13, {"telemetry"}),
    (14, {"telemetry", "prefetch"}),
    (16, {"telemetry", "prefetch"}),
    (17, {"telemetry", "prefetch", "browse"}),
])
def test_levels_threshold_boundaries(in_use, rejected):
    got = decisions("levels", state(in_use=in_use))
    assert {kind for kind, decision in got.items() if decision == "reject"} == rejected
