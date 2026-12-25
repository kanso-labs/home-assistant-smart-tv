"""The Smart TV integration: a Samsung TV on the local network, with no cloud."""

from homeassistant.const import EVENT_HOMEASSISTANT_STOP
from homeassistant.core import Event, HomeAssistant
from homeassistant.exceptions import ConfigEntryNotReady

from .const import DOMAIN
from .runtime import SmartTvConfigEntry, create_runtime
from .samsung.errors import TvConnectionError, TvResponseError


async def async_setup_entry(hass: HomeAssistant, entry: SmartTvConfigEntry) -> bool:
    """Set up a TV from its config entry."""
    runtime = create_runtime(hass, entry)
    # Before anything that can fail: a setup that does not finish calls it too.
    entry.async_on_unload(runtime.async_close)

    async def async_stop(_: Event) -> None:
        """Close it with Home Assistant too, which unloads no entry when it stops."""
        await runtime.async_close()

    entry.async_on_unload(hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STOP, async_stop))
    try:
        device = await runtime.rest.read_device()
    except TvConnectionError:
        # A TV that is off may not answer. It is set up all the same, from what is
        # stored, or a restart at night would leave nothing to turn it on with.
        pass
    except TvResponseError as err:
        raise ConfigEntryNotReady(translation_domain=DOMAIN, translation_key="not_recognized") from err
    else:
        if device.device_id != entry.unique_id:
            raise ConfigEntryNotReady(translation_domain=DOMAIN, translation_key="another_tv")
    entry.runtime_data = runtime
    return True


async def async_unload_entry(hass: HomeAssistant, entry: SmartTvConfigEntry) -> bool:
    """Unload a TV's config entry. What it holds is closed by its unload callback."""
    return True
