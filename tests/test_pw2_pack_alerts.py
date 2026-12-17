"""Per-package alert reporting uses only this battery's component codes."""

from custom_components.tesla_tedapi.coordinator import _extract_packs
from custom_components.tesla_tedapi.sensor import _pack_alert_sensors


def test_pw2_alert_attribution():
    part = "3012170-05-C"
    def key(component, serial):
        return f"{component}--{part}--{serial}"

    vitals = {
        key("TEPOD", "A"): {"alerts": ["POD_A", "duplicate"]},
        key("TEPINV", "A"): {"alerts": ["PINV_A", "duplicate"]},
        key("TETHC", "A"): {"alerts": ["THC_A", None]},
        key("TEPOD", "B"): {"alerts": []},
        key("TEPINV", "B"): {"alerts": ["PINV_B"]},
        key("TETHC", "B"): {"alerts": []},
        key("TEPINV", "C"): {"alerts": ["UNPAIRED"]},
    }
    packs = _extract_packs(vitals)
    assert packs["A"]["alerts"] == ["PINV_A", "POD_A", "THC_A", "duplicate"]
    assert packs["B"]["alerts"] == ["PINV_B"]
    assert packs["A"]["component_alerts"]["TETHC"] == ["THC_A"]
    data = {"local_ok": True, "packs": packs}
    count, severity, active = _pack_alert_sensors("A", "Battery A")
    assert count.value_fn(data) == 4
    assert severity.value_fn(data) == "notice"
    assert "THC_A" in active.value_fn(data)
    assert count.attrs_fn(data)["components"]["TEPINV"] == ["PINV_A", "duplicate"]
    assert all(sensor.value_fn({"packs": packs, "local_ok": False}) is None
               for sensor in (count, severity, active))
    assert all(sensor.value_fn({"packs": {}, "local_ok": True}) is None
               for sensor in (count, severity, active))


def test_empty_pw2_alerts():
    packs = _extract_packs({"TEPOD--3012170-05-C--A": {"alerts": []}})
    count, severity, _ = _pack_alert_sensors("A", "Battery")
    data = {"packs": packs, "local_ok": True}
    assert count.value_fn(data) == 0
    assert severity.value_fn(data) == "ok"
