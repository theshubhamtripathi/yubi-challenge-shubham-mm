"""INV-07: the drawdown kill switch latches and never un-trips."""

from __future__ import annotations

from mm_agent.risk.kill_switch import KillSwitch


def test_trips_on_drawdown_and_latches():
    ks = KillSwitch(drawdown_limit_micro=1_000)
    ks.update(0)
    ks.update(500)  # new peak at 500
    assert not ks.tripped
    assert ks.update(500 - 1_000)  # drawdown of 1000 from the peak -> trips
    assert ks.tripped


def test_stays_tripped_after_full_recovery():
    ks = KillSwitch(drawdown_limit_micro=1_000)
    ks.update(1_000)
    ks.update(-500)  # trips (1500 drawdown)
    assert ks.tripped
    for equity in (2_000, 5_000, 10_000):  # equity recovers well past the old peak
        ks.update(equity)
        assert ks.tripped  # latched


def test_does_not_trip_below_threshold():
    ks = KillSwitch(drawdown_limit_micro=1_000)
    ks.update(0)
    ks.update(900)
    ks.update(1)  # 899 drawdown, under the 1000 limit
    assert not ks.tripped
