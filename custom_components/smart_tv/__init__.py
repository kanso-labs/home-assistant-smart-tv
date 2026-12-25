"""The Smart TV integration: a Samsung TV on the local network, with no cloud."""

from homeassistant.const import EVENT_HOMEASSISTANT_STOP, Platform
from homeassistant.core import Event, HomeAssistant

from .runtime import SmartTvConfigEntry, create_runtime

PLATFORMS = [Platform.MEDIA_PLAYER]


async def async_setup_entry(hass: HomeAssistant, entry: SmartTvConfigEntry) -> bool:
    """Set up a TV from its config entry.

    A TV that is off, or answers nothing, is set up all the same, from what is
    stored: a restart at night would otherwise leave nothing to turn it on with.
    """
    runtime = create_runtime(hass, entry)
    # Before anything that can fail: a setup that does not finish calls it too.
    entry.async_on_unload(runtime.async_close)

    async def async_stop(_: Event) -> None:
        """Close it with Home Assistant too, which unloads no entry when it stops."""
        await runtime.async_close()

    entry.async_on_unload(hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STOP, async_stop))
    await runtime.coordinator.async_config_entry_first_refresh()
    entry.runtime_data = runtime
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: SmartTvConfigEntry) -> bool:
    """Unload a TV's config entry. What it holds is closed by its unload callback."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
