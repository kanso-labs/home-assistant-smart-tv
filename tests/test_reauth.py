"""An entry whose TV rejects the token or presents another certificate, and reconfiguring one."""

import asyncio
import json
from pathlib import Path
from typing import Any

import pytest
from homeassistant.config_entries import (
    SOURCE_REAUTH,
    SOURCE_RECONFIGURE,
    SOURCE_USER,
    ConfigEntryState,
    ConfigFlowResult,
)
from homeassistant.const import CONF_ACCESS_TOKEN, CONF_HOST
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import entity_registry as er

from custom_components.smart_tv.const import CONF_FINGERPRINT, DOMAIN
from custom_components.smart_tv.line import async_line
from tests.fakes.fake_tv import FAILED, FINGERPRINT, HOST, TOKEN, UUID, FakeTv, Reply, device_answer, refused
from tests.watched import Watched

OTHER = bytes(range(100, 132))
OTHERS_END = "64:65:66:67 … 80:81:82:83"
NO_TOKEN: dict[str, Any] = {"existing_token": {}}
LOST = Reply(error=TimeoutError())
LANGUAGES = [
    json.loads(path.read_text(encoding="utf-8"))["config"]
    for path in (Path(__file__).parent.parent / "custom_components/smart_tv/translations").glob("*.json")
]


def described(result: ConfigFlowResult) -> ConfigFlowResult:
    """Check that everything a result shows has words in every language, and return it."""
    for words in LANGUAGES:
        if result["type"] in (FlowResultType.FORM, FlowResultType.MENU):
            step = words["step"][result["step_id"]]
            step["description"].format(**(result["description_placeholders"] or {}))
            menu = result.get("menu_options", {})
            assert all(option in menu for option in step.get("menu_options", ()))
            assert set((result.get("errors") or {}).values()) <= words["error"].keys()
        if result["type"] is FlowResultType.ABORT and result.get("translation_domain") is None:
            assert result["reason"] in words["abort"]
    return result


class Flow:
    """One flow of an entry, as its user goes through it."""

    def __init__(self, watched: Watched, result: ConfigFlowResult) -> None:
        """Begin at the first step."""
        self.watched = watched
        self.result = described(result)

    async def send(self, user_input: dict[str, Any] | None = None) -> str:
        """Send what is on the screen; return where that leads."""
        flows = self.watched.hass.config_entries.flow
        user_input = {} if user_input is None else user_input
        self.result = described(await self.watched.clock.run(flows.async_configure(self.result["flow_id"], user_input)))
        await self.watched.clock.settle()
        return self.where()

    async def pair(self) -> str:
        """Ask for a new token, and wait for whatever becomes of the prompt."""
        assert await self.send(NO_TOKEN) == "pairing"
        flows = self.watched.hass.config_entries.flow
        while flows.async_get(self.result["flow_id"])["step_id"] == "pairing":
            await self.watched.clock.advance(1)
        return await self.send()

    def where(self) -> str:
        """The step, or how it ended."""
        ended = self.result["type"] is FlowResultType.ABORT
        return self.result["reason"] if ended else self.result["step_id"]

    def error(self) -> str | None:
        """The error on the form."""
        assert self.result["type"] is FlowResultType.FORM
        return (self.result["errors"] or {}).get("base")

    def shows(self, name: str) -> str:
        """What the form's text says for a placeholder."""
        return (self.result["description_placeholders"] or {})[name]


async def reauth(watched: Watched) -> Flow:
    """The one reauthentication that there is, at the step that the user finds."""
    flows = watched.hass.config_entries.flow
    (progress,) = flows.async_progress_by_handler(DOMAIN, match_context={"source": SOURCE_REAUTH})
    return Flow(watched, await watched.clock.run(flows.async_configure(progress["flow_id"])))


async def reconfigure(watched: Watched, choice: str) -> Flow:
    """Open the menu, and choose from it."""
    result = await watched.hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_RECONFIGURE, "entry_id": watched.entry.entry_id}
    )
    flow = Flow(watched, result)
    assert flow.where() == "reconfigure"
    await flow.send({"next_step_id": choice})
    return flow


def shown(watched: Watched) -> dict[str, str]:
    """The state of every entity of the entry, by ID."""
    entities = er.async_entries_for_config_entry(er.async_get(watched.hass), watched.entry.entry_id)
    states = {entity.entity_id: watched.hass.states.get(entity.entity_id) for entity in entities}
    return {entity_id: state.state for entity_id, state in states.items() if state is not None}


