"""Zyklische Abfrage der Anlage."""

from __future__ import annotations

import logging
from dataclasses import dataclass, replace
from datetime import timedelta

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST, CONF_PORT, CONF_SCAN_INTERVAL
from homeassistant.core import CALLBACK_TYPE, HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.event import async_call_later
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .const import (
    CONF_IDU_COUNT,
    CONF_UNIT_ID,
    DOMAIN,
    IDU_BLOCK_SIZE,
    IDU_COIL_BASE,
    IDU_COIL_SIZE,
    IDU_ERRORS,
    IDU_PRESENT_COIL,
    OFFSET_COMM_ERROR,
    OFFSET_COMPRESSOR,
    OFFSET_CURRENT_TEMP,
    OFFSET_FAN,
    OFFSET_MODE,
    OFFSET_POWER,
    OFFSET_TARGET_TEMP,
    OUTDOOR_COIL_BASE,
    OUTDOOR_COIL_COUNT,
    OUTDOOR_ERRORS,
    OUTDOOR_TEMP_ADDRESS,
    POWER_OFF,
    POWER_ON,
    TEMP_SCALE,
    idu_base_address,
)
from .modbus import ModbusError, ModbusTcpClient

_LOGGER = logging.getLogger(__name__)

# Sekunden nach einem Schreibbefehl bis zum Nachlesen. An der Anlage lieferte
# das Gateway den neuen Wert erst nach 2,3 bis 3,3 Sekunden.
REFRESH_DELAY = 5
# Je Anfrage sind höchstens 127 Register und 2000 Coils erlaubt.
IDUS_PER_REGISTER_READ = 5
IDUS_PER_COIL_READ = 30

type AermecConfigEntry = ConfigEntry[AermecCoordinator]


@dataclass(frozen=True, slots=True)
class IduState:
    """Zustand eines Innengeräts."""

    online: bool
    power: int
    mode: int
    target_temp: float
    fan: int
    current_temp: float
    errors: tuple[str, ...]

    @property
    def is_on(self) -> bool | None:
        """Ein/Aus oder None bei einem unbekannten Registerwert."""
        return {POWER_ON: True, POWER_OFF: False}.get(self.power)


@dataclass(frozen=True, slots=True)
class PlantState:
    """Zustand der ganzen Anlage."""

    idus: dict[int, IduState]
    outdoor_temp: float
    compressor_on: bool
    outdoor_errors: tuple[str, ...]


def _temperature(value: int) -> float:
    return (value - 0x10000 if value & 0x8000 else value) / TEMP_SCALE


def _active(names: dict[int, str], bits: list[bool]) -> tuple[str, ...]:
    return tuple(name for offset, name in names.items() if bits[offset])


async def async_read_plant(client: ModbusTcpClient, idu_count: int) -> PlantState:
    """Alle Innengeräte und das Außengerät lesen."""
    words: list[int] = []
    for start in range(0, idu_count, IDUS_PER_REGISTER_READ):
        count = min(IDUS_PER_REGISTER_READ, idu_count - start)
        words += await client.read_holding(
            idu_base_address(start + 1), count * IDU_BLOCK_SIZE
        )
    bits: list[bool] = []
    for start in range(0, idu_count, IDUS_PER_COIL_READ):
        count = min(IDUS_PER_COIL_READ, idu_count - start)
        bits += await client.read_coils(
            IDU_COIL_BASE + start * IDU_COIL_SIZE, count * IDU_COIL_SIZE
        )
    present = await client.read_coils(IDU_PRESENT_COIL, idu_count)
    (outdoor_temp,) = await client.read_holding(OUTDOOR_TEMP_ADDRESS, 1)
    outdoor_bits = await client.read_coils(OUTDOOR_COIL_BASE, OUTDOOR_COIL_COUNT)

    idus = {}
    for index in range(idu_count):
        block = words[index * IDU_BLOCK_SIZE :]
        idu_bits = bits[index * IDU_COIL_SIZE :]
        idus[index + 1] = IduState(
            online=present[index] and not idu_bits[OFFSET_COMM_ERROR],
            power=block[OFFSET_POWER],
            mode=block[OFFSET_MODE],
            target_temp=_temperature(block[OFFSET_TARGET_TEMP]),
            fan=block[OFFSET_FAN],
            current_temp=_temperature(block[OFFSET_CURRENT_TEMP]),
            errors=_active(IDU_ERRORS, idu_bits),
        )
    return PlantState(
        idus=idus,
        outdoor_temp=_temperature(outdoor_temp),
        compressor_on=outdoor_bits[OFFSET_COMPRESSOR],
        outdoor_errors=_active(OUTDOOR_ERRORS, outdoor_bits),
    )


