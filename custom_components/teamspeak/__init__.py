"""Custom integration to integrate a TeamSpeak 3 Server with Home Assistant."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

from .api import VIRTUAL_SERVER_ID
from .const import CONF_VIRTUAL_SERVER_ID, PLATFORMS
from .coordinator import TeamspeakConfigEntry, TeamspeakDataUpdateCoordinator


async def async_setup_entry(hass: HomeAssistant, entry: TeamspeakConfigEntry) -> bool:
    """Set up the integration from a config entry."""
    coordinator = TeamspeakDataUpdateCoordinator(hass, entry)
    await coordinator.async_config_entry_first_refresh()

    entry.runtime_data = coordinator
    try:
        await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    except Exception:
        await coordinator.async_close()
        raise
    return True


async def async_unload_entry(hass: HomeAssistant, entry: TeamspeakConfigEntry) -> bool:
    """Unload a config entry."""
    unloaded = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unloaded:
        coordinator = entry.runtime_data
        await coordinator.async_shutdown()
        await coordinator.async_close()
    return unloaded


async def async_migrate_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Migrate config entries from minor version 1 to 2 (virtual_server_id)."""
    if entry.version != 1:
        return False
    if entry.minor_version < 2:
        hass.config_entries.async_update_entry(
            entry,
            data={
                **entry.data,
                CONF_VIRTUAL_SERVER_ID: entry.data.get(
                    CONF_VIRTUAL_SERVER_ID, VIRTUAL_SERVER_ID
                ),
            },
            minor_version=2,
        )
    return True
