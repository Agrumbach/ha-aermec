"""Aermec-VRF-Anlage über ein Modbus-TCP-Gateway."""

from __future__ import annotations

from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr

from .const import DOMAIN
from .coordinator import AermecConfigEntry, AermecCoordinator

PLATFORMS = [Platform.BINARY_SENSOR, Platform.CLIMATE, Platform.SENSOR, Platform.SWITCH]


async def async_setup_entry(hass: HomeAssistant, entry: AermecConfigEntry) -> bool:
    """Anlage einrichten."""
    coordinator = AermecCoordinator(hass, entry)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator

    gateway = dr.async_get(hass).async_get_or_create(
        config_entry_id=entry.entry_id,
        identifiers={(DOMAIN, entry.entry_id)},
        name="Aermec VRF",
        manufacturer="Aermec",
        model="Modbus gateway",
    )
    coordinator.gateway_device_id = gateway.id
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: AermecConfigEntry) -> bool:
    """Anlage entladen, der Koordinator schließt dabei die Verbindung."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