class AermecCoordinator(DataUpdateCoordinator[PlantState]):
    """Liest die Anlage und nimmt Schreibbefehle entgegen."""

    config_entry: AermecConfigEntry

    def __init__(self, hass: HomeAssistant, entry: AermecConfigEntry) -> None:
        """Client aus dem Konfigurationseintrag aufbauen."""
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=timedelta(seconds=entry.data[CONF_SCAN_INTERVAL]),
        )
        self.client = ModbusTcpClient(
            entry.data[CONF_HOST], entry.data[CONF_PORT], entry.data[CONF_UNIT_ID]
        )
        self.idus = range(1, entry.data[CONF_IDU_COUNT] + 1)
        self.gateway_device_id: str | None = None
        self._cancel_refresh: CALLBACK_TYPE | None = None

    async def _async_update_data(self) -> PlantState:
        try:
            return await async_read_plant(self.client, len(self.idus))
        except ModbusError as err:
            raise UpdateFailed(
                translation_domain=DOMAIN,
                translation_key="update_failed",
                translation_placeholders={"error": str(err)},
            ) from err

    async def async_set_power(self, idu: int, on: bool) -> None:
        """Innengerät ein- oder ausschalten."""
        value = POWER_ON if on else POWER_OFF
        await self._async_write(idu, OFFSET_POWER, value)
        self._async_apply(idu, power=value)

    async def async_set_mode(self, idu: int, mode: int) -> None:
        """Betriebsart setzen."""
        await self._async_write(idu, OFFSET_MODE, mode)
        self._async_apply(idu, mode=mode)

    async def async_set_target_temp(self, idu: int, temperature: float) -> None:
        """Solltemperatur setzen, das Gerät nimmt nur ganze Grad an."""
        value = round(temperature) * TEMP_SCALE
        await self._async_write(idu, OFFSET_TARGET_TEMP, value)
        self._async_apply(idu, target_temp=value / TEMP_SCALE)

    async def async_set_fan(self, idu: int, value: int) -> None:
        """Lüfterstufe setzen. Gelesen wird dort die Drehzahl, nicht die Vorgabe."""
        await self._async_write(idu, OFFSET_FAN, value)
        self._async_apply(idu)

    async def _async_write(self, idu: int, offset: int, value: int) -> None:
        try:
            await self.client.write_register(idu_base_address(idu) + offset, value)
        except ModbusError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="write_failed",
                translation_placeholders={"idu": str(idu), "error": str(err)},
            ) from err

    @callback
    def _async_apply(self, idu: int, **changes: float) -> None:
        """Geschriebenen Wert sofort anzeigen und kurz darauf nachlesen."""
        state = replace(self.data.idus[idu], **changes)
        self.data = replace(self.data, idus={**self.data.idus, idu: state})
        self.async_update_listeners()
        self._async_cancel_refresh()
        self._cancel_refresh = async_call_later(
            self.hass, REFRESH_DELAY, self._async_delayed_refresh
        )

    async def _async_delayed_refresh(self, _now) -> None:
        self._cancel_refresh = None
        await self.async_refresh()

    @callback
    def _async_cancel_refresh(self) -> None:
        if self._cancel_refresh is not None:
            self._cancel_refresh()
            self._cancel_refresh = None

    async def async_shutdown(self) -> None:
        """Abfrage beenden und Verbindung schließen."""
        self._async_cancel_refresh()
        await super().async_shutdown()
        await self.client.close()
