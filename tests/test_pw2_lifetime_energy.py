"""Powerwall 2 lifetime inverter energy diagnostics."""

from types import SimpleNamespace

import pytest

from custom_components.tesla_tedapi.coordinator import (
    ENERGY_RESET_POLLS,
    TedapiCoordinator,
    _pw2_lifetime_energy,
)
from custom_components.tesla_tedapi.sensor import _pack_lifetime_energy_sensors

PART = "3012170-05-C"
SERIAL = "TEST123"
KEY = f"TEPINV--{PART}--{SERIAL}"


@pytest.mark.parametrize("raw, expected", [
    (69890, 69.89), (0, 0.0), (None, None), (-1, None),
    (True, None), ("123", None), (float("nan"), None), (float("inf"), None),
])
def test_counter(raw, expected):
    result = _pw2_lifetime_energy({
        KEY: {"PINV_LifetimeEnergyCharged": raw, "PINV_LifetimeEnergyDischarged": 49565},
    }, PART, SERIAL)
    assert result["lifetime_charged_kwh"] == expected
    assert result["lifetime_discharged_kwh"] == 49.565
    if expected is None:
        assert result["lifetime_throughput_kwh"] is None
    else:
        assert result["lifetime_throughput_kwh"] == pytest.approx(expected + 49.565)


def test_missing_and_other_hardware():
    assert all(value is None for value in _pw2_lifetime_energy({}, PART, SERIAL).values())
    assert all(value is None for value in _pw2_lifetime_energy({KEY: []}, PART, SERIAL).values())
    assert _pw2_lifetime_energy({}, "OTHER", SERIAL) == {}


def test_descriptions():
    descriptions = _pack_lifetime_energy_sensors(SERIAL, "Battery")
    assert len(descriptions) == 3
    pack = {
        "lifetime_charged_kwh": 69.89,
        "lifetime_discharged_kwh": 49.565,
        "lifetime_throughput_kwh": 119.455,
    }
    for description in descriptions:
        field = description.key.removeprefix(f"pack_{SERIAL}_")
        assert description.value_fn({"packs": {SERIAL: pack}}) == pack[field]
        assert description.value_fn({"packs": {}}) is None
        expected_state = None if field == "lifetime_throughput_kwh" else "total_increasing"
        assert description.state_class == expected_state
        assert description.native_unit_of_measurement == "kWh"


def test_counter_reset_guard():
    coordinator = SimpleNamespace(_energy_last={}, _energy_lower={}, _energy_dip={})
    key = f"pack_{SERIAL}_lifetime_charged_kwh"
    take = lambda value: TedapiCoordinator._take_energy(coordinator, key, value)  # noqa: E731
    take(100000)
    assert coordinator._energy_last[key] == 100
    for value in (None, 0, 99000):
        take(value)
        assert coordinator._energy_last[key] == 100
    for _ in range(ENERGY_RESET_POLLS - 1):
        take(1000)
        assert coordinator._energy_last[key] == 100
    take(1000)
    assert coordinator._energy_last[key] == 1
    take(2000)
    assert coordinator._energy_last[key] == 2
