"""Per-package alert reporting uses only this battery's component codes."""

from types import SimpleNamespace

from custom_components.tesla_tedapi.binary_sensor import PackAlertProblemSensor
from custom_components.tesla_tedapi.coordinator import _extract_packs
from custom_components.tesla_tedapi.entity import TedapiEntity
from custom_components.tesla_tedapi.event import PackAlertEvent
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
    packs = _extract_packs({"TEPOD--1092170-05-J--A": {"alerts": []},
                            "TETHC--1092170-05-J--A": {"alerts": []}})
    count, severity, _ = _pack_alert_sensors("A", "Battery")
    data = {"packs": packs, "local_ok": True}
    assert count.value_fn(data) == 0
    assert severity.value_fn(data) == "ok"


def test_individual_problem_and_events(monkeypatch):
    from custom_components.tesla_tedapi import binary_sensor, event
    from custom_components.tesla_tedapi.texts import ENGLISH

    data = {"local_ok": True, "full_read": True, "packs": {"A": {"alerts": []}, "B": {"alerts": []}}}
    coordinator = SimpleNamespace(data=data, texts=ENGLISH, config_entry=SimpleNamespace(options={}))
    fired = []

    def init(entity, coordinator, key, unit=None):
        entity.coordinator = coordinator

    monkeypatch.setattr(TedapiEntity, "__init__", init)
    monkeypatch.setattr(TedapiEntity, "_handle_coordinator_update", lambda self: None)
    monkeypatch.setattr(binary_sensor, "unit_device", lambda coordinator, serial: None)
    monkeypatch.setattr(event, "unit_device", lambda coordinator, serial: None)
    monkeypatch.setattr(PackAlertEvent, "async_write_ha_state", lambda self: None)
    monkeypatch.setattr(PackAlertEvent, "_trigger_event", lambda self, kind, attrs: fired.append((kind, attrs)))
    a = PackAlertEvent(coordinator, "A", "Battery A")
    b = PackAlertEvent(coordinator, "B", "Battery B")
    problem = PackAlertProblemSensor(coordinator, "A", "Battery A")
    assert not problem.is_on
    data["packs"]["A"]["alerts"] = ["BatteryFault", "SystemConnectedToGrid"]
    a._handle_coordinator_update()
    b._handle_coordinator_update()
    assert problem.is_on
    assert [(kind, attrs["serial"], attrs["alert"]) for kind, attrs in fired] == [("raised", "A", "BatteryFault")]
    data["packs"]["B"]["alerts"] = ["BatteryFault"]
    a._handle_coordinator_update()
    b._handle_coordinator_update()
    assert fired[-1][1]["serial"] == "B"
    data["local_ok"] = False
    data["packs"] = {}
    a._handle_coordinator_update()
    b._handle_coordinator_update()
    assert len(fired) == 2
    data["local_ok"] = True
    data["packs"] = {"A": {"alerts": []}, "B": {"alerts": ["BatteryFault"]}}
    a._handle_coordinator_update()
    b._handle_coordinator_update()
    assert fired[-1][0] == "cleared"
    assert fired[-1][1]["serial"] == "A"
    assert not problem.is_on
