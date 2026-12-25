"""The Smart TV integration: a Samsung TV on the local network, with no cloud."""

from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryNotReady

from .const import DOMAIN
from .runtime import SmartTvConfigEntry, create_runtime
from .samsung.errors import TvConnectionError, TvResponseError


async def async_setup_entry(hass: HomeAssistant, entry: SmartTvConfigEntry) -> bool:
    """Set up a TV from its config entry."""
    runtime = create_runtime(hass, entry)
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
    """Unload a TV's config entry."""
    await entry.runtime_data.async_close()
    return True
