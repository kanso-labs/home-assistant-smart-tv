"""The Smart TV integration: a Samsung TV on the local network, with no cloud."""

from homeassistant.const import EVENT_HOMEASSISTANT_STOP, Platform
from homeassistant.core import Event, HomeAssistant, callback

from .runtime import SmartTvConfigEntry, create_runtime

PLATFORMS = [Platform.BINARY_SENSOR, Platform.MEDIA_PLAYER, Platform.REMOTE]


async def async_setup_entry(hass: HomeAssistant, entry: SmartTvConfigEntry) -> bool:
    """Set up a TV from its config entry.

    A TV that is off, or answers nothing, is set up all the same, from what is
    stored: a restart at night would otherwise leave nothing to turn it on with.
    """
    runtime = create_runtime(hass, entry)
    # Before anything that can fail: a setup that does not finish calls it too.
    entry.async_on_unload(runtime.async_close)

    stopped = False

    async def async_stop(_: Event) -> None:
        """Close it with Home Assistant too, which unloads no entry when it stops."""
        nonlocal stopped
        stopped = True
        await runtime.async_close()

    stop_listening = hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STOP, async_stop)

    @callback
    def async_stop_listening() -> None:
        # A listener that has been called is gone, and removing it is logged as an error.
        if not stopped:
            stop_listening()

    entry.async_on_unload(async_stop_listening)
    # Before the first refresh too, so that the diagnostics can say why it failed.
    entry.runtime_data = runtime
    await runtime.coordinator.async_config_entry_first_refresh()
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: SmartTvConfigEntry) -> bool:
    """Unload a TV's config entry. What it holds is closed by its unload callback."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