async def works_again(watched: Watched, **changed: str) -> None:
    """Check that the entry holds what is new, and that every entity is back."""
    # The reload runs in a task of its own.
    await watched.clock.advance(1)
    assert watched.entry.state is ConfigEntryState.LOADED
    expected = {CONF_ACCESS_TOKEN: TOKEN, CONF_FINGERPRINT: FINGERPRINT.hex(), CONF_HOST: HOST} | changed
    assert {name: watched.entry.data[name] for name in expected} == expected
    assert watched.entry.data["model"] == "QN55FAKE"
    assert shown(watched) == {
        "binary_sensor.fake_tv_ip_control": "on",
        "media_player.fake_tv": "on",
        "remote.fake_tv": "on",
    }
    assert not list(watched.hass.config_entries.flow.async_progress())
    assert len(watched.hass.config_entries.async_entries(DOMAIN)) == 1


async def test_rejected_token(watched: Watched, tv: FakeTv) -> None:
    """The user is asked once, the entry stays loaded, and pairing again brings everything back."""
    await watched.start()
    before = shown(watched)
    tv.tokens.clear()
    await watched.clock.advance(35)
    assert watched.entry.state is ConfigEntryState.LOADED
    assert shown(watched) == {
        "binary_sensor.fake_tv_ip_control": "off",
        "media_player.fake_tv": "unavailable",
        "remote.fake_tv": "unavailable",
    }
    # The TV was told the old token once more, and never again.
    asked = len(tv.calls)
    # The power state is still followed.
    tv.switch(on=False)
    await watched.clock.advance(25)
    assert watched.state().is_on is True
    assert watched.coordinator.power.is_on is False
    tv.switch(on=True)
    await watched.clock.advance(25)
    assert len(tv.calls) == asked

    flow = await reauth(watched)
    assert flow.where() == "reauth_confirm"
    assert flow.shows("name") == "Fake TV"
    assert await flow.send() == "ip_control"
    assert flow.error() is None
    assert await flow.pair() == "reauth_successful"
    await works_again(watched, access_token=tv.next_token)
    assert shown(watched) == before
    assert watched.count("createAccessToken") == 1


async def test_rejected_token_at_setup(watched: Watched, tv: FakeTv) -> None:
    """An entry that cannot be set up for it asks too, and is set up with the new token."""
    tv.tokens = {"FAKE-OTHER-ACCESS"}
    watched.entry.add_to_hass(watched.hass)
    await watched.clock.run(watched.hass.config_entries.async_setup(watched.entry.entry_id))
    assert watched.entry.state is ConfigEntryState.SETUP_RETRY
    await watched.clock.advance(60)
    flow = await reauth(watched)
    await flow.send()
    assert await flow.send({"existing_token": {CONF_ACCESS_TOKEN: "WRONG"}}) == "ip_control"
    assert flow.error() == "token_rejected"
    assert await flow.send({"existing_token": {CONF_ACCESS_TOKEN: "FAKE-OTHER-ACCESS"}}) == "reauth_successful"
    await works_again(watched, access_token="FAKE-OTHER-ACCESS")
    assert watched.count("createAccessToken") == 0


async def test_changed_certificate(watched: Watched, tv: FakeTv) -> None:
    """Nothing is sent until the user has seen both certificates; then the old token is enough."""
    await watched.start()
    asked = len(tv.calls)
    tv.fingerprint = OTHER
    await watched.clock.advance(35)
    flow = await reauth(watched)
    assert flow.where() == "certificate_changed"
    assert flow.error() is None
    assert flow.shows("old") == "00:01:02:03 … 1C:1D:1E:1F"
    assert flow.shows("new") == OTHERS_END
    assert len(tv.calls) == asked
    assert watched.entry.data[CONF_FINGERPRINT] == FINGERPRINT.hex()

    assert await flow.send() == "reauth_successful"
    assert tv.calls[asked] == ("powerControl", {})
    await works_again(watched, fingerprint=OTHER.hex())


async def test_certificate_changes_twice(watched: Watched, tv: FakeTv) -> None:
    """What was confirmed is the certificate on the screen, not whichever comes next."""
    await watched.start()
    tv.fingerprint = OTHER
    await watched.clock.advance(15)
    asked = len(tv.calls)
    flow = await reauth(watched)
    tv.fingerprint = bytes(range(50, 82))
    assert await flow.send() == "certificate_changed"
    assert flow.error() == "certificate_changed"
    assert flow.shows("old") == "00:01:02:03 … 1C:1D:1E:1F"
    assert flow.shows("new") == "32:33:34:35 … 4E:4F:50:51"
    assert len(tv.calls) == asked
    # The first one is back, and needs nobody's word.
    tv.fingerprint = FINGERPRINT
    assert await flow.send() == "reauth_successful"
    await works_again(watched)


