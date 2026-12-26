"""Adding a TV from the interface."""

import asyncio
import json
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock, patch

import aiohttp
import pytest
from homeassistant.config_entries import SOURCE_IGNORE, SOURCE_USER, ConfigFlowResult
from homeassistant.const import (
    CONF_ACCESS_TOKEN,
    CONF_HOST,
    CONF_IP_ADDRESS,
    CONF_MAC,
    CONF_MODEL,
    CONF_MODEL_ID,
    CONF_NAME,
)
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import device_registry as dr
from pytest_homeassistant.common import MockConfigEntry

from custom_components.smart_tv.const import CONF_FINGERPRINT, CONF_FIRMWARE, DOMAIN
from custom_components.smart_tv.samsung.ip_control import IpControlClient
from custom_components.smart_tv.session import create_ip_control_session
from tests.fakes.clock import Clock
from tests.fakes.fake_tv import (
    FAILED,
    FINGERPRINT,
    HOST,
    MAC,
    TOKEN,
    UUID,
    FakeTv,
    Reply,
    device_answer,
    refused,
    unreachable,
)

pytestmark = pytest.mark.usefixtures("network")

SILENT = Reply(delay=1000)
NO_TOKEN: dict[str, Any] = {"existing_token": {}}
STRINGS = json.loads(
    (Path(__file__).parent.parent / "custom_components/smart_tv/translations/en.json").read_text(encoding="utf-8")
)["config"]


def described(result: ConfigFlowResult) -> ConfigFlowResult:
    """Check that everything a result shows has words, and return it."""
    if result["type"] is FlowResultType.FORM:
        assert result["step_id"] in STRINGS["step"]
        assert set((result["errors"] or {}).values()) <= STRINGS["error"].keys()
    if result["type"] is FlowResultType.SHOW_PROGRESS:
        assert result["progress_action"] in STRINGS["progress"]
    if result["type"] is FlowResultType.ABORT:
        assert result["reason"] in STRINGS["abort"]
    return result


async def start(hass: HomeAssistant, clock: Clock, **user_input: str) -> ConfigFlowResult:
    """Open the flow and send its first form."""
    result = described(await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER}))
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "user"
    return await submit(hass, clock, result, {CONF_HOST: HOST, **user_input})


async def submit(
    hass: HomeAssistant, clock: Clock, result: ConfigFlowResult, user_input: dict[str, Any] | None = None
) -> ConfigFlowResult:
    """Send a form."""
    return described(await clock.run(hass.config_entries.flow.async_configure(result["flow_id"], user_input)))


async def pair(hass: HomeAssistant, clock: Clock, result: ConfigFlowResult) -> ConfigFlowResult:
    """Ask for a new token, and wait for whatever becomes of the prompt."""
    result = await submit(hass, clock, result, NO_TOKEN)
    assert result["type"] is FlowResultType.SHOW_PROGRESS
    assert result["step_id"] == "pairing"
    flow = hass.config_entries.flow
    while flow.async_get(result["flow_id"])["step_id"] == "pairing":
        await clock.advance(1)
    # What the interface does when it hears that the wait is over.
    return await submit(hass, clock, result)


def form_error(result: ConfigFlowResult) -> str | None:
    """The error on the pairing form."""
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "ip_control"
    return (result["errors"] or {}).get("base")


async def test_pairing(hass: HomeAssistant, clock: Clock, network: FakeTv) -> None:
    """The address, one prompt on the TV, and an entry with all that later needs."""
    network.latency = 4
    result = await start(hass, clock)
    assert form_error(result) is None
    assert network.calls == []

    result = await pair(hass, clock, result)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    (entry,) = hass.config_entries.async_entries(DOMAIN)
    assert entry.title == "Fake TV"
    assert entry.unique_id == UUID
    assert entry.data == {
        CONF_ACCESS_TOKEN: network.next_token,
        CONF_FINGERPRINT: FINGERPRINT.hex(),
        CONF_FIRMWARE: "T-FAKE-0001.0",
        CONF_HOST: HOST,
        CONF_MAC: MAC.lower(),
        CONF_MODEL: "QN55FAKE",
        CONF_MODEL_ID: "23_FAKE_QTV",
    }
    assert [method for method, _ in network.calls].count("createAccessToken") == 1


