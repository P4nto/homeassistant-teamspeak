"""Tests for the Teamspeak 3 Server sensor."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest
from homeassistant.components.sensor import SensorDeviceClass, SensorStateClass
from homeassistant.const import (
    CONF_HOST,
    CONF_PASSWORD,
    CONF_USERNAME,
    UnitOfTime,
)
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import translation
from pytest_homeassistant.common import MockConfigEntry

from custom_components.teamspeak.const import DOMAIN
from custom_components.teamspeak.sensor import (
    TeamspeakSensor,
    TeamspeakUptimeSensor,
)

from .const import SERVER_DATA

COORDINATOR_CLIENT = "custom_components.teamspeak.coordinator.TeamspeakApiClient"


async def test_sensor_state_and_attributes(hass):
    """Test the sensor states and minimized serverinfo attributes."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={
            CONF_HOST: "127.0.0.1",
            CONF_USERNAME: "serveradmin",
            CONF_PASSWORD: "secret",
        },
    )
    entry.add_to_hass(hass)

    with patch(COORDINATOR_CLIENT, autospec=True) as client_class:
        client_class.return_value.get_data.return_value = SERVER_DATA

        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

        state = hass.states.get("sensor.test_server_status")
        clients_state = hass.states.get("sensor.test_server_clients_online")
        uptime_state = hass.states.get("sensor.test_server_uptime")

    assert state is not None
    assert state.entity_id == "sensor.test_server_status"
    assert state.attributes["friendly_name"] == "Test Server Status"
    assert er.async_get(hass).async_get(state.entity_id).unique_id == entry.entry_id
    assert state.state == "online"
    assert state.attributes["unique_identifier"] == "server-uuid"
    assert state.attributes["name"] == "Test Server"
    assert state.attributes["version"] == "3.13.7"
    assert "clients" not in state.attributes
    assert "channels" not in state.attributes
    assert "serverinfo" not in state.attributes
    assert state.attributes["attribution"]

    assert clients_state is not None
    assert clients_state.state == "2"
    assert clients_state.attributes["state_class"] == "measurement"

    assert uptime_state is not None
    assert uptime_state.state == "3600"
    assert uptime_state.attributes["unit_of_measurement"] == "s"
    assert uptime_state.attributes["device_class"] == "duration"
    assert uptime_state.attributes["state_class"] == "measurement"


def test_status_extra_attributes_only_expose_serverinfo():
    """Status attributes are flat serverinfo values without client lists."""
    coordinator = MagicMock()
    coordinator.data = SERVER_DATA

    attributes = TeamspeakSensor(coordinator).extra_state_attributes

    assert attributes == SERVER_DATA["serverinfo"]
    assert "clients" not in attributes
    assert "channels" not in attributes
    assert all(
        value is None or isinstance(value, (str, int)) for value in attributes.values()
    )


@pytest.mark.parametrize("seconds", [0, 59, 3600, 90061])
def test_uptime_returns_seconds_as_number(seconds):
    """Uptime is reported as integer seconds with duration metadata."""
    coordinator = MagicMock()
    coordinator.data = {"serverinfo": {"uptime": seconds}}
    sensor = TeamspeakUptimeSensor(coordinator)

    assert sensor.native_value == seconds
    assert isinstance(sensor.native_value, int)
    assert sensor.native_unit_of_measurement == UnitOfTime.SECONDS
    assert sensor.device_class == SensorDeviceClass.DURATION
    assert sensor.state_class == SensorStateClass.MEASUREMENT


def test_uptime_missing_returns_none():
    """Test that a server without uptime does not produce an invalid sensor state."""
    coordinator = MagicMock()
    coordinator.data = {"serverinfo": {"uptime": None}}

    assert TeamspeakUptimeSensor(coordinator).native_value is None


@pytest.mark.parametrize(
    ("raw_status", "language", "expected_translated"),
    [
        ("online", "en", "Online"),
        ("offline", "en", "Offline"),
        ("starting", "en", "Starting"),
        ("stopping", "en", "Stopping"),
        ("online", "de", "Online"),
        ("starting", "de", "Wird gestartet"),
        ("stopping", "de", "Wird beendet"),
    ],
)
async def test_status_state_is_translated_but_raw_value_unchanged(
    hass, raw_status, language, expected_translated
):
    """Status translations apply on top of the unchanged raw state string."""
    server_data = {
        **SERVER_DATA,
        "serverinfo": {**SERVER_DATA["serverinfo"], "status": raw_status},
    }
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={
            CONF_HOST: "127.0.0.1",
            CONF_USERNAME: "serveradmin",
            CONF_PASSWORD: "secret",
        },
    )
    entry.add_to_hass(hass)

    with patch(COORDINATOR_CLIENT, autospec=True) as client_class:
        client_class.return_value.get_data.return_value = server_data
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

    state = hass.states.get("sensor.test_server_status")
    assert state is not None
    assert state.state == raw_status

    hass.config.language = language
    await translation.async_get_translations(
        hass, language, "entity", integrations={DOMAIN}
    )
    registry_entry = er.async_get(hass).async_get(state.entity_id)
    assert registry_entry is not None
    translated = translation.async_translate_state(
        hass,
        state.state,
        "sensor",
        registry_entry.platform,
        registry_entry.translation_key,
        state.attributes.get("device_class"),
    )
    assert translated == expected_translated
