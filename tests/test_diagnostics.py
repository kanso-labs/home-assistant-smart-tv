"""The diagnostics file: useful, and with nothing private in it."""

import asyncio
import json
from typing import Any

import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant.config_entries import ConfigEntryDisabler, ConfigEntryState
from homeassistant.const import CONF_ACCESS_TOKEN, CONF_HOST, CONF_MAC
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

# Another TV, which is somebody else's.
OTHER = "11111111-1111-4111-8111-111111111111"

# Private things that real TVs say, or could.
PRIVATE = [
    *(
        "00:00:5E:00:53:09",
        FINGERPRINT.hex(),
        FINGERPRINT.hex(":"),
        HOST,
        SERIAL,
        OTHER,
        "Bedroom",
        "My network",
        "192.0.2.",
        "2001:db8",
    ),
    *(UUID, UUID.replace("-", ""), MAC, MAC.replace(":", ""), MAC.replace(":", "-"), "0000.5e00.5302", TOKEN),
]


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
        Name="Bedroom",
        SSID="My network",
        SN=SERIAL,
        friendlyName="Bedroom",
        futureCount=7,
        futureField=f"http://{HOST}:9197/{UUID.upper()}",
        futureFlag=True,
        futureJson='{"Bedroom":"true"}',
        futureList=["Bedroom", {"bssid": "00:00:5E:00:53:09"}],
        futureObject={"Bedroom": "2001:db8::1", "gateway": "192.0.2.1"},
        neighbour=f"uuid:{OTHER}",
    )
    tv.device |= {
        "isSupport": '{"remote_available":"true","remote_owner":"Bedroom","remote_touch":false}\n',
        "name": "Bedroom",
        "uri": f"http://{HOST}:8001/api/v2/",
    }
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
    version = data.pop("version")
    assert version
    assert data == snapshot


async def test_nothing_private(watched: Watched, talkative: FakeTv) -> None:
    """Nothing private is anywhere in the file, on or after a failure."""
    await watched.start()
    files = [await diagnostics(watched)]
    talkative.fingerprint = bytes(32)
    await watched.poll()
    files.append(await diagnostics(watched))
    for data in files:
        text = json.dumps(data).lower()
        assert [private for private in PRIVATE if private.lower() in text] == []
        answer = data["rest"]["last_answer"]
        assert answer["device"]["modelName"] == "QN55FAKE"
        assert answer["isSupport"] == {
            "remote_available": "true",
            "remote_owner": "**REDACTED** (text)",
            "remote_touch": False,
        }


@pytest.mark.parametrize(
    "secret",
    [
        *(TOKEN, TOKEN.lower(), HOST, FINGERPRINT.hex(), FINGERPRINT.hex(":")),
        *(UUID, UUID.upper(), UUID.replace("-", "")),
        *(MAC, MAC.replace(":", "-"), MAC.replace(":", "").lower(), "0000.5e00.5302"),
    ],
)
async def test_secret_in_a_shown_field(watched: Watched, tv: FakeTv, secret: str) -> None:
    """The second line of defence: our own secrets go from the fields that are shown, and from names."""
    tv.device = device_answer(OS=["Tizen", f"x{secret}_9"], modelName=f"Samsung_{secret}")
    tv.device["device"][f"at_{secret}_"] = 1
    await watched.start()
    data = await diagnostics(watched)
    assert secret.lower() not in json.dumps(data).lower()
    device = data["rest"]["last_answer"]["device"]
    assert device["OS"] == ["Tizen", "x**REDACTED**_9"]
    assert device["modelName"] == "Samsung_**REDACTED**"
    assert device["at_**REDACTED**_"] == "**REDACTED** (number)"


async def test_token_that_is_a_number(watched: Watched, tv: FakeTv) -> None:
    """A token of digits, sent back as a number."""
    tv.tokens = {"12345678"}
    watched.entry.add_to_hass(watched.hass)
    watched.hass.config_entries.async_update_entry(
        watched.entry, data={**watched.entry.data, CONF_ACCESS_TOKEN: "12345678"}
    )
    tv.device = device_answer(resolution=12345678)
    await watched.start()
    data = await diagnostics(watched)
    assert data["ip_control"]["state"] == "answers"
    assert data["rest"]["last_answer"]["device"]["resolution"] == "**REDACTED**"


async def test_another_tv(watched: Watched, tv: FakeTv) -> None:
    """The TV of somebody else, which answers at the address of ours."""
    await watched.start()
    tv.device = device_answer(
        duid=f"uuid:{OTHER}", id=f"uuid:{OTHER}", name="Bedroom", usn=f"{OTHER}::x", mdns="Bedroom"
    )
    await watched.poll()
    data = await diagnostics(watched)
    assert data["poll"]["last_error"] == "another_tv"
    text = json.dumps(data)
    assert OTHER not in text
    assert "Bedroom" not in text


@pytest.mark.parametrize("flags", ["not JSON", "[true]", 5])
async def test_flags_in_another_form(watched: Watched, tv: FakeTv, flags: Any) -> None:
    """What the TV supports, written as no TV we know does it."""
    tv.device["isSupport"] = flags
    await watched.start()
    shown = (await diagnostics(watched))["rest"]["last_answer"]["isSupport"]
    assert shown == ("**REDACTED** (number)" if flags == 5 else "**REDACTED** (text)")


async def test_answer_without_a_device(watched: Watched, tv: FakeTv) -> None:
    """An answer that cannot be used is an answer too, and is in the file."""
    await watched.start()
    tv.rest_reply = Reply(error=refused())
    await watched.poll()
    assert (await diagnostics(watched))["rest"]["state"] == "no_answer"
    tv.rest_reply = None
    tv.device = {"device": "Bedroom", "version": "3.0"}
    await watched.poll()
    rest = (await diagnostics(watched))["rest"]
    assert rest["last_answer"] == {"device": "**REDACTED** (text)", "version": "3.0"}
    assert (rest["state"], rest["last_error"]) == ("answers", "TvResponseError")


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
    assert data["entry"]["data"][CONF_HOST] == "**REDACTED** (text)"


@pytest.mark.parametrize(
    ("reported", "shown"),
    [
        ("HDMI3", "HDMI3"),
        ("Bedroom PC", "**REDACTED** (text)"),
        (["Bedroom PC"], "**REDACTED** (list)"),
        ({"HDMI1": "Bedroom PC"}, "**REDACTED** (object)"),
    ],
)
async def test_input_with_a_name(watched: Watched, tv: FakeTv, reported: Any, shown: str) -> None:
    """An input is shown when we know it, and not when a person may have named it."""
    tv.states["inputSource"] = reported
    await watched.start()
    assert (await diagnostics(watched))["ip_control"]["last_answers"]["getTVStates"]["inputSource"] == shown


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
