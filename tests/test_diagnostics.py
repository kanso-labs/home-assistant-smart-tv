"""The diagnostics file: useful, and with nothing private in it."""

import asyncio
import json
from typing import Any

import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant.config_entries import ConfigEntryDisabler, ConfigEntryState
from homeassistant.const import CONF_HOST, CONF_MAC
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from pytest_homeassistant.common import MockConfigEntry
from syrupy.assertion import SnapshotAssertion

from custom_components.smart_tv.diagnostics import async_get_config_entry_diagnostics
from custom_components.smart_tv.power import Why
from tests.fakes.fake_tv import (
    FAILED,
    FINGERPRINT,
    HOST,
    MAC,
    SERIAL,
    TOKEN,
    UUID,
    FakeTv,
    Reply,
    device_answer,
    refused,
)
from tests.watched import Watched

NOT_SUPPORTED = {"code": -32001, "message": "Not supported model"}

SECRETS = [TOKEN, FINGERPRINT.hex(), HOST, UUID, SERIAL, "192.0.2.55", "192.0.2.77", "My network", "Bedroom"]


@pytest.fixture(name="noon", autouse=True)
def noon_fixture(freezer: FrozenDateTimeFactory) -> None:
    """The same time for every run. It comes before `clock`, which goes on from there."""
    freezer.move_to("2026-01-02T12:00:00.250+00:00")


@pytest.fixture(name="talkative")
def talkative_fixture(noon: None, tv: FakeTv) -> FakeTv:
    """A TV that puts everything private that real ones do into its answers, and some more."""
    tv.device = device_answer(
        developerIP="192.0.2.77",
        ip="192.0.2.55",
        name="Bedroom",
        ssid="My network",
        # Fields that no model we know has.
        futureField=f"http://{HOST}:9197/{UUID.upper()}",
        otherMac=MAC.replace(":", "-"),
        flatMac=MAC.replace(":", "").lower(),
    )
    tv.device |= {"isSupport": '{"remote_available":"true"}\n', "name": "Bedroom", "uri": f"http://{HOST}:8001/api/v2/"}
    tv.states["note"] = [f"token {TOKEN}"]
    return tv


async def diagnostics(watched: Watched) -> dict[str, Any]:
    """The diagnostics, as they are written to the file."""
    data = await watched.clock.run(async_get_config_entry_diagnostics(watched.hass, watched.entry))
    written = json.loads(json.dumps(data))
    assert isinstance(written, dict)
    return written


async def test_everything(watched: Watched, talkative: FakeTv, snapshot: SnapshotAssertion) -> None:
    """A TV that was turned off and on, refused a read and has another integration."""
    MockConfigEntry(domain="samsungtv", data={CONF_HOST: HOST}).add_to_hass(watched.hass)
    MockConfigEntry(domain="cast", data={CONF_MAC: MAC}, disabled_by=ConfigEntryDisabler.USER).add_to_hass(watched.hass)
    MockConfigEntry(domain="hue", data={CONF_HOST: "other.example"}).add_to_hass(watched.hass)
    await watched.start()
    await watched.act("media_player", "turn_off")
    await watched.act("media_player", "turn_on")
    talkative.script["getTVStates"] = [FAILED]
    talkative.script["inputSourceControl"] = [NOT_SUPPORTED]
    with pytest.raises(HomeAssistantError):
        await watched.act("media_player", "select_source", source="HDMI 2")
    await watched.poll()
    data = await diagnostics(watched)
    # The release changes it.
    assert data.pop("version")
    assert data == snapshot


async def test_nothing_private(watched: Watched, talkative: FakeTv) -> None:
    """No secret of the TV is anywhere in the file, in any spelling, on or after a failure."""
    await watched.start()
    files = [await diagnostics(watched)]
    talkative.fingerprint = bytes(32)
    await watched.poll()
    files.append(await diagnostics(watched))
    for data in files:
        text = json.dumps(data).lower()
        plain = text.replace(":", "").replace("-", "")
        for secret in SECRETS:
            assert secret.lower() not in text, secret
        assert MAC.replace(":", "").lower() not in plain
        assert UUID.replace("-", "") not in plain
        assert data["rest"]["last_answer"]["device"]["modelName"] == "QN55FAKE"
        assert "remote_available" in data["rest"]["last_answer"]["isSupport"]


