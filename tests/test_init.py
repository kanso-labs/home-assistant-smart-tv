"""Setting up and unloading a config entry."""

import pytest
from homeassistant.config_entries import ConfigEntry, ConfigEntryState
from homeassistant.const import EVENT_HOMEASSISTANT_STOP
from homeassistant.core import HomeAssistant
from pytest_homeassistant.common import MockConfigEntry

from custom_components.smart_tv.samsung.errors import TvConnectionError
from tests.fakes.fake_tv import FakeTv, Reply, device_answer, refused


def state(entry: ConfigEntry) -> ConfigEntryState:
    """The entry's state, read fresh: mypy would keep the first one it saw."""
    return entry.state


@pytest.mark.parametrize(
    "reply",
    [None, Reply.json(device_answer(PowerState="standby")), Reply(error=refused()), Reply(error=TimeoutError())],
    ids=["on", "standby", "refused", "silent"],
)
async def test_entry_loads_and_unloads(
    hass: HomeAssistant, network: FakeTv, entry: MockConfigEntry, reply: Reply | None
) -> None:
    """An entry loads whatever state the TV is in, and unloads."""
    network.rest_reply = reply
    entry.add_to_hass(hass)

    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert state(entry) is ConfigEntryState.LOADED
    runtime = entry.runtime_data
    asked = len(network.calls)

    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
    assert state(entry) is ConfigEntryState.NOT_LOADED
    assert runtime.ip_control_session.closed
    with pytest.raises(TvConnectionError):
        await runtime.ip_control.read_power()
    assert len(network.calls) == asked


async def test_stopping_home_assistant_closes_everything(
    hass: HomeAssistant, network: FakeTv, entry: MockConfigEntry, caplog: pytest.LogCaptureFixture
) -> None:
    """Entries are not unloaded then. An entry that was unloaded before no longer listens."""
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    listening = hass.bus.async_listeners()[EVENT_HOMEASSISTANT_STOP]
    assert await hass.config_entries.async_reload(entry.entry_id)
    assert hass.bus.async_listeners()[EVENT_HOMEASSISTANT_STOP] == listening

    hass.bus.async_fire(EVENT_HOMEASSISTANT_STOP)
    await hass.async_block_till_done()
    assert state(entry) is ConfigEntryState.LOADED
    assert entry.runtime_data.ip_control_session.closed

    assert await hass.config_entries.async_unload(entry.entry_id)
    assert not [record for record in caplog.records if record.levelname == "ERROR"]


@pytest.mark.parametrize(
    ("reply", "reason"),
    [
        (Reply.json(device_answer(duid="uuid:other")), "Another TV answers at this address"),
        (Reply(b"<html>"), "What answers at this address could not be recognized as the TV"),
    ],
)
async def test_someone_else_answers(
    hass: HomeAssistant, network: FakeTv, entry: MockConfigEntry, reply: Reply, reason: str
) -> None:
    """Setup waits while something other than this TV answers at its address, and sends it no token."""
    network.rest_reply = reply
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert state(entry) is ConfigEntryState.SETUP_RETRY
    assert entry.reason == reason
    assert network.calls == []
