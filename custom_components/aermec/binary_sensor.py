"""Verbindung, Störungen und Kompressor."""

from __future__ import annotations

from typing import Any

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import AermecConfigEntry, AermecCoordinator
from .entity import AermecGatewayEntity, AermecIduEntity

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: AermecConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Sensoren der Anlage und je Innengerät anlegen."""
    coordinator = entry.runtime_data
    async_add_entities(
        [
            AermecConnectivity(coordinator),
            AermecCompressor(coordinator),
            AermecOutdoorProblem(coordinator),
            *(AermecIduProblem(coordinator, idu) for idu in coordinator.idus),
        ]
    )


class AermecConnectivity(AermecGatewayEntity, BinarySensorEntity):
    """Zeigt, ob das Gateway antwortet."""

    _attr_device_class = BinarySensorDeviceClass.CONNECTIVITY
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator: AermecCoordinator) -> None:
        """Sensor anlegen."""
        super().__init__(coordinator, "connectivity")

    @property
    def available(self) -> bool:
        """Immer verfügbar, gerade der Ausfall soll sichtbar sein."""
        return True

    @property
    def is_on(self) -> bool:
        """Ob die letzte Abfrage gelungen ist."""
        return self.coordinator.last_update_success


class AermecCompressor(AermecGatewayEntity, BinarySensorEntity):
    """Zeigt, ob der Kompressor läuft."""

    _attr_translation_key = "compressor"
    _attr_device_class = BinarySensorDeviceClass.RUNNING

    def __init__(self, coordinator: AermecCoordinator) -> None:
        """Sensor anlegen."""
        super().__init__(coordinator, "compressor")

    @property
    def is_on(self) -> bool:
        """Betriebszustand."""
        return self.coordinator.data.compressor_on


class AermecOutdoorProblem(AermecGatewayEntity, BinarySensorEntity):
    """Störung am Außengerät."""

    _attr_translation_key = "outdoor_problem"
    _attr_device_class = BinarySensorDeviceClass.PROBLEM

    def __init__(self, coordinator: AermecCoordinator) -> None:
        """Sensor anlegen."""
        super().__init__(coordinator, "outdoor_problem")

    @property
    def is_on(self) -> bool:
        """Ob eine Störung ansteht."""
        return bool(self.coordinator.data.outdoor_errors)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Anstehende Störungen, die Oberfläche zeigt sie übersetzt an."""
        return {"errors": list(self.coordinator.data.outdoor_errors)}


class AermecIduProblem(AermecIduEntity, BinarySensorEntity):
    """Störung an einem Innengerät."""

    _attr_translation_key = "problem"
    _attr_device_class = BinarySensorDeviceClass.PROBLEM

    def __init__(self, coordinator: AermecCoordinator, idu: int) -> None:
        """Sensor anlegen."""
        super().__init__(coordinator, idu, "problem")

    @property
    def available(self) -> bool:
        """Auch bei nicht erreichbarem Innengerät, das ist selbst eine Störung."""
        return self.coordinator.last_update_success

    @property
    def is_on(self) -> bool:
        """Ob eine Störung ansteht."""
        return bool(self._state.errors) or not self._state.online

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Anstehende Störungen, die Oberfläche zeigt sie übersetzt an."""
        errors = list(self._state.errors)
        if not errors and not self._state.online:
            errors.append("not_registered")
        return {"errors": errors}
