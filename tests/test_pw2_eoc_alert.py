"""Powerwall 2 end-of-charge is normal operation, while preserving its code."""

from datetime import UTC, datetime, timedelta

from custom_components.tesla_tedapi.alerts import SEVERITY_STATUS, AlertTracker, describe, level, summary


def test_pw2_end_of_charge_status():
    code = "POD_w110_SW_EOC"
    assert describe(code) == (SEVERITY_STATUS, "Battery fully charged")
    assert level([code]) == "ok"
    assert summary([code]) == "Battery fully charged"
    tracker = AlertTracker()
    now = datetime.now(UTC)
    tracker.update([], {}, now)
    changes = tracker.update([code], {"Battery A": [code]}, now)
    assert changes[0].name == code
    assert changes[0].severity == SEVERITY_STATUS
    assert tracker.details()[0]["alert"] == code
    assert tracker.problems(now + timedelta(hours=1)) == []