async def test_host_that_is_a_word(watched: Watched, tv: FakeTv) -> None:
    """A TV called "tv" on the network does not black out half of the file."""
    tv.host = "tv"
    watched.entry.add_to_hass(watched.hass)
    watched.hass.config_entries.async_update_entry(
        watched.entry, data={**watched.entry.data, CONF_HOST: "tv", CONF_MAC: None}
    )
    tv.states["inputSource"] = "TV"
    await watched.start()
    data = await diagnostics(watched)
    assert data["ip_control"]["last_answers"]["getTVStates"]["inputSource"] == "TV"
    assert data["entry"]["data"][CONF_HOST] == "**REDACTED**"


async def test_states_of_ip_control(watched: Watched, tv: FakeTv) -> None:
    """The file says why IP Control is quiet."""

    async def shown() -> tuple[str, bool | None]:
        ip_control = (await diagnostics(watched))["ip_control"]
        return ip_control["state"], ip_control["certificate_matches"]

    await watched.start()
    assert await shown() == ("answers", True)
    tv.ip_reply = Reply(error=refused())
    await watched.poll()
    assert await shown() == ("no_answer", True)
    tv.ip_reply = Reply(delay=1000)
    await watched.poll()
    assert await shown() == ("paused", True)
    assert (await diagnostics(watched))["ip_control"]["pauses"] == 1
    tv.ip_reply = None
    await watched.clock.advance(20)
    await watched.act("media_player", "turn_off")
    tv.turns_on_after = 5
    turning_on = watched.start_action("media_player", "turn_on")
    await watched.clock.advance(1)
    assert await shown() == ("tv_is_starting", True)
    await watched.clock.run(turning_on)
    tv.fingerprint = bytes(32)
    await watched.poll()
    assert await shown() == ("certificate_changed", False)


async def test_entry_that_cannot_be_set_up(hass: HomeAssistant, watched: Watched, network: FakeTv) -> None:
    """The file is there when it is needed most, and for an entry that was never set up too."""
    network.tokens.clear()
    entry = watched.entry
    entry.add_to_hass(hass)
    data = await diagnostics(watched)
    assert data["entry"]["state"] == "not_loaded"
    assert "rest" not in data
    await watched.clock.run(hass.config_entries.async_setup(entry.entry_id))
    assert entry.state is ConfigEntryState.SETUP_RETRY
    data = await diagnostics(watched)
    assert data["ip_control"]["state"] == "token_rejected"
    assert data["poll"] == {"last_error": "token_rejected", "succeeded": False}


async def test_why_the_power_state_changed(watched: Watched, tv: FakeTv) -> None:
    """Every change names what it rests on; only the last ten are kept."""
    await watched.start()
    tv.switch(on=False)
    await watched.clock.advance(12)
    tv.rest_reply = tv.ip_reply = Reply(error=refused())
    await watched.poll()
    await watched.poll()
    with pytest.raises(HomeAssistantError):
        await watched.act("media_player", "turn_on")
    tv.rest_reply = tv.ip_reply = None
    await watched.poll()
    tv.turns_on_after = None
    with pytest.raises(HomeAssistantError):
        await watched.act("media_player", "turn_on")
    changes = [
        (change["from"], change["to"], change["why"]) for change in (await diagnostics(watched))["power"]["transitions"]
    ]
    assert changes == [
        ("unknown", "on", "seen"),
        ("on", "standby", "confirmed"),
        ("standby", "unreachable", "no_answer"),
        ("unreachable", "turning_on", "commanded"),
        ("turning_on", "unreachable", "refused"),
        ("unreachable", "standby", "seen"),
        ("standby", "turning_on", "commanded"),
        ("turning_on", "standby", "timed_out"),
    ]

    turning_on = watched.start_action("media_player", "turn_on")
    await watched.clock.advance(1)
    coordinator = watched.coordinator
    assert await watched.clock.run(watched.hass.config_entries.async_unload(watched.entry.entry_id))
    with pytest.raises(HomeAssistantError):
        await watched.clock.run(turning_on)
    assert coordinator.power.changes[-1].why is Why.STOPPED


async def test_counts(watched: Watched, tv: FakeTv) -> None:
    """Reads that one answer served, and reads that got none."""
    await watched.start()
    client = watched.entry.runtime_data.ip_control
    await watched.clock.run(asyncio.gather(client.read_power(), client.read_states(), client.read_states()))
    tv.rest_reply = Reply(error=TimeoutError())
    await watched.poll()
    data = await diagnostics(watched)
    assert data["ip_control"]["merged_reads"] == 1
    assert data["rest"]["timeouts"] == 1
    assert data["rest"]["state"] == "no_answer"
    assert data["rest"]["last_error"] == "TvTimeoutError"
    assert data["rest"]["last_answer"]["device"]["PowerState"] == "on"
