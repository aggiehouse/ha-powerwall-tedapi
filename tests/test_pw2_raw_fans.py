"""Test raw PW2 fan readings from the library through to sensor values."""

from aiopytedapi.queries import PW2_THC_FAN_SIGNAL_NAMES, QueryRole, get_query
from aiopytedapi.vitals import build_vitals

from custom_components.tesla_tedapi.coordinator import _extract_packs, _pw2_raw_fans
from custom_components.tesla_tedapi.sensor import _pack_raw_fan_sensors


def test_raw_fan_path():
    part = "3012170-05-C"
    names = PW2_THC_FAN_SIGNAL_NAMES
    for signal in names:
        assert signal in get_query(QueryRole.DEVICE_CONTROLLER_FULL).variables
    controller = {
        "components": {"msa": [
            {"serialNumber": "B", "signals": [{"name": n, "value": i} for i, n in enumerate(names)]},
            {"serialNumber": "A", "signals": [{"name": names[0], "value": 11}, {"name": names[1], "value": 12}]},
        ]},
        "esCan": {"bus": {"THC": [
            {"packageSerialNumber": serial, "packagePartNumber": part} for serial in ("A", "B")
        ]}},
    }
    packs = _extract_packs(build_vitals(controller, {"vin": "GATEWAY"}))
    expected_fields = ("fan_duty", "fan_feedback", "fan2_duty", "fan2_feedback", "fan_current")
    for serial, expected in (("A", [11, 12, None, None, None]), ("B", [0, 1, 2, 3, 4])):
        descriptions = _pack_raw_fan_sensors(serial, "Battery")
        assert [d.key for d in descriptions] == [f"pack_{serial}_{field}" for field in expected_fields]
        assert [d.value_fn({"packs": packs}) for d in descriptions] == expected
        assert all(d.native_unit_of_measurement is None for d in descriptions)


def test_invalid_raw_fan_values():
    part = "3012170-05-C"
    key = f"TETHC--{part}--A"
    for bad in (None, True, "invalid", float("nan"), float("inf")):
        assert _pw2_raw_fans({key: {PW2_THC_FAN_SIGNAL_NAMES[0]: bad}}, part, "A")["fan_duty"] is None
    assert _pw2_raw_fans({}, part, "A") == {}
    assert _pw2_raw_fans({key: {}}, "other", "A") == {}
