"""Sensoren der Innengeräte."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import EntityCategory, UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import AermecConfigEntry, AermecCoordinator, IduState
from .entity import AermecGatewayEntity, AermecIduEntity

PARALLEL_UPDATES = 0


@dataclass(frozen=True, kw_only=True)
class AermecSensorDescription(SensorEntityDescription):
    """Sensorbeschreibung mit Zugriff auf den Gerätezustand."""

    value_fn: Callable[[IduState], float | str | None]


FAN_SPEEDS = {
    1: "stopped",
    2: "super_low",
    3: "low",
    4: "medium_low",
    5: "medium",
    6: "medium_high",
    7: "high",
    8: "super_high",
    9: "quiet_1",
    10: "quiet_2",
    11: "quiet_3",
}

SENSORS = (
    AermecSensorDescription(
        key="current_temp",
        translation_key="current_temp",
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        suggested_display_precision=1,
        value_fn=lambda state: state.current_temp,
    ),
    AermecSensorDescription(
        key="target_temp",
        translation_key="target_temp",
        device_class=SensorDeviceClass.TEMPERATURE,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        suggested_display_precision=1,
        value_fn=lambda state: state.target_temp,
    ),
    AermecSensorDescription(
        key="fan_speed",
        translation_key="fan_speed",
        device_class=SensorDeviceClass.ENUM,
        options=list(FAN_SPEEDS.values()),
        value_fn=lambda state: FAN_SPEEDS.get(state.fan),
    ),
    # Rohwert 170/85 für eigene Vorlagen.
    AermecSensorDescription(
        key="power_raw",
        translation_key="power_raw",
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
        value_fn=lambda state: state.power,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: AermecConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Sensoren je Innengerät anlegen."""
    coordinator = entry.runtime_data
    async_add_entities([AermecOutdoorTemperature(coordinator)])
    async_add_entities(
        AermecSensor(coordinator, idu, description)
        for idu in coordinator.idus
        for description in SENSORS
    )


class AermecSensor(AermecIduEntity, SensorEntity):
    """Messwert eines Innengeräts."""

    entity_description: AermecSensorDescription

    def __init__(
        self,
        coordinator: AermecCoordinator,
        idu: int,
        description: AermecSensorDescription,
    ) -> None:
        """Sensor anlegen."""
        super().__init__(coordinator, idu, description.key)
        self.entity_description = description

    @property
    def native_value(self) -> float | str | None:
        """Aktueller Wert."""
        return self.entity_description.value_fn(self._state)


class AermecOutdoorTemperature(AermecGatewayEntity, SensorEntity):
    """Außentemperatur am Außengerät."""

    _attr_translation_key = "outdoor_temp"
    _attr_device_class = SensorDeviceClass.TEMPERATURE
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_native_unit_of_measurement = UnitOfTemperature.CELSIUS
    _attr_suggested_display_precision = 1

    def __init__(self, coordinator: AermecCoordinator) -> None:
        """Sensor anlegen."""
        super().__init__(coordinator, "outdoor_temp")

    @property
    def native_value(self) -> float:
        """Aktueller Wert."""
        return self.coordinator.data.outdoor_temp
