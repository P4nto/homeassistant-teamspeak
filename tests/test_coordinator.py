"""Tests for the Teamspeak data update coordinator."""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

import pytest
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers import update_coordinator
from homeassistant.helpers.update_coordinator import UpdateFailed
from pytest_homeassistant.common import MockConfigEntry

from custom_components.teamspeak.api import (
    TeamspeakApiClientAuthenticationError,
    TeamspeakApiClientCommunicationError,
    TeamspeakApiClientError,
)
from custom_components.teamspeak.const import DOMAIN
from custom_components.teamspeak.coordinator import TeamspeakDataUpdateCoordinator

from .const import CONFIG_DATA, SERVER_DATA


async def test_coordinator_auth_error_raises_config_entry_auth_failed(hass) -> None:
    """Invalid credentials must trigger reauthentication, not a plain update failure."""
    entry = MockConfigEntry(domain=DOMAIN, data=CONFIG_DATA)
    entry.add_to_hass(hass)
    coordinator = TeamspeakDataUpdateCoordinator(hass, entry)

    with (
        patch.object(
            coordinator.api,
            "get_data",
            side_effect=TeamspeakApiClientAuthenticationError("rejected"),
        ),
        pytest.raises(ConfigEntryAuthFailed),
    ):
        await coordinator._async_update_data()


async def test_coordinator_communication_error_raises_update_failed(hass) -> None:
    """ServerQuery failures must surface as UpdateFailed with the original message."""
    entry = MockConfigEntry(domain=DOMAIN, data=CONFIG_DATA)
    entry.add_to_hass(hass)
    coordinator = TeamspeakDataUpdateCoordinator(hass, entry)

    with (
        patch.object(
            coordinator.api,
            "get_data",
            side_effect=TeamspeakApiClientCommunicationError("server unreachable"),
        ),
        pytest.raises(UpdateFailed, match="server unreachable"),
    ):
        await coordinator._async_update_data()

    unreachable_cls = getattr(
        update_coordinator, "UpdateFailedUnreachable", UpdateFailed
    )
    with (
        patch.object(
            coordinator.api,
            "get_data",
            side_effect=TeamspeakApiClientCommunicationError("unreachable"),
        ),
        pytest.raises(unreachable_cls),
    ):
        await coordinator._async_update_data()


async def test_coordinator_generic_api_error_raises_update_failed(hass) -> None:
    """Non-network API errors still surface as a regular UpdateFailed."""
    entry = MockConfigEntry(domain=DOMAIN, data=CONFIG_DATA)
    entry.add_to_hass(hass)
    coordinator = TeamspeakDataUpdateCoordinator(hass, entry)

    with (
        patch.object(
            coordinator.api,
            "get_data",
            side_effect=TeamspeakApiClientError("generic failure"),
        ),
        pytest.raises(UpdateFailed, match="generic failure"),
    ):
        await coordinator._async_update_data()


async def test_coordinator_returns_data_without_executor(hass) -> None:
    """The coordinator awaits the native async client directly without executor."""
    entry = MockConfigEntry(domain=DOMAIN, data=CONFIG_DATA)
    entry.add_to_hass(hass)
    coordinator = TeamspeakDataUpdateCoordinator(hass, entry)

    with (
        patch.object(
            coordinator.api,
            "get_data",
            new_callable=AsyncMock,
            return_value=SERVER_DATA,
        ) as mock_get,
        patch.object(
            hass,
            "async_add_executor_job",
            wraps=hass.async_add_executor_job,
        ) as executor,
    ):
        assert await coordinator._async_update_data() == SERVER_DATA

    mock_get.assert_awaited_once()
    executor.assert_not_called()


async def test_coordinator_close_awaits_client_without_executor(hass) -> None:
    """async_close closes the async client directly on the event loop."""
    entry = MockConfigEntry(domain=DOMAIN, data=CONFIG_DATA)
    entry.add_to_hass(hass)
    coordinator = TeamspeakDataUpdateCoordinator(hass, entry)

    with (
        patch.object(
            coordinator.api,
            "close",
            new_callable=AsyncMock,
        ) as mock_close,
        patch.object(
            hass,
            "async_add_executor_job",
            wraps=hass.async_add_executor_job,
        ) as executor,
    ):
        await coordinator.async_close()

    mock_close.assert_awaited_once()
    executor.assert_not_called()
