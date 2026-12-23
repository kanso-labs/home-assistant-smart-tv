"""Setting up and unloading a config entry."""

from homeassistant.config_entries import ConfigEntry, ConfigEntryState
from homeassistant.core import HomeAssistant
from pytest_homeassistant.common import MockConfigEntry

from custom_components.smart_tv.const import DOMAIN


def state(entry: ConfigEntry) -> ConfigEntryState:
    """The entry's state, read fresh: mypy would keep the first one it saw."""
    return entry.state


async def test_entry_loads_and_unloads(hass: HomeAssistant) -> None:
    """An entry reaches LOADED on setup and NOT_LOADED on unload."""
    entry = MockConfigEntry(domain=DOMAIN, title="Smart TV")
    entry.add_to_hass(hass)

    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert state(entry) is ConfigEntryState.LOADED

    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
    assert state(entry) is ConfigEntryState.NOT_LOADED
