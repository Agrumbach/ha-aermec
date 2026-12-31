"""Diagnosedaten mit allen Rohwerten, es wird nur gelesen."""

from __future__ import annotations

from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.const import CONF_HOST
from homeassistant.core import HomeAssistant

from .const import (
    IDU_BLOCK_SIZE,
    IDU_COIL_BASE,
    IDU_COIL_SIZE,
    OUTDOOR_COIL_BASE,
    OUTDOOR_COIL_COUNT,
    idu_base_address,
)
from .coordinator import AermecConfigEntry
from .modbus import ModbusError


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: AermecConfigEntry
) -> dict[str, Any]:
    """Konfiguration, Rohregister und gesetzte Coils ausgeben."""
    coordinator = entry.runtime_data
    client = coordinator.client
    registers: dict[str, list[int]] = {}
    coils: dict[str, list[int]] = {}
    result = {
        "config": async_redact_data(dict(entry.data), {CONF_HOST}),
        "last_update_success": coordinator.last_update_success,
        "registers": registers,
        "coils_set": coils,
    }

    async def read_coils(name: str, address: int, count: int) -> None:
        bits = await client.read_coils(address, count)
        coils[name] = [address + offset for offset, bit in enumerate(bits) if bit]

    try:
        registers["Gateway 89-92"] = await client.read_holding(89, 4)
        registers["Outdoor unit 6502-6508"] = await client.read_holding(6502, 7)
        await read_coils("Outdoor unit", OUTDOOR_COIL_BASE, OUTDOOR_COIL_COUNT)
        for idu in coordinator.idus:
            base = idu_base_address(idu)
            registers[f"IDU {idu} from {base}"] = await client.read_holding(
                base, IDU_BLOCK_SIZE
            )
            await read_coils(
                f"IDU {idu}", IDU_COIL_BASE + IDU_COIL_SIZE * (idu - 1), IDU_COIL_SIZE
            )
    except ModbusError as err:
        result["error"] = str(err)
    return result
