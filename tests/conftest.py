"""Fixtures every test can use."""

import asyncio
from collections.abc import AsyncGenerator
from typing import Any

import aiohttp
import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import CONF_ACCESS_TOKEN, CONF_HOST, CONF_MAC, CONF_MODEL, CONF_MODEL_ID
from homeassistant.core import HomeAssistant
from pytest_homeassistant.common import MockConfigEntry

from custom_components.smart_tv.const import CONF_FINGERPRINT, CONF_FIRMWARE, DOMAIN
from tests.fakes.clock import Clock
from tests.fakes.fake_tv import FINGERPRINT, HOST, MAC, TOKEN, UUID, FakeTv
from tests.watched import Watched


@pytest.fixture
def tv() -> FakeTv:
    """A TV that is on."""
    return FakeTv()


@pytest.fixture
async def clock(freezer: FrozenDateTimeFactory) -> AsyncGenerator[Clock]:
    """Time that stands still until the test moves it."""
    loop = asyncio.get_running_loop()
    yield Clock(loop, freezer)
    del loop.time


@pytest.fixture
def network(monkeypatch: pytest.MonkeyPatch, tv: FakeTv) -> FakeTv:
    """The TV, at the other end of every session: Home Assistant's, and our own."""

    async def request(_: aiohttp.ClientSession, *args: Any, **options: Any) -> aiohttp.ClientResponse:
        return await tv.request(*args, **options)

    monkeypatch.setattr(aiohttp.ClientSession, "_request", request)
    return tv


@pytest.fixture
def entry() -> MockConfigEntry:
    """A config entry as the flow creates it for the fake TV."""
    return MockConfigEntry(
        domain=DOMAIN,
        title="Fake TV",
        unique_id=UUID,
        data={
            CONF_ACCESS_TOKEN: TOKEN,
            CONF_FINGERPRINT: FINGERPRINT.hex(),
            CONF_FIRMWARE: "T-FAKE-0001.0",
            CONF_HOST: HOST,
            CONF_MAC: MAC.lower(),
            CONF_MODEL: "QN55FAKE",
            CONF_MODEL_ID: "23_FAKE_QTV",
        },
    )


@pytest.fixture
async def watched(
    hass: HomeAssistant, clock: Clock, network: FakeTv, entry: MockConfigEntry, monkeypatch: pytest.MonkeyPatch
) -> AsyncGenerator[Watched]:
    """The TV, set up, with somebody watching: a poll only runs while there is a listener."""
    # Home Assistant puts each coordinator's polls a random part of a second later.
    monkeypatch.setattr("homeassistant.helpers.update_coordinator.randint", lambda *_: 50000)
    tv = Watched(hass, clock, network, entry)
    yield tv
    if entry.state is ConfigEntryState.LOADED:
        await clock.run(hass.config_entries.async_unload(entry.entry_id))
