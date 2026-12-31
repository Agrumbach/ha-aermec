"""Klima-Entitäten der Innengeräte."""

from __future__ import annotations

from typing import Any

from homeassistant.components.climate import (
    ATTR_FAN_MODE,
    ATTR_HVAC_MODE,
    FAN_AUTO,
    FAN_HIGH,
    FAN_LOW,
    FAN_MEDIUM,
    ClimateEntity,
    ClimateEntityFeature,
    HVACAction,
    HVACMode,
)
from homeassistant.const import ATTR_TEMPERATURE, UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.restore_state import RestoreEntity

from .const import (
    FAN_STOPPED,
    MAX_TEMP,
    MIN_TEMP,
    MODE_COOL,
    MODE_FAN_ONLY,
    MODE_HEAT,
)
from .coordinator import AermecConfigEntry, AermecCoordinator
from .entity import AermecIduEntity

PARALLEL_UPDATES = 0

SELECTABLE_MODES = {
    HVACMode.HEAT: MODE_HEAT,
    HVACMode.COOL: MODE_COOL,
    HVACMode.FAN_ONLY: MODE_FAN_ONLY,
}
# Gelesene Werte weichen ab 5 von den geschriebenen ab. Was hier zusätzlich
# steht, lässt sich nur am Gerät einstellen und wird lediglich angezeigt.
REPORTED_MODES = {
    1: (HVACMode.COOL, HVACAction.COOLING),
    2: (HVACMode.DRY, HVACAction.DRYING),
    3: (HVACMode.FAN_ONLY, HVACAction.FAN),
    4: (HVACMode.HEAT, HVACAction.HEATING),
    5: (HVACMode.AUTO, HVACAction.COOLING),
    6: (HVACMode.AUTO, HVACAction.HEATING),
}
FAN_MODES = {
    FAN_AUTO: 1,
    FAN_LOW: 2,
    "medium_low": 3,
    FAN_MEDIUM: 4,
    "medium_high": 5,
    FAN_HIGH: 6,
    "turbo": 7,
}


async def async_setup_entry(
    hass: HomeAssistant,
    entry: AermecConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Je Innengerät eine Klima-Entität anlegen."""
    coordinator = entry.runtime_data
    async_add_entities(AermecClimate(coordinator, idu) for idu in coordinator.idus)


class AermecClimate(AermecIduEntity, ClimateEntity, RestoreEntity):
    """Innengerät als Klima-Entität."""

    _attr_name = None
    _attr_translation_key = "idu"
    _attr_fan_modes = list(FAN_MODES)
    _attr_fan_mode = None
    _attr_native_temperature_unit = UnitOfTemperature.CELSIUS
    _attr_min_temp = MIN_TEMP
    _attr_max_temp = MAX_TEMP
    _attr_target_temperature_step = 1
    _attr_supported_features = (
        ClimateEntityFeature.TARGET_TEMPERATURE
        | ClimateEntityFeature.FAN_MODE
        | ClimateEntityFeature.TURN_ON
        | ClimateEntityFeature.TURN_OFF
    )

    def __init__(self, coordinator: AermecCoordinator, idu: int) -> None:
        """Klima-Entität anlegen."""
        super().__init__(coordinator, idu, "climate")

    async def async_added_to_hass(self) -> None:
        """Zuletzt gewählte Lüfterstufe wiederherstellen, sie ist nicht lesbar."""
        await super().async_added_to_hass()
        if state := await self.async_get_last_state():
            fan_mode = state.attributes.get(ATTR_FAN_MODE)
            self._attr_fan_mode = fan_mode if fan_mode in FAN_MODES else None

    @property
    def hvac_modes(self) -> list[HVACMode]:
        """Wählbare Betriebsarten, ergänzt um eine am Gerät eingestellte andere."""
        modes = [HVACMode.OFF, *SELECTABLE_MODES]
        if self.available and (mode := self.hvac_mode) and mode not in modes:
            modes.append(mode)
        return modes

    @property
    def hvac_mode(self) -> HVACMode | None:
        """Aktuelle Betriebsart."""
        if self._state.is_on is None:
            return None
        if not self._state.is_on:
            return HVACMode.OFF
        return REPORTED_MODES.get(self._state.mode, (None, None))[0]

    @property
    def hvac_action(self) -> HVACAction | None:
        """Was das Gerät gerade tut, bei stehendem Lüfter pausiert es."""
        if self._state.is_on is None:
            return None
        if not self._state.is_on:
            return HVACAction.OFF
        if self._state.fan == FAN_STOPPED:
            return HVACAction.IDLE
        return REPORTED_MODES.get(self._state.mode, (None, None))[1]

    @property
    def native_current_temperature(self) -> float:
        """Gemessene Raumtemperatur."""
        return self._state.current_temp

    @property
    def native_target_temperature(self) -> float:
        """Eingestellte Solltemperatur."""
        return self._state.target_temp

    async def async_set_hvac_mode(self, hvac_mode: HVACMode) -> None:
        """Betriebsart setzen, dabei bei Bedarf ein- oder ausschalten."""
        if hvac_mode == HVACMode.OFF:
            await self.async_turn_off()
            return
        # Erst die Betriebsart, damit das Gerät nicht in der alten anläuft.
        if (value := SELECTABLE_MODES.get(hvac_mode)) is not None:
            await self.coordinator.async_set_mode(self._idu, value)
        if not self._state.is_on:
            await self.async_turn_on()

    async def async_set_temperature(self, **kwargs: Any) -> None:
        """Solltemperatur und optional die Betriebsart setzen."""
        if (temperature := kwargs.get(ATTR_TEMPERATURE)) is not None:
            await self.coordinator.async_set_target_temp(self._idu, temperature)
        if (hvac_mode := kwargs.get(ATTR_HVAC_MODE)) is not None:
            await self.async_set_hvac_mode(hvac_mode)

    async def async_set_fan_mode(self, fan_mode: str) -> None:
        """Lüfterstufe setzen."""
        await self.coordinator.async_set_fan(self._idu, FAN_MODES[fan_mode])
        self._attr_fan_mode = fan_mode
        self.async_write_ha_state()

    async def async_turn_on(self) -> None:
        """In der zuletzt gewählten Betriebsart einschalten."""
        await self.coordinator.async_set_power(self._idu, True)

    async def async_turn_off(self) -> None:
        """Ausschalten."""
        await self.coordinator.async_set_power(self._idu, False)
