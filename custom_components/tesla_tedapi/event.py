"""Alert events: one event each time the Powerwall raises or clears an alert."""
from __future__ import annotations

from homeassistant.components.event import EventEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant, callback

from .alerts import SEVERITY_STATUS, describe
from .const import CONF_STATUS_EVENTS
from .coordinator import TedapiConfigEntry, TedapiCoordinator
from .entity import AddConfigEntryEntitiesCallback, TedapiEntity, unit_device

# Coordinator-based: no limit on parallel updates.
PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: TedapiConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    if entry.runtime_data.coordinator.gateway_readings:  # alerts come from the gateway only
        coordinator = entry.runtime_data.coordinator
        async_add_entities([AlertEvent(coordinator)])
        known: set[str] = set()

        @callback
        def add_pack_events() -> None:
            for serial, pack in ((coordinator.data or {}).get("packs") or {}).items():
                if serial not in known and str(pack.get("part_number", "")).startswith("3012170-"):
                    known.add(serial)
                    async_add_entities([PackAlertEvent(coordinator, serial, pack["name"])])

        add_pack_events()
        entry.async_on_unload(coordinator.async_add_listener(add_pack_events))


class AlertEvent(TedapiEntity, EventEntity):
    """Shows alert changes in the device's activity and the logbook, and lets
    automations trigger on them. Status alerts (normal operation, such as
    "Export limited") are left out unless the option says otherwise: some come
    and go every few minutes."""

    _attr_translation_key = "alert"
    _attr_event_types = ["raised", "cleared"]

    def __init__(self, coordinator: TedapiCoordinator) -> None:
        super().__init__(coordinator, "alert_event")
        # The changes already fired: the coordinator also updates its
        # entities without a new reading (an option, a command's result),
        # and those must not fire the last reading's changes again.
        self._fired: list | None = None

    @property
    def _include_status(self) -> bool:
        # Read on every reading: the option changes without a reload.
        return bool(self.coordinator.config_entry.options.get(CONF_STATUS_EVENTS, False))

    @callback
    def _handle_coordinator_update(self) -> None:
        include_status = self._include_status
        changes = self.coordinator.alert_changes
        if changes is self._fired:
            changes = []
        self._fired = self.coordinator.alert_changes
        for change in changes:
            if change.severity == SEVERITY_STATUS and not include_status:
                continue
            self._trigger_event(change.kind, {
                "alert": change.name,
                "severity": change.severity,
                "description": change.description,
                "sources": change.sources,
            })
            # One state per change: _trigger_event only stores the event, so
            # without a write here a reading that raises or clears several
            # alerts would record the last one only (#55).
            self.async_write_ha_state()
        # Also writes availability when there was nothing to report.
        super()._handle_coordinator_update()


class PackAlertEvent(TedapiEntity, EventEntity):
    """Record changes for this package even if the same code is active elsewhere."""

    _attr_event_types = ["raised", "cleared"]
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator: TedapiCoordinator, serial: str, name: str) -> None:
        super().__init__(coordinator, f"pack_{serial}_alert_event", serial)
        self._serial = serial
        unit = unit_device(coordinator, serial)
        self._attr_translation_key = "unit_pack_alert" if unit else "pack_alert"
        if not unit:
            self._attr_translation_placeholders = {"pack": name}
        self._previous: set[str] | None = self._codes()

    def _codes(self) -> set[str] | None:
        pack = (self.data.get("packs") or {}).get(self._serial)
        if not self.data.get("local_ok") or pack is None or not self.data.get("full_read", True):
            return None
        return set(pack.get("alerts") or [])

    @callback
    def _handle_coordinator_update(self) -> None:
        current = self._codes()
        if current is not None:
            previous = self._previous
            self._previous = current
            if previous is not None:
                for kind, codes in (("raised", current - previous), ("cleared", previous - current)):
                    for code in sorted(codes):
                        severity, description = describe(code, self.coordinator.texts)
                        if severity == SEVERITY_STATUS and not self.coordinator.config_entry.options.get(
                            CONF_STATUS_EVENTS
                        ):
                            continue
                        self._trigger_event(kind, {"alert": code, "severity": severity, "description": description,
                                                   "serial": self._serial})
                        self.async_write_ha_state()
        super()._handle_coordinator_update()