async def test_changed_certificate_and_rejected_token(watched: Watched, tv: FakeTv) -> None:
    """A factory reset changes both: the pairing follows, with the certificate just confirmed."""
    await watched.start()
    tv.fingerprint = OTHER
    tv.tokens.clear()
    await watched.clock.advance(15)
    flow = await reauth(watched)
    tv.script["powerControl"] = [LOST, FAILED]
    assert await flow.send() == "certificate_changed"
    assert flow.error() == "connection_lost"
    assert flow.shows("old") == "00:01:02:03 … 1C:1D:1E:1F"
    assert await flow.send() == "certificate_changed"
    assert flow.error() == "tv_refused"
    assert await flow.send() == "reauth_confirm"
    assert await flow.send() == "ip_control"
    assert flow.error() is None
    assert await flow.pair() == "reauth_successful"
    await works_again(watched, access_token=tv.next_token, fingerprint=OTHER.hex())


@pytest.mark.parametrize("typed", [NO_TOKEN, {"existing_token": {CONF_ACCESS_TOKEN: "SECRET"}}], ids=["pair", "token"])
async def test_certificate_changes_while_pairing(watched: Watched, tv: FakeTv, typed: dict[str, Any]) -> None:
    """Pairing again takes no certificate that the user has not seen."""
    await watched.start()
    tv.tokens.clear()
    await watched.clock.advance(15)
    flow = await reauth(watched)
    await flow.send()
    asked = len(tv.calls)
    tv.fingerprint = OTHER
    assert await flow.send(typed) == "certificate_changed"
    assert flow.error() is None
    assert flow.shows("new") == OTHERS_END
    assert len(tv.calls) == asked
    assert await flow.send() == "ip_control"
    assert flow.error() is None
    assert await flow.pair() == "reauth_successful"
    await works_again(watched, access_token=tv.next_token, fingerprint=OTHER.hex())


@pytest.mark.parametrize("certificate", [True, False])
async def test_another_tv_at_the_address(watched: Watched, tv: FakeTv, certificate: bool) -> None:
    """It is sent nothing, whatever the user confirms."""
    await watched.start()
    if certificate:
        tv.fingerprint = OTHER
    else:
        tv.tokens.clear()
    await watched.clock.advance(15)
    asked = len(tv.calls)
    flow = await reauth(watched)
    if not certificate:
        await flow.send()
    tv.device = device_answer(duid="uuid:other")
    assert await flow.send(None if certificate else NO_TOKEN) == "unique_id_mismatch"
    assert len(tv.calls) == asked
    # The poll says it from here on, and nobody is asked again.
    await watched.clock.advance(35)
    assert not list(watched.hass.config_entries.flow.async_progress())
    assert watched.entry.data[CONF_FINGERPRINT] == FINGERPRINT.hex()


async def test_new_address(watched: Watched, tv: FakeTv) -> None:
    """The same TV at another address is taken, and nothing else changes."""
    await watched.start()
    flow = await reconfigure(watched, "address")
    assert flow.where() == "address"
    schema = flow.result["data_schema"]
    assert schema is not None
    (field,) = schema.schema
    assert field.description == {"suggested_value": HOST}

    tv.host = "new.example"
    assert await flow.send({CONF_HOST: " http://NEW.example:8001/ "}) == "reconfigure_successful"
    await works_again(watched, host="new.example")


async def test_address_of_another_tv(watched: Watched, tv: FakeTv) -> None:
    """It is refused before it is sent anything."""
    await watched.start()
    flow = await reconfigure(watched, "address")
    asked = len(tv.calls)
    tv.device = device_answer(duid="uuid:other")
    assert await flow.send({CONF_HOST: HOST}) == "unique_id_mismatch"
    assert len(tv.calls) == asked
    tv.device = device_answer()
    await works_again(watched)


