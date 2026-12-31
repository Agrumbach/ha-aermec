"""Ein/Aus-Schalter der Innengeräte."""

from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import AermecConfigEntry, AermecCoordinator
from .entity import AermecIduEntity

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: AermecConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Je Innengerät einen Schalter anlegen."""
    coordinator = entry.runtime_data
    async_add_entities(AermecPowerSwitch(coordinator, idu) for idu in coordinator.idus)


class AermecPowerSwitch(AermecIduEntity, SwitchEntity):
    """Schaltet ein Innengerät ein und aus."""

    _attr_translation_key = "power"

    def __init__(self, coordinator: AermecCoordinator, idu: int) -> None:
        """Schalter anlegen."""
        super().__init__(coordinator, idu, "power")

    @property
    def is_on(self) -> bool | None:
        """Schaltzustand."""
        return self._state.is_on

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Einschalten."""
        await self.coordinator.async_set_power(self._idu, True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Ausschalten."""
        await self.coordinator.async_set_power(self._idu, False)
