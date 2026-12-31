"""Gemeinsame Basis der Entitäten."""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import AermecCoordinator, IduState


class AermecIduEntity(CoordinatorEntity[AermecCoordinator]):
    """Entität eines Innengeräts."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: AermecCoordinator, idu: int, key: str) -> None:
        """Entität dem Gerät des Innengeräts zuordnen."""
        super().__init__(coordinator)
        entry_id = coordinator.config_entry.entry_id
        self._idu = idu
        self._attr_unique_id = f"{entry_id}_{idu}_{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, f"{entry_id}_{idu}")},
            name=f"IDU {idu}",
            manufacturer="Aermec",
            model="VRF indoor unit",
            via_device_id=coordinator.gateway_device_id,
        )

    @property
    def available(self) -> bool:
        """Nur verfügbar, wenn das Gateway das Innengerät erreicht."""
        return super().available and self._state.online

    @property
    def _state(self) -> IduState:
        return self.coordinator.data.idus[self._idu]


class AermecGatewayEntity(CoordinatorEntity[AermecCoordinator]):
    """Entität der Gesamtanlage."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: AermecCoordinator, key: str) -> None:
        """Entität dem Gateway zuordnen."""
        super().__init__(coordinator)
        entry_id = coordinator.config_entry.entry_id
        self._attr_unique_id = f"{entry_id}_{key}"
        self._attr_device_info = DeviceInfo(identifiers={(DOMAIN, entry_id)})