@pytest.mark.parametrize(
    ("reply", "error"), [(Reply(error=refused()), "cannot_connect"), (Reply(b"<html>"), "not_supported")]
)
async def test_wrong_address(watched: Watched, tv: FakeTv, reply: Reply, error: str) -> None:
    """The form stays, with what was typed, and the right address goes on from there."""
    await watched.start()
    flow = await reconfigure(watched, "address")
    tv.rest_reply = reply
    assert await flow.send({CONF_HOST: HOST.upper()}) == "address"
    assert flow.error() == error
    schema = flow.result["data_schema"]
    assert schema is not None
    (field,) = schema.schema
    assert field.description == {"suggested_value": HOST.upper()}
    tv.rest_reply = None
    assert await flow.send({CONF_HOST: HOST}) == "reconfigure_successful"
    await works_again(watched)


@pytest.mark.parametrize("silent", ["port", "read"])
async def test_new_address_of_a_tv_without_ip_control(watched: Watched, tv: FakeTv, silent: str) -> None:
    """The address is right all the same: REST has said whose it is."""
    await watched.start()
    flow = await reconfigure(watched, "address")
    if silent == "port":
        tv.ip_reply = Reply(error=refused())
    else:
        tv.script["powerControl"] = [LOST]
    assert await flow.send({CONF_HOST: HOST}) == "reconfigure_successful"
    tv.ip_reply = None
    await watched.clock.advance(15)
    await works_again(watched)


async def test_new_address_and_nothing_else_is_right(watched: Watched, tv: FakeTv) -> None:
    """The certificate and the token are settled in the same flow, and no other one starts."""
    await watched.start()
    tv.fingerprint = OTHER
    tv.tokens.clear()
    flow = await reconfigure(watched, "address")
    await watched.clock.advance(15)
    assert len(list(watched.hass.config_entries.flow.async_progress())) == 1
    assert await flow.send({CONF_HOST: HOST}) == "certificate_changed"
    assert await flow.send() == "reauth_confirm"
    assert await flow.send() == "ip_control"
    assert await flow.pair() == "reconfigure_successful"
    await works_again(watched, access_token=tv.next_token, fingerprint=OTHER.hex())


async def test_new_address_with_a_rejected_token(watched: Watched, tv: FakeTv) -> None:
    """Also when somebody was already asked to pair again: that question goes away."""
    await watched.start()
    tv.tokens.clear()
    await watched.clock.advance(15)
    assert (await reauth(watched)).where() == "reauth_confirm"
    flow = await reconfigure(watched, "address")
    assert await flow.send({CONF_HOST: HOST}) == "reauth_confirm"
    await flow.send()
    assert await flow.pair() == "reconfigure_successful"
    await works_again(watched, access_token=tv.next_token)


async def test_pair_again_with_a_changed_certificate(watched: Watched, tv: FakeTv) -> None:
    """The old token would still do, but the user asked for a new one."""
    await watched.start()
    flow = await reconfigure(watched, "pair_again")
    tv.fingerprint = OTHER
    assert await flow.send(NO_TOKEN) == "certificate_changed"
    assert await flow.send() == "ip_control"
    assert await flow.pair() == "reconfigure_successful"
    await works_again(watched, access_token=tv.next_token, fingerprint=OTHER.hex())


async def test_flow_waits_for_a_request_under_way(watched: Watched, tv: FakeTv) -> None:
    """The certificate is not read while the entry talks to the TV: the fake TV would say so."""
    await watched.start()
    flow = await reconfigure(watched, "address")
    tv.latency = 3
    key = watched.start_action("remote", "send_command", command=["KEY_UP"])
    await watched.clock.settle()
    assert await flow.send({CONF_HOST: HOST}) == "reconfigure_successful"
    assert key.done()
    tv.latency = 0.1
    await watched.clock.run(key)
    # The reload began with a slow TV.
    await watched.clock.advance(10)
    await works_again(watched)


async def test_pair_again(watched: Watched, tv: FakeTv) -> None:
    """While the question is on the TV, nothing else is sent to it; what was asked waits."""
    await watched.start()
    flow = await reconfigure(watched, "pair_again")
    assert flow.where() == "ip_control"
    assert flow.error() is None
    tv.latency = 20
    assert await flow.send(NO_TOKEN) == "pairing"
    asked = len(tv.calls)
    key = watched.start_action("remote", "send_command", command=["KEY_UP"])
    await watched.clock.advance(19)
    assert [method for method, _ in tv.calls[asked - 1 :]] == ["createAccessToken"]
    tv.latency = 0.1
    # The TV has forgotten the old token, and the entry has the new one at once.
    await watched.clock.run(key)
    assert ("remoteKeyControl", {"remoteKey": "cursorUp"}) in tv.calls
    assert watched.entry.data[CONF_ACCESS_TOKEN] == tv.next_token
    assert await flow.send() == "reconfigure_successful"
    await works_again(watched, access_token=tv.next_token)


