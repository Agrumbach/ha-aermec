"""Tests der Aermec-Integration gegen eine simulierte Anlage."""

import json
from datetime import timedelta
from pathlib import Path

import pytest
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import State
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util
from pytest_homeassistant.common import (
    MockConfigEntry,
    async_fire_time_changed,
    mock_restore_cache,
)

from custom_components.aermec import const
from custom_components.aermec.diagnostics import async_get_config_entry_diagnostics


def entity_id(hass, entry, domain, idu, key):
    return er.async_get(hass).async_get_entity_id(
        domain, "aermec", f"{entry.entry_id}_{idu}_{key}"
    )


async def call(hass, domain, service, entity, **data):
    await hass.services.async_call(
        domain, service, {"entity_id": entity, **data}, blocking=True
    )


async def poll(hass, coordinator):
    await coordinator.async_refresh()
    await hass.async_block_till_done()


async def test_states(hass, entry, gateway):
    """Ist- und Solltemperatur sowie Betriebsart stammen aus den richtigen Registern."""
    climate = hass.states.get(entity_id(hass, entry, "climate", 18, "climate"))
    assert climate.state == "heat"
    assert climate.attributes["current_temperature"] == 21
    assert climate.attributes["temperature"] == 17
    assert climate.attributes["hvac_modes"] == ["off", "heat", "cool", "fan_only"]

    assert (
        hass.states.get(entity_id(hass, entry, "climate", 10, "climate")).state == "off"
    )
    assert (
        hass.states.get(entity_id(hass, entry, "climate", 3, "climate")).state
        == "fan_only"
    )
    assert (
        hass.states.get(entity_id(hass, entry, "sensor", 3, "current_temp")).state
        == "27.0"
    )
    assert (
        hass.states.get(entity_id(hass, entry, "sensor", 3, "target_temp")).state
        == "23.0"
    )
    assert hass.states.get(entity_id(hass, entry, "switch", 9, "power")).state == "off"
    assert len(hass.states.async_entity_ids("climate")) == 19
    assert gateway.connections == 1
    # 19 Geräte in 4 Registerabfragen, dazu Störungen, Online-Status, Außengerät
    assert gateway.reads == 4 + 1 + 1 + 2


async def test_negative_temperature(hass, entry, gateway):
    """Temperaturen unter null werden vorzeichenrichtig gelesen."""
    gateway.registers[316] = 0x10000 - 35
    await poll(hass, entry.runtime_data)
    assert (
        hass.states.get(entity_id(hass, entry, "sensor", 9, "current_temp")).state
        == "-3.5"
    )


async def test_unusual_values(hass, entry, gateway):
    """Am Gerät gewählte Automatik wird angezeigt, unbekannter Status nicht erraten."""
    gateway.registers[103] = 6
    gateway.registers[127] = 0
    await poll(hass, entry.runtime_data)
    auto = hass.states.get(entity_id(hass, entry, "climate", 1, "climate"))
    assert auto.state == "auto"
    assert "auto" in auto.attributes["hvac_modes"]
    assert (
        hass.states.get(entity_id(hass, entry, "climate", 2, "climate")).state
        == "unknown"
    )
    assert (
        hass.states.get(entity_id(hass, entry, "switch", 2, "power")).state == "unknown"
    )


async def test_hvac_action(hass, entry):
    """Heizt, pausiert bei stehendem Lüfter, lüftet oder ist aus."""
    expected = {2: "heating", 1: "idle", 3: "fan", 4: "off"}
    for idu, action in expected.items():
        state = hass.states.get(entity_id(hass, entry, "climate", idu, "climate"))
        assert state.attributes["hvac_action"] == action


async def test_fan(hass, entry, gateway):
    """Vorgabe wird geschrieben und gemerkt, der Sensor zeigt die Drehzahl."""
    climate = entity_id(hass, entry, "climate", 2, "climate")
    sensor = entity_id(hass, entry, "sensor", 2, "fan_speed")
    assert hass.states.get(sensor).state == "low"
    assert hass.states.get(climate).attributes["fan_mode"] is None

    await call(hass, "climate", "set_fan_mode", climate, fan_mode="high")
    assert gateway.writes == [(130, 6)]
    await poll(hass, entry.runtime_data)
    assert hass.states.get(climate).attributes["fan_mode"] == "high"
    assert hass.states.get(sensor).state == "high"

    await call(hass, "climate", "set_fan_mode", climate, fan_mode="auto")
    assert gateway.writes[-1] == (130, 1)


async def test_fan_mode_restored(hass, gateway, config):
    """Die gewählte Lüfterstufe übersteht einen Neustart."""
    mock_restore_cache(hass, [State("climate.idu_2", "heat", {"fan_mode": "turbo"})])
    entry = MockConfigEntry(domain="aermec", data=config)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get("climate.idu_2").attributes["fan_mode"] == "turbo"
    await hass.config_entries.async_unload(entry.entry_id)