async def test_existing_token(hass: HomeAssistant, clock: Clock, network: FakeTv) -> None:
    """With a token typed in, the TV is asked for none, not even while it is in standby."""
    network.device = device_answer(PowerState="standby")
    result = await start(hass, clock, **{CONF_NAME: "  Living room  "})
    assert form_error(result) == "tv_is_off"
    result = await submit(hass, clock, result, {"existing_token": {CONF_ACCESS_TOKEN: f" {TOKEN} "}})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Living room"
    assert result["data"][CONF_ACCESS_TOKEN] == TOKEN
    assert "createAccessToken" not in [method for method, _ in network.calls]


async def test_rejected_token(hass: HomeAssistant, clock: Clock, network: FakeTv) -> None:
    """A token the TV does not know is an error, with the field open, and no prompt appears."""
    result = await start(hass, clock)
    assert section_is_collapsed(result)
    result = await submit(hass, clock, result, {"existing_token": {CONF_ACCESS_TOKEN: "WRONG"}})
    assert form_error(result) == "token_rejected"
    assert not section_is_collapsed(result)
    assert network.calls == [("powerControl", {})]

    result = await submit(hass, clock, result, {"existing_token": {CONF_ACCESS_TOKEN: TOKEN}})
    assert result["type"] is FlowResultType.CREATE_ENTRY


def section_is_collapsed(result: ConfigFlowResult) -> bool:
    """Whether the token's section starts closed."""
    schema = result["data_schema"]
    assert schema is not None
    return bool(schema.schema["existing_token"].options["collapsed"])


async def test_token_that_cannot_be_checked(hass: HomeAssistant, clock: Clock, network: FakeTv) -> None:
    """A TV that goes silent, or refuses, is told from a wrong token."""
    result = await start(hass, clock)
    typed = {"existing_token": {CONF_ACCESS_TOKEN: TOKEN}}
    network.script["powerControl"] = [SILENT]
    assert form_error(await submit(hass, clock, result, typed)) == "connection_lost"
    network.script["powerControl"] = [FAILED]
    assert form_error(await submit(hass, clock, result, typed)) == "tv_refused"
    network.ip_reply = Reply(error=refused())
    assert form_error(await submit(hass, clock, result, typed)) == "ip_remote_disabled"
    network.ip_reply = None
    assert (await submit(hass, clock, result, typed))["type"] is FlowResultType.CREATE_ENTRY


async def test_tv_in_standby(hass: HomeAssistant, clock: Clock, network: FakeTv) -> None:
    """A TV that is off is asked to be turned on, before and after the button."""
    network.device = device_answer(PowerState="standby")
    result = await start(hass, clock)
    assert form_error(result) == "tv_is_off"
    assert form_error(await submit(hass, clock, result, NO_TOKEN)) == "tv_is_off"
    assert network.calls == []

    network.device = device_answer()
    assert (await pair(hass, clock, result))["type"] is FlowResultType.CREATE_ENTRY


@pytest.mark.parametrize(
    ("reply", "error"),
    [
        (Reply(error=refused()), "ip_remote_disabled"),
        (Reply(error=unreachable()), "connection_lost"),
    ],
)
async def test_ip_control_does_not_answer(
    hass: HomeAssistant, clock: Clock, network: FakeTv, reply: Reply, error: str
) -> None:
    """A closed port says where to open it, and the flow goes on from there."""
    result = await start(hass, clock)
    network.ip_reply = reply
    assert form_error(await submit(hass, clock, result, NO_TOKEN)) == error
    network.ip_reply = None
    assert (await pair(hass, clock, result))["type"] is FlowResultType.CREATE_ENTRY


async def test_tv_goes_away_before_pairing(hass: HomeAssistant, clock: Clock, network: FakeTv) -> None:
    """A TV that was there and no longer answers is an error, not the end."""
    result = await start(hass, clock)
    network.rest_reply = Reply(error=refused())
    assert form_error(await submit(hass, clock, result, NO_TOKEN)) == "connection_lost"


@pytest.mark.parametrize("typed", [NO_TOKEN, {"existing_token": {CONF_ACCESS_TOKEN: TOKEN}}], ids=["pair", "token"])
async def test_another_tv_takes_the_address(
    hass: HomeAssistant, clock: Clock, network: FakeTv, typed: dict[str, Any]
) -> None:
    """While the form was open: that TV gets no token and no prompt, and the flow ends."""
    result = await start(hass, clock)
    network.device = device_answer(duid="uuid:other")
    network.fingerprint = bytes(32)
    result = await submit(hass, clock, result, typed)
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "another_tv"
    assert network.calls == []