@pytest.mark.parametrize("state", ["loaded", "setup_retry", "new_certificate"])
async def test_flow_left_after_allow(watched: Watched, tv: FakeTv, state: str) -> None:
    """The new token is stored before the last step, so it outlives a flow that nobody finishes, and a restart."""
    if state == "setup_retry":
        tv.tokens.clear()
        watched.entry.add_to_hass(watched.hass)
        await watched.clock.run(watched.hass.config_entries.async_setup(watched.entry.entry_id))
    else:
        await watched.start()
        tv.tokens.clear()
        await watched.clock.advance(15)
    flow = await reauth(watched)
    await flow.send()
    if state == "new_certificate":
        tv.fingerprint = OTHER
        assert await flow.send(NO_TOKEN) == "certificate_changed"
        assert await flow.send() == "ip_control"
    assert await flow.send(NO_TOKEN) == "pairing"
    await watched.clock.advance(1)
    # "Allow" was chosen, and the browser is closed.
    assert watched.count("createAccessToken") == 1
    watched.hass.config_entries.flow.async_abort(flow.result["flow_id"])
    assert watched.entry.data[CONF_ACCESS_TOKEN] == tv.next_token
    if state != "setup_retry":
        # At once, without a reload.
        await watched.clock.advance(15)
        assert shown(watched)["media_player.fake_tv"] == "on"
    # As a restart does, it starts from what is stored.
    assert await watched.clock.run(watched.hass.config_entries.async_reload(watched.entry.entry_id))
    fingerprint = OTHER if state == "new_certificate" else FINGERPRINT
    await works_again(watched, access_token=tv.next_token, fingerprint=fingerprint.hex())
    assert watched.count("createAccessToken") == 1


async def test_turn_on_behind_the_question(watched: Watched, tv: FakeTv) -> None:
    """It goes out with the new token, after an "Allow" on a TV that is then turned off."""
    await watched.start()
    flow = await reconfigure(watched, "pair_again")
    tv.latency = 20
    assert await flow.send(NO_TOKEN) == "pairing"
    await watched.clock.advance(1)
    tv.switch(on=False)
    turning_on = watched.start_action("media_player", "turn_on")
    await watched.clock.advance(18)
    assert watched.count("powerControl", power="powerOn") == 0
    tv.latency = 0.1
    await watched.clock.run(turning_on)
    assert watched.count("powerControl", power="powerOn") == 1
    assert await flow.send() == "reconfigure_successful"
    await works_again(watched, access_token=tv.next_token)


async def test_new_token_at_a_new_address(watched: Watched, tv: FakeTv) -> None:
    """The client at the old address never gets the new token, also when a second flow finds the new one stored."""
    await watched.start()
    tv.tokens.clear()
    tv.host, tv.alias = "new.example", HOST
    flow = await reconfigure(watched, "address")
    assert await flow.send({CONF_HOST: "new.example"}) == "reauth_confirm"
    assert await flow.send() == "ip_control"
    for pairings in (1, 2):
        assert await flow.send(NO_TOKEN) == "pairing"
        await watched.clock.advance(1)
        assert watched.count("createAccessToken") == pairings
        # Left right after "Allow", so nothing reloads the entry.
        watched.hass.config_entries.flow.async_abort(flow.result["flow_id"])
        assert watched.entry.data[CONF_HOST] == "new.example"
        await watched.clock.advance(35)
        flow = await reconfigure(watched, "pair_again")
    sent = [request.body or b"" for request in tv.requests if request.url.host == HOST]
    assert any(TOKEN.encode() in body for body in sent)
    assert not any(tv.next_token.encode() in body for body in sent)
    watched.hass.config_entries.flow.async_abort(flow.result["flow_id"])
    assert await watched.clock.run(watched.hass.config_entries.async_reload(watched.entry.entry_id))
    await works_again(watched, access_token=tv.next_token, host="new.example")


