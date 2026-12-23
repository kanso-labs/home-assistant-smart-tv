"""The Smart TV integration: a Samsung TV on the local network, with no cloud."""

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up a TV from its config entry. Nothing to set up yet."""
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a TV's config entry. Nothing to release yet."""
    return True