async def test_outdoor_unit(hass, entry, gateway):
    """Außentemperatur, Kompressor und Störungen des Außengeräts."""
    registry = er.async_get(hass)

    def state(domain, key):
        unique_id = f"{entry.entry_id}_{key}"
        return hass.states.get(
            registry.async_get_entity_id(domain, "aermec", unique_id)
        )

    assert state("sensor", "outdoor_temp").state == "6.0"
    assert state("binary_sensor", "compressor").state == "on"
    assert state("binary_sensor", "outdoor_problem").state == "off"

    gateway.registers[6507] = 0x10000 - 125
    gateway.coils = gateway.coils - {16834} | {16800, 16811}
    await poll(hass, entry.runtime_data)
    assert state("sensor", "outdoor_temp").state == "-12.5"
    assert state("binary_sensor", "compressor").state == "off"
    problem = state("binary_sensor", "outdoor_problem")
    assert problem.state == "on"
    assert problem.attributes["errors"] == ["general_error", "high_pressure_sensor"]


async def test_writes(hass, entry, gateway):
    """Schreibbefehle treffen genau die dokumentierten Register."""
    climate = entity_id(hass, entry, "climate", 10, "climate")
    switch = entity_id(hass, entry, "switch", 19, "power")

    await call(hass, "climate", "set_hvac_mode", climate, hvac_mode="cool")
    assert gateway.writes == [(328, 1), (327, 170)]
    assert hass.states.get(climate).state == "cool"
    gateway.writes.clear()

    await call(hass, "climate", "set_temperature", climate, temperature=23)
    assert gateway.writes == [(329, 230)]
    assert hass.states.get(climate).attributes["temperature"] == 23
    gateway.writes.clear()

    await call(hass, "climate", "set_hvac_mode", climate, hvac_mode="off")
    await call(hass, "climate", "turn_on", climate)
    await call(hass, "switch", "turn_off", switch)
    await call(hass, "switch", "turn_on", switch)
    assert gateway.writes == [(327, 85), (327, 170), (552, 85), (552, 170)]


async def test_temperature_limits(hass, entry, gateway):
    """Außerhalb von 16 bis 30 °C wird nichts geschrieben."""
    climate = entity_id(hass, entry, "climate", 10, "climate")
    for temperature in (15, 31):
        with pytest.raises(ServiceValidationError):
            await call(
                hass, "climate", "set_temperature", climate, temperature=temperature
            )
    assert gateway.writes == []


async def test_no_write_without_command(hass, entry, gateway):
    """Einrichten und Abfragen schreibt nie."""
    await poll(hass, entry.runtime_data)
    await async_get_config_entry_diagnostics(hass, entry)
    assert gateway.writes == []


async def test_rejected_write(hass, entry, gateway):
    """Ein abgelehnter Befehl wird gemeldet und nicht als erledigt angezeigt."""
    switch = entity_id(hass, entry, "switch", 4, "power")
    gateway.error = 4
    with pytest.raises(HomeAssistantError):
        await call(hass, "switch", "turn_on", switch)
    assert hass.states.get(switch).state == "off"


async def test_refresh_after_write(hass, entry, gateway):
    """Kurz nach dem Schreiben wird nachgelesen, die Anlage behält das letzte Wort."""
    switch = entity_id(hass, entry, "switch", 4, "power")
    await call(hass, "switch", "turn_on", switch)
    assert hass.states.get(switch).state == "on"
    gateway.registers[177] = 85
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=6))
    await hass.async_block_till_done(wait_background_tasks=True)
    assert hass.states.get(switch).state == "off"


async def test_idu_problems(hass, entry, gateway):
    """Störungen betreffen nur das jeweilige Innengerät."""
    climate = entity_id(hass, entry, "climate", 7, "climate")
    problem = entity_id(hass, entry, "binary_sensor", 7, "problem")
    other = entity_id(hass, entry, "climate", 8, "climate")
    assert hass.states.get(problem).state == "off"

    healthy = set(gateway.coils)
    first = 408 + 64 * 6
    gateway.coils = healthy | {first, first + 4}
    await poll(hass, entry.runtime_data)
    state = hass.states.get(problem)
    assert state.state == "on"
    assert state.attributes["errors"] == [
        "general_error",
        "water_full",
    ]
    assert hass.states.get(climate).state == "heat"

    for offline in (healthy | {first + 1}, healthy - {126}):
        gateway.coils = offline
        await poll(hass, entry.runtime_data)
        assert hass.states.get(climate).state == "unavailable"
        assert hass.states.get(problem).state == "on"
        assert len(hass.states.get(problem).attributes["errors"]) == 1
        assert hass.states.get(other).state == "heat"