@pytest.mark.parametrize("typed", [NO_TOKEN, {"existing_token": {CONF_ACCESS_TOKEN: TOKEN}}], ids=["pair", "token"])
async def test_entry_removed_before_the_question(watched: Watched, tv: FakeTv, typed: dict[str, Any]) -> None:
    """A flow whose entry is gone ends, and puts no question on the TV."""
    await watched.start()
    flow = await reconfigure(watched, "pair_again")
    await watched.clock.run(watched.hass.config_entries.async_remove(watched.entry.entry_id))
    assert await flow.send(typed) == "entry_removed"
    assert watched.count("createAccessToken") == 0


async def test_entry_removed_during_the_question(watched: Watched, tv: FakeTv) -> None:
    """After "Allow" too: there is nothing to store the token in, and no second question."""
    await watched.start()
    flow = await reconfigure(watched, "pair_again")
    tv.latency = 20
    assert await flow.send(NO_TOKEN) == "pairing"
    await watched.clock.advance(5)
    await watched.clock.run(watched.hass.config_entries.async_remove(watched.entry.entry_id))
    await watched.clock.advance(20)
    assert await flow.send() == "entry_removed"
    assert watched.count("createAccessToken") == 1
    assert not list(watched.hass.config_entries.flow.async_progress())


async def test_setup_is_tried_again_during_the_question(watched: Watched, tv: FakeTv) -> None:
    """An entry whose token was rejected at setup sends nothing while the user pairs."""
    tv.tokens = {"FAKE-OTHER-ACCESS"}
    watched.entry.add_to_hass(watched.hass)
    await watched.clock.run(watched.hass.config_entries.async_setup(watched.entry.entry_id))
    flow = await reauth(watched)
    await flow.send()
    tv.script["createAccessToken"] = [Reply(error=TimeoutError(), delay=29)]
    assert await flow.send(NO_TOKEN) == "pairing"
    asked = len(tv.calls)
    # Home Assistant tries again after 5 s, 10 s and so on.
    await watched.clock.advance(28)
    assert len(tv.calls) == asked
    assert watched.entry.state is ConfigEntryState.SETUP_RETRY
    assert watched.entry.error_reason_translation_key == "pairing_under_way"
    await watched.clock.advance(2)
    flow = await reauth(watched)
    assert flow.where() == "ip_control"
    assert flow.error() == "prompt_not_accepted"
    # Without the question, the setup goes on by itself, and still has the wrong token.
    await watched.clock.advance(90)
    assert len(tv.calls) > asked
    assert watched.entry.error_reason_translation_key == "token_rejected"
    assert await flow.pair() == "reauth_successful"
    await works_again(watched, access_token=tv.next_token)


async def test_reload_during_the_question(watched: Watched, tv: FakeTv) -> None:
    """The setup gives up after 5 s, and the end of the flow sets the entry up."""
    await watched.start()
    flow = await reconfigure(watched, "pair_again")
    tv.latency = 20
    assert await flow.send(NO_TOKEN) == "pairing"
    asked = len(tv.calls)
    await watched.clock.advance(2)
    reloading = asyncio.ensure_future(watched.hass.config_entries.async_reload(watched.entry.entry_id))
    await watched.clock.advance(4.5)
    assert not reloading.done()
    await watched.clock.advance(1)
    assert reloading.done()
    assert watched.entry.state is ConfigEntryState.SETUP_RETRY
    await watched.clock.advance(12)
    assert [method for method, _ in tv.calls[asked - 1 :]] == ["createAccessToken"]
    tv.latency = 0.1
    await watched.clock.advance(2)
    assert await flow.send() == "reconfigure_successful"
    await works_again(watched, access_token=tv.next_token)


async def test_setup_waits_for_a_short_conversation(watched: Watched, tv: FakeTv) -> None:
    """A flow that only checks something does not make the setup fail."""
    await watched.start()
    line = async_line(watched.hass, UUID)
    await line.acquire()
    reloading = asyncio.ensure_future(watched.hass.config_entries.async_reload(watched.entry.entry_id))
    await watched.clock.advance(4)
    line.release()
    assert await watched.clock.run(reloading)
    assert watched.entry.state is ConfigEntryState.LOADED


async def test_flow_for_a_new_tv_has_the_same_line(watched: Watched, tv: FakeTv) -> None:
    """A first flow, begun before the entry was there, keeps the entry waiting too."""
    flows = watched.hass.config_entries.flow
    result = await watched.clock.run(flows.async_init(DOMAIN, context={"source": SOURCE_USER}, data={CONF_HOST: HOST}))
    flow = Flow(watched, result)
    tv.latency = 20
    assert await flow.send(NO_TOKEN) == "pairing"
    assert async_line(watched.hass, UUID).locked()
