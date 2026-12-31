"""Data update coordinator for the Teamspeak 3 Server integration."""

from __future__ import annotations

import logging
from datetime import timedelta

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST, CONF_PASSWORD, CONF_PORT, CONF_USERNAME
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers import update_coordinator
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import (
    PORT,
    VIRTUAL_SERVER_ID,
    TeamspeakApiClient,
    TeamspeakApiClientAuthenticationError,
    TeamspeakApiClientCommunicationError,
    TeamspeakApiClientError,
    TeamspeakData,
)
from .const import CONF_VIRTUAL_SERVER_ID, DOMAIN

_LOGGER = logging.getLogger(__package__)

# Added in HA 2026.12; subclasses UpdateFailed when available.
_UpdateFailedUnreachable: type[UpdateFailed] = getattr(
    update_coordinator, "UpdateFailedUnreachable", UpdateFailed
)

SCAN_INTERVAL = timedelta(seconds=30)


class TeamspeakDataUpdateCoordinator(DataUpdateCoordinator[TeamspeakData]):
    """Fetch data from a TeamSpeak 3 Server."""

    config_entry: TeamspeakConfigEntry

    def __init__(self, hass: HomeAssistant, config_entry: TeamspeakConfigEntry) -> None:
        """Initialize the coordinator."""
        self.api = TeamspeakApiClient(
            config_entry.data[CONF_HOST],
            config_entry.data[CONF_USERNAME],
            config_entry.data[CONF_PASSWORD],
            port=config_entry.data.get(CONF_PORT, PORT),
            virtual_server_id=config_entry.data.get(
                CONF_VIRTUAL_SERVER_ID, VIRTUAL_SERVER_ID
            ),
        )
        super().__init__(
            hass,
            _LOGGER,
            config_entry=config_entry,
            name=DOMAIN,
            update_interval=SCAN_INTERVAL,
        )

    async def _async_update_data(self) -> TeamspeakData:
        """Fetch data from the TeamSpeak server asynchronously."""
        try:
            return await self.api.get_data()
        except TeamspeakApiClientAuthenticationError as err:
            raise ConfigEntryAuthFailed(
                "The TeamSpeak ServerQuery credentials are invalid"
            ) from err
        except TeamspeakApiClientCommunicationError as err:
            raise _UpdateFailedUnreachable(str(err)) from err
        except TeamspeakApiClientError as err:
            raise UpdateFailed(str(err)) from err

    async def async_close(self) -> None:
        """Close the API client asynchronously."""
        await self.api.close()


type TeamspeakConfigEntry = ConfigEntry[TeamspeakDataUpdateCoordinator]
