"""Einrichtung über die Oberfläche."""

from __future__ import annotations

from typing import Any

import voluptuous as vol
from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.const import CONF_HOST, CONF_PORT, CONF_SCAN_INTERVAL
from homeassistant.helpers import config_validation as cv

from .const import (
    CONF_IDU_COUNT,
    CONF_UNIT_ID,
    DEFAULT_PORT,
    DEFAULT_SCAN_INTERVAL,
    DEFAULT_UNIT_ID,
    DOMAIN,
    MAX_IDU_COUNT,
)
from .coordinator import async_read_plant
from .modbus import ModbusConnectionError, ModbusError, ModbusTcpClient

DATA_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_HOST): cv.string,
        vol.Required(CONF_PORT, default=DEFAULT_PORT): cv.port,
        vol.Required(CONF_UNIT_ID, default=DEFAULT_UNIT_ID): vol.All(
            vol.Coerce(int), vol.Range(min=0, max=255)
        ),
        vol.Required(CONF_IDU_COUNT): vol.All(
            vol.Coerce(int), vol.Range(min=1, max=MAX_IDU_COUNT)
        ),
        vol.Required(CONF_SCAN_INTERVAL, default=DEFAULT_SCAN_INTERVAL): vol.All(
            vol.Coerce(int), vol.Range(min=5, max=3600)
        ),
    }
)


async def _async_test_connection(data: dict[str, Any]) -> dict[str, str]:
    """Anlage einmal lesen, liefert die Fehler für das Formular."""
    client = ModbusTcpClient(data[CONF_HOST], data[CONF_PORT], data[CONF_UNIT_ID])
    try:
        await async_read_plant(client, data[CONF_IDU_COUNT])
    except ModbusConnectionError:
        return {"base": "cannot_connect"}
    except ModbusError:
        return {"base": "invalid_response"}
    finally:
        await client.close()
    return {}


class AermecConfigFlow(ConfigFlow, domain=DOMAIN):
    """Fragt die Verbindungsdaten ab."""

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Neue Anlage einrichten."""
        errors: dict[str, str] = {}
        if user_input is not None:
            self._async_abort_entries_match(
                {key: user_input[key] for key in (CONF_HOST, CONF_PORT, CONF_UNIT_ID)}
            )
            errors = await _async_test_connection(user_input)
            if not errors:
                return self.async_create_entry(title="Aermec VRF", data=user_input)
        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(DATA_SCHEMA, user_input),
            errors=errors,
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Verbindungsdaten einer bestehenden Anlage ändern."""
        entry = self._get_reconfigure_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            errors = await _async_test_connection(user_input)
            if not errors:
                return self.async_update_reload_and_abort(entry, data=user_input)
        return self.async_show_form(
            step_id="reconfigure",
            data_schema=self.add_suggested_values_to_schema(
                DATA_SCHEMA, user_input or entry.data
            ),
            errors=errors,
        )
