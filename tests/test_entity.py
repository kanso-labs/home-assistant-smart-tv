"""The entities and the device, as Home Assistant registers them."""

import pytest
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant.common import MockConfigEntry, snapshot_platform
from syrupy.assertion import SnapshotAssertion

from custom_components.smart_tv import PLATFORMS
from custom_components.smart_tv.const import DOMAIN
from tests.fakes.fake_tv import UUID
from tests.watched import Watched


@pytest.mark.parametrize("platform", PLATFORMS)
async def test_entities(
    hass: HomeAssistant,
    watched: Watched,
    entity_registry: er.EntityRegistry,
    snapshot: SnapshotAssertion,
    monkeypatch: pytest.MonkeyPatch,
    platform: Platform,
) -> None:
    """Every entity of a platform."""
    monkeypatch.setattr("custom_components.smart_tv.PLATFORMS", [platform])
    await watched.start()
    await snapshot_platform(hass, entity_registry, snapshot, watched.entry.entry_id)


async def test_device(hass: HomeAssistant, watched: Watched, snapshot: SnapshotAssertion) -> None:
    """The one device that they all belong to."""
    await watched.start()
    device = dr.async_get(hass).async_get_device_by_identifier((DOMAIN, UUID), watched.entry.entry_id)
    assert device == snapshot


async def test_device_without_a_mac(
    hass: HomeAssistant, watched: Watched, entry: MockConfigEntry, device_registry: dr.DeviceRegistry
) -> None:
    """A model that does not report its MAC address has a device all the same."""
    entry.add_to_hass(hass)
    hass.config_entries.async_update_entry(entry, data={**entry.data, "mac": None})
    await watched.start()
    (device,) = dr.async_entries_for_config_entry(device_registry, entry.entry_id)
    assert device.connections == set()