async def test_gateway_outage(hass, entry, gateway):
    """Ausfall und Rückkehr des Gateways."""
    online = er.async_get(hass).async_get_entity_id(
        "binary_sensor", "aermec", f"{entry.entry_id}_connectivity"
    )
    climate = entity_id(hass, entry, "climate", 1, "climate")
    assert hass.states.get(online).state == "on"

    await gateway.stop()
    await poll(hass, entry.runtime_data)
    assert hass.states.get(online).state == "off"
    assert hass.states.get(climate).state == "unavailable"

    await gateway.start(port=gateway.port)
    await poll(hass, entry.runtime_data)
    assert hass.states.get(online).state == "on"
    assert hass.states.get(climate).state == "heat"


async def test_silent_gateway(hass, entry, gateway):
    """Ein stummes Gateway kostet je Abfrage nur eine Wartezeit."""
    entry.runtime_data.client._timeout = 0.1
    gateway.silent = True
    before = gateway.connections
    await poll(hass, entry.runtime_data)
    assert not entry.runtime_data.last_update_success
    gateway.silent = False
    await poll(hass, entry.runtime_data)
    assert entry.runtime_data.last_update_success
    assert gateway.connections - before == 1


async def test_reconnects_after_idle_disconnect(hass, entry, gateway):
    """Eine vom Gateway geschlossene Verbindung fällt nicht auf."""
    gateway.drop_connections()
    await poll(hass, entry.runtime_data)
    assert entry.runtime_data.last_update_success
    assert gateway.connections == 2


async def test_many_units(hass, gateway, config):
    """Auch 40 Geräte werden in erlaubten Anfragegrößen gelesen."""
    gateway.coils.add(408 + 64 * 39)
    entry = MockConfigEntry(domain="aermec", data={**config, "idu_count": 40})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.runtime_data.data.idus[40].errors == ("general_error",)
    assert entry.runtime_data.data.idus[19].online
    assert not entry.runtime_data.data.idus[20].online
    await hass.config_entries.async_unload(entry.entry_id)


async def test_config_flow(hass, gateway, config):
    """Einrichtung: Fehler anzeigen, danach anlegen, doppelt ablehnen."""
    result = await hass.config_entries.flow.async_init(
        "aermec", context={"source": "user"}
    )
    assert result["type"] == "form"

    port = gateway.port
    await gateway.stop()
    result = await hass.config_entries.flow.async_configure(result["flow_id"], config)
    assert result["errors"] == {"base": "cannot_connect"}

    await gateway.start(port=port)
    gateway.error = 4
    result = await hass.config_entries.flow.async_configure(result["flow_id"], config)
    assert result["errors"] == {"base": "invalid_response"}

    gateway.error = None
    result = await hass.config_entries.flow.async_configure(result["flow_id"], config)
    assert result["type"] == "create_entry"
    await hass.async_block_till_done()
    assert result["result"].state is ConfigEntryState.LOADED

    second = await hass.config_entries.flow.async_init(
        "aermec", context={"source": "user"}, data=config
    )
    assert second["reason"] == "already_configured"
    await hass.config_entries.async_unload(result["result"].entry_id)


async def test_reconfigure(hass, entry, config):
    """Geänderte Verbindungsdaten werden übernommen."""
    result = await entry.start_reconfigure_flow(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {**config, "idu_count": 5}
    )
    await hass.async_block_till_done()
    assert result["reason"] == "reconfigure_successful"
    assert list(entry.runtime_data.idus) == [1, 2, 3, 4, 5]


async def test_diagnostics(hass, entry, gateway):
    """Die Diagnose enthält alle Rohwerte, aber keine Adresse."""
    result = await async_get_config_entry_diagnostics(hass, entry)
    assert result["config"]["host"] == "**REDACTED**"
    assert result["registers"]["IDU 2 from 125"][5] == 3
    assert result["coils_set"]["IDU 1"] == [425]
    assert len(result["registers"]) == 2 + 19
    assert "error" not in result


async def test_devices(hass, entry):
    """Jedes Innengerät ist ein eigenes Gerät hinter dem Gateway."""
    registry = dr.async_get(hass)
    devices = dr.async_entries_for_config_entry(registry, entry.entry_id)
    gateway_id = entry.runtime_data.gateway_device_id
    assert len(devices) == 20
    assert [d.id for d in devices if d.via_device_id is None] == [gateway_id]
    assert all(d.via_device_id in (None, gateway_id) for d in devices)


def test_error_translations():
    """Zu jeder Störung gibt es in allen Sprachen einen Text."""
    folder = Path(const.__file__).parent
    for name in ("strings.json", "translations/en.json", "translations/de.json"):
        texts = json.loads((folder / name).read_text(encoding="utf-8"))["entity"]
        for key, errors, extra in (
            ("problem", const.IDU_ERRORS, {"not_registered"}),
            ("outdoor_problem", const.OUTDOOR_ERRORS, set()),
        ):
            states = texts["binary_sensor"][key]["state_attributes"]["errors"]["state"]
            assert set(states) == set(errors.values()) | extra


async def test_no_deprecated_apis(hass, entry, caplog):
    """Die Integration nutzt keine auslaufenden Schnittstellen."""
    assert "deprecated" not in caplog.text
