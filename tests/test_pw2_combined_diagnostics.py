"""Validate real library output through combined PW2 integration diagnostics."""

from aiopytedapi.vitals import build_vitals

from custom_components.tesla_tedapi.coordinator import _extract_packs
from custom_components.tesla_tedapi.sensor import _pack_alert_sensors, _pack_raw_fan_sensors


def test_combined_component_alert_and_fan_telemetry():
    part = "3012170-05-C"
    msa = []
    for serial, module, current, suffix in (("A", "M1", 0, "A"), ("B", "M2", 16, "B")):
        msa.extend([
            {"serialNumber": serial, "signals": [
                {"name": "THC_AmbientTemp", "value": 20},
                {"name": "THC_LOG_PW_2_0_FanCurrent", "value": current},
            ], "activeAlerts": [{"name": f"THC_test_{suffix}"}]},
            {"serialNumber": module, "signals": [
                {"name": "PINV_HeatsinkTemp", "value": 38},
                {"name": "PINV_LifetimeEnergyCharged", "value": 1000},
            ], "activeAlerts": [{"name": f"PINV_test_{suffix}"}]},
            {"serialNumber": module, "signals": [
                {"name": "POD_MinCellTemp", "value": 19},
                {"name": "POD_MaxCellTemp", "value": 24},
            ], "activeAlerts": [{"name": f"POD_test_{suffix}"}]},
        ])
    controller = {
        "components": {"msa": msa},
        "esCan": {"bus": {"THC": [
            {"packageSerialNumber": serial, "packagePartNumber": part} for serial in ("A", "B")
        ]}},
    }
    packs = _extract_packs(build_vitals(controller, {"vin": "GATEWAY"}))
    data = {"local_ok": True, "packs": packs}
    for serial, current in (("A", 0), ("B", 16)):
        count, severity, _ = _pack_alert_sensors(serial, "Battery")
        assert count.value_fn(data) == 3
        assert severity.value_fn(data) == "notice"
        assert count.attrs_fn(data)["alerts"] == [f"PINV_test_{serial}", f"POD_test_{serial}", f"THC_test_{serial}"]
        assert _pack_raw_fan_sensors(serial, "Battery")[-1].value_fn(data) == current
        assert packs[serial]["cell_temp_min"] == 19
        assert packs[serial]["cell_temp_max"] == 24
        assert packs[serial]["inverter_energy_charged"] == 1
