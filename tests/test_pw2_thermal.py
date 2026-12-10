"""Tests for experimental PW2 thermal telemetry."""
import pytest

from custom_components.tesla_tedapi.pw2_thermal import (
    CELL_SIGNALS,
    FAN_SIGNALS,
    extract_thermal,
    numeric,
)


@pytest.mark.parametrize("value, expected", [
    (0, 0.0), (12.5, 12.5), (-5, -5.0), (None, None),
    (True, None), ("0", None), (float("nan"), None), (float("inf"), None),
])
def test_numeric(value, expected):
    assert numeric(value) == expected


def component(serial, signals):
    return {"serialNumber": serial, "signals": [
        {"name": name, "value": value} for name, value in signals.items()
    ]}


def test_extract_thermal():
    payload = {
        "esCan": {"bus": {"THC": [
            {"packageSerialNumber": "PACK1"},
            {"packageSerialNumber": "PACK2"},
        ]}},
        "components": {"msa": [
            component("PACK1", dict.fromkeys(FAN_SIGNALS.values(), 0)),
            component("MODULE1", {"PINV_HeatsinkTemp": 30}),
            component("MODULE1", dict(zip(CELL_SIGNALS.values(), [20, 25], strict=True))),
            component("PACK2", dict.fromkeys(FAN_SIGNALS.values(), 15)),
            component("MODULE2", {"PINV_HeatsinkTemp": 35}),
            component("MODULE2", dict(zip(CELL_SIGNALS.values(), [22, 28], strict=True))),
        ]},
    }
    result = extract_thermal(payload)
    assert result["PACK1"]["fan_duty"] == 0
    assert result["PACK2"]["fan_feedback"] == 15
    assert result["PACK1"]["cell_temp_min"] == 20
    assert result["PACK2"]["cell_temp_max"] == 28
    # An incomplete pairing must not assign another battery's cell readings.
    payload["components"]["msa"].pop(1)
    assert extract_thermal(payload)["PACK1"]["cell_temp_min"] is None


def test_empty_payload():
    assert extract_thermal({}) == {}