@pytest.mark.parametrize(
    ("step", "error"),
    [
        (SILENT, "prompt_not_accepted"),
        ({"code": -32002, "data": "Denied"}, "prompt_not_accepted"),
        ({"code": -32011}, "no_free_token"),
        (Reply(error=refused()), "ip_remote_disabled"),
        (Reply(error=aiohttp.ConnectionTimeoutError()), "connection_lost"),
        (Reply(b"<html>"), "connection_lost"),
        # A fault of ours, which must not put a second prompt on the screen.
        (Reply(error=RuntimeError()), "unknown"),
    ],
)
async def test_pairing_fails(
    hass: HomeAssistant, clock: Clock, network: FakeTv, step: dict[str, Any] | Reply, error: str
) -> None:
    """Every way out of the prompt leads back to the form; asking again is up to the user."""
    network.script["createAccessToken"] = [step]
    result = await pair(hass, clock, await start(hass, clock))
    assert form_error(result) == error
    await clock.advance(120)
    assert [method for method, _ in network.calls] == ["createAccessToken"]

    assert (await pair(hass, clock, result))["type"] is FlowResultType.CREATE_ENTRY


async def test_closing_the_flow_ends_the_pairing(hass: HomeAssistant, clock: Clock, network: FakeTv) -> None:
    """Nothing keeps waiting for the prompt of a flow that was closed."""
    network.latency = 20
    result = await submit(hass, clock, await start(hass, clock), NO_TOKEN)
    await clock.advance(1)
    hass.config_entries.flow.async_abort(result["flow_id"])
    await clock.settle()
    assert not [task for task in asyncio.all_tasks() if "smart_tv" in task.get_name()]


@pytest.mark.parametrize("token", [None, TOKEN])
async def test_nothing_stays_open(
    hass: HomeAssistant, clock: Clock, network: FakeTv, monkeypatch: pytest.MonkeyPatch, token: str | None
) -> None:
    """Every conversation of the flow is over when the flow is."""
    sessions: list[aiohttp.ClientSession] = []

    def create(hass: HomeAssistant) -> aiohttp.ClientSession:
        sessions.append(create_ip_control_session(hass))
        return sessions[-1]

    monkeypatch.setattr("custom_components.smart_tv.config_flow.create_ip_control_session", create)
    monkeypatch.setattr("custom_components.smart_tv.async_setup_entry", AsyncMock(return_value=True))
    monkeypatch.setattr("custom_components.smart_tv.async_unload_entry", AsyncMock(return_value=True))
    with patch.object(IpControlClient, "close", autospec=True, side_effect=IpControlClient.close) as close:
        result = await start(hass, clock)
        if token is None:
            await pair(hass, clock, result)
        else:
            await submit(hass, clock, result, {"existing_token": {CONF_ACCESS_TOKEN: token}})
    # The certificate; then the token or the prompt, and the firmware.
    assert len(sessions) == 3
    assert all(session.closed for session in sessions)
    assert close.await_count == 2


@pytest.mark.parametrize("missed", [2, 5])
async def test_reads_right_after_pairing_can_fail(
    hass: HomeAssistant, clock: Clock, network: FakeTv, missed: int
) -> None:
    """The TV's details are asked for three times; without them the token still counts."""
    network.script["getDeviceInformation"] = [SILENT] * missed
    await pair(hass, clock, await start(hass, clock))
    (entry,) = hass.config_entries.async_entries(DOMAIN)
    assert entry.data[CONF_FIRMWARE] == ("T-FAKE-0001.0" if missed == 2 else None)
    assert entry.data[CONF_ACCESS_TOKEN] == network.next_token


@pytest.mark.parametrize(
    ("reply", "reason"),
    [
        (Reply(error=refused()), "cannot_connect"),
        (Reply(error=TimeoutError()), "cannot_connect"),
        (Reply(b"<html>"), "not_supported"),
        (Reply.json(device_answer(OS="Orsay")), "not_supported"),
    ],
)
async def test_no_tv_at_the_address(
    hass: HomeAssistant, clock: Clock, network: FakeTv, reply: Reply, reason: str
) -> None:
    """An address without a TV that this integration knows ends the flow."""
    network.rest_reply = reply
    result = await start(hass, clock)
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == reason


async def test_address_is_read_three_times(hass: HomeAssistant, clock: Clock, network: FakeTv) -> None:
    """One missed read does not end the flow."""
    network.rest_script = [Reply(error=TimeoutError()), Reply(error=TimeoutError())]
    assert form_error(await start(hass, clock)) is None
    assert len(network.requests) == 3
    assert clock.elapsed == pytest.approx(4, abs=0.01)


