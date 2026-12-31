"""Gemeinsame Testhilfen."""

import pytest
import pytest_socket
from fake_gateway import FakeGateway
from pytest_homeassistant.common import MockConfigEntry


@pytest.fixture(autouse=True)
def _enable_custom_integrations(enable_custom_integrations):
    """Eigene Integrationen laden."""


@pytest.fixture
async def gateway():
    """Simulierte Anlage auf einem freien lokalen Port."""
    pytest_socket.enable_socket()
    server = FakeGateway()
    await server.start()
    yield server
    await server.stop()


@pytest.fixture
def config(gateway):
    """Eingaben des Einrichtungsformulars."""
    return {
        "host": "127.0.0.1",
        "port": gateway.port,
        "unit_id": 1,
        "idu_count": 19,
        "scan_interval": 15,
    }


@pytest.fixture
async def entry(hass, config):
    """Eingerichtete Integration."""
    entry = MockConfigEntry(domain="aermec", title="Aermec VRF", data=config)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    yield entry
    if entry.state.recoverable:
        await hass.config_entries.async_unload(entry.entry_id)
        await hass.async_block_till_done()