@pytest.mark.parametrize(
    ("typed", "host"),
    [
        (f"  {HOST} ", HOST),
        (f"http://{HOST}:8001/api/v2/", HOST),
        (f"{HOST}:8001", HOST),
        ("192.0.2.1", "192.0.2.1"),
        ("192.0.2.1:8001", "192.0.2.1"),
        ("2001:db8::1", "2001:db8::1"),
        ("2001:DB8::1", "2001:db8::1"),
        (HOST.upper(), HOST),
        ("[2001:db8::1]", "2001:db8::1"),
    ],
)
async def test_address_as_people_type_it(
    hass: HomeAssistant, clock: Clock, network: FakeTv, typed: str, host: str
) -> None:
    """Spaces, a port and a whole URL are understood."""
    network.host = host
    assert form_error(await start(hass, clock, host=typed)) is None
    assert network.requests[0].url.host == host


@pytest.mark.parametrize("typed", ["http://[", "a b/c?d"])
async def test_nonsense_address(hass: HomeAssistant, clock: Clock, network: FakeTv, typed: str) -> None:
    """What cannot be an address reaches nobody."""
    result = await start(hass, clock, host=typed)
    assert result["reason"] == "cannot_connect"
    assert network.requests == []


async def test_same_tv_again(hass: HomeAssistant, clock: Clock, network: FakeTv, entry: MockConfigEntry) -> None:
    """Adding a TV that is set up changes nothing but its address."""
    entry.add_to_hass(hass)
    hass.config_entries.async_update_entry(entry, data={**entry.data, CONF_HOST: "old.example"})
    result = await start(hass, clock)
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"
    assert entry.data[CONF_HOST] == HOST
    assert entry.data[CONF_ACCESS_TOKEN] == TOKEN
    assert network.calls == []


async def test_other_integrations_are_named(hass: HomeAssistant, clock: Clock, network: FakeTv) -> None:
    """Whoever else is set up for this TV is named: by address, MAC address, ID or device."""
    network.device["device"]["name"] = None
    result = await start(hass, clock)
    assert (result["description_placeholders"] or {})["others"] == "–"
    hass.config_entries.flow.async_abort(result["flow_id"])

    entries: list[tuple[str, dict[str, Any], dict[str, Any]]] = [
        ("samsungtv", {CONF_HOST: HOST}, {}),
        ("wake_on_lan", {CONF_MAC: MAC.replace(":", "-")}, {}),
        ("not_installed", {}, {"unique_id": f"uuid:{UUID.upper()}"}),
        ("cast", {CONF_HOST: "other.example", CONF_MAC: 5}, {"unique_id": "other"}),
        ("dlna_dmr", {CONF_HOST: HOST}, {"source": SOURCE_IGNORE}),
        ("braviatv", {CONF_IP_ADDRESS: HOST}, {}),
        # Our own, for another TV that once had this address.
        (DOMAIN, {CONF_HOST: HOST}, {"unique_id": "other"}),
        # Not text, as Home Assistant asks, but such integrations exist.
        ("roku", {}, {"unique_id": 12345}),
    ]
    for domain, data, extra in entries:
        MockConfigEntry(domain=domain, data=data, **extra).add_to_hass(hass)
    for domain, details in [
        ("mqtt", {"connections": {(dr.CONNECTION_NETWORK_MAC, MAC)}}),
        ("upnp", {"identifiers": {("upnp", f"uuid:{UUID}")}}),
        ("hue", {"identifiers": {("hue", 12345)}}),
        ("zha", {"identifiers": {("lonely",)}}),
    ]:
        other = MockConfigEntry(domain=domain)
        other.add_to_hass(hass)
        dr.async_get(hass).async_get_or_create(config_entry_id=other.entry_id, **details)  # type: ignore[arg-type]

    result = await start(hass, clock)
    assert (result["description_placeholders"] or {})["others"] == (
        "MQTT, Samsung Smart TV, Sony Bravia TV, UPnP/IGD, Wake on LAN, not_installed"
    )


async def test_tv_without_a_name(hass: HomeAssistant, clock: Clock, network: FakeTv) -> None:
    """A TV that gives itself no name still gets one."""
    network.device = {"device": {"OS": "Tizen", "duid": f"uuid:{UUID}"}}
    result = await start(hass, clock)
    result = await submit(hass, clock, result, {"existing_token": {CONF_ACCESS_TOKEN: TOKEN}})
    assert result["title"] == "Smart TV"
