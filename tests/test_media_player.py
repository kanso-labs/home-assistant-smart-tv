"""The TV as a media player, through Home Assistant's actions."""

from dataclasses import replace
from typing import Any

import pytest
from homeassistant.components.media_player import MediaPlayerEntityFeature
from homeassistant.core import HomeAssistant, State
from homeassistant.exceptions import HomeAssistantError, ServiceNotSupported, ServiceValidationError
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant.common import MockConfigEntry, snapshot_platform
from syrupy.assertion import SnapshotAssertion

from custom_components.smart_tv.const import CONF_FIRMWARE, DOMAIN
from custom_components.smart_tv.power import TvPower
from tests.fakes.fake_tv import FAILED, UUID, FakeTv, Reply, refused
from tests.watched import Watched

PLAYER = "media_player.fake_tv"


@pytest.fixture(name="running")
async def running_fixture(watched: Watched) -> Watched:
    """A TV that was on when Home Assistant started."""
    await watched.start()
    return watched


@pytest.fixture(name="standby")
async def standby_fixture(watched: Watched, tv: FakeTv) -> Watched:
    """A TV that was in standby when Home Assistant started."""
    tv.switch(on=False)
    await watched.start()
    return watched


def player(hass: HomeAssistant) -> State:
    """The media player's state."""
    state = hass.states.get(PLAYER)
    assert state is not None
    return state


async def fails(watched: Watched, action: str, key: str, **data: Any) -> None:
    """Check that an action fails, and why."""
    with pytest.raises(HomeAssistantError) as caught:
        await watched.act("media_player", action, **data)
    assert caught.value.translation_key == key


async def test_entity_and_device(
    hass: HomeAssistant, running: Watched, entity_registry: er.EntityRegistry, snapshot: SnapshotAssertion
) -> None:
    """The entity and the device, as they are registered."""
    await snapshot_platform(hass, entity_registry, snapshot, running.entry.entry_id)
    device = dr.async_get(hass).async_get_device_by_identifier((DOMAIN, UUID), running.entry.entry_id)
    assert device == snapshot(name="device")


async def test_device_without_a_mac(
    hass: HomeAssistant, watched: Watched, entry: MockConfigEntry, device_registry: dr.DeviceRegistry
) -> None:
    """A model that does not report its MAC address has a device all the same."""
    entry.add_to_hass(hass)
    hass.config_entries.async_update_entry(entry, data={**entry.data, "mac": None})
    await watched.start()
    (device,) = dr.async_entries_for_config_entry(device_registry, entry.entry_id)
    assert device.connections == set()


async def test_on_and_off(hass: HomeAssistant, standby: Watched, tv: FakeTv) -> None:
    """Turned on and off, with nothing but the two power commands."""
    assert player(hass).state == "off"
    await standby.act("media_player", "turn_on")
    assert player(hass).state == "on"
    await standby.act("media_player", "turn_off")
    assert player(hass).state == "off"
    assert standby.count("powerControl", power="powerOn") == 1
    assert standby.count("powerControl", power="powerOff") == 1
    assert {method for method, _ in tv.calls} <= {"powerControl", "getTVStates", "getDeviceInformation"}


async def test_not_known_yet(hass: HomeAssistant, running: Watched) -> None:
    """A TV that nobody has looked at is not said to be off."""
    running.coordinator.async_set_updated_data(replace(running.state(), is_on=None))
    assert player(hass).state == "unknown"


async def test_unreachable_can_be_turned_on(hass: HomeAssistant, running: Watched, tv: FakeTv) -> None:
    """A TV that answers nothing is off, not unavailable, so the action reaches it."""
    tv.rest_reply = tv.ip_reply = Reply(error=refused())
    await running.clock.advance(30)
    assert player(hass).state == "off"
    await fails(running, "turn_on", "no_connection")
    tv.rest_reply = tv.ip_reply = None
    tv.switch(on=False)
    await running.act("media_player", "turn_on")
    assert player(hass).state == "on"


async def test_rejected_token(hass: HomeAssistant, running: Watched, tv: FakeTv) -> None:
    """Nothing can be done without a token."""
    tv.tokens.clear()
    await running.poll()
    assert player(hass).state == "unavailable"


async def test_actions_while_starting(hass: HomeAssistant, standby: Watched, tv: FakeTv) -> None:
    """They are told at once, and do not wait behind the one that turns the TV on."""
    tv.restarts_for = 60
    turning_on = standby.start_action("media_player", "turn_on")
    await standby.clock.advance(10)
    now = standby.clock.now
    await fails(standby, "volume_set", "tv_is_starting", volume_level=0.2)
    await fails(standby, "select_source", "tv_is_starting", source="HDMI 2")
    await standby.act("media_player", "turn_on")
    assert standby.clock.now - now < 0.1
    await standby.clock.run(turning_on)
    assert player(hass).state == "on"
    assert tv.states["volume"] == 10
    assert standby.count("powerControl", power="powerOn") == 1


async def test_volume(hass: HomeAssistant, running: Watched, tv: FakeTv) -> None:
    """Set, stepped and muted."""
    await running.act("media_player", "volume_set", volume_level=0.29)
    assert tv.states["volume"] == 29
    assert player(hass).attributes["volume_level"] == 0.29
    await running.act("media_player", "volume_up")
    await running.act("media_player", "volume_up")
    await running.act("media_player", "volume_down")
    await running.clock.advance(2)
    assert player(hass).attributes["volume_level"] == 0.3
    assert running.count("directVolumeControl") == 1
    await running.act("media_player", "volume_mute", is_volume_muted=True)
    assert player(hass).attributes["is_volume_muted"] is True
    await running.act("media_player", "volume_mute", is_volume_muted=False)
    assert tv.states["mute"] == "muteOff"


async def test_volume_of_a_receiver(hass: HomeAssistant, running: Watched, tv: FakeTv) -> None:
    """On the optical output the TV reports 0 and sets nothing, but passes the steps on."""
    tv.states |= {"speakerSelect": "optical", "volume": 0}
    await running.poll()
    attributes = player(hass).attributes
    assert "volume_level" not in attributes
    assert not attributes["supported_features"] & MediaPlayerEntityFeature.VOLUME_SET
    with pytest.raises(ServiceNotSupported):
        await running.act("media_player", "volume_set", volume_level=0.2)
    assert "is_volume_muted" not in attributes
    with pytest.raises(ServiceNotSupported):
        await running.act("media_player", "volume_mute", is_volume_muted=True)
    await running.act("media_player", "volume_up")
    assert running.count("volumeUpDnControl") == 1

    # Off, starting or unreachable, the TV does not say, and nothing comes back.
    await running.act("media_player", "turn_off")
    assert not player(hass).attributes["supported_features"] & MediaPlayerEntityFeature.VOLUME_SET
    await running.act("media_player", "turn_on")
    assert not player(hass).attributes["supported_features"] & MediaPlayerEntityFeature.VOLUME_MUTE

    # An output that is not the TV's own, but whose volume the TV does set.
    tv.states |= {"speakerSelect": "bluetooth", "volume": 7}
    await running.poll()
    assert player(hass).attributes["volume_level"] == 0.07
    # A model that does not name its output.
    tv.states |= {"speakerSelect": None, "volume": 0}
    await running.poll()
    assert player(hass).attributes["volume_level"] == 0

    tv.states |= {"speakerSelect": "internal"}
    await running.poll()
    assert player(hass).attributes["volume_level"] == 0
    assert player(hass).attributes["supported_features"] & MediaPlayerEntityFeature.VOLUME_SET
    assert player(hass).attributes["supported_features"] & MediaPlayerEntityFeature.VOLUME_MUTE


@pytest.mark.parametrize(
    ("action", "data"),
    [
        ("volume_set", {"volume_level": 0.2}),
        ("volume_up", {}),
        ("volume_down", {}),
        ("volume_mute", {"is_volume_muted": True}),
    ],
)
async def test_off(standby: Watched, tv: FakeTv, action: str, data: dict[str, Any]) -> None:
    """A TV that is off is sent nothing, and the user is told."""
    asked = len(tv.calls)
    await fails(standby, action, "tv_is_off", **data)
    assert len(tv.calls) == asked


async def test_source(hass: HomeAssistant, running: Watched, tv: FakeTv) -> None:
    """Every input can be selected, and a name we do not know is still shown."""
    assert player(hass).attributes["source"] == "HDMI 1"
    for source in player(hass).attributes["source_list"]:
        await running.act("media_player", "select_source", source=source)
        assert player(hass).attributes["source"] == source
        assert tv.states["inputSource"] == source.replace(" ", "")
    await running.clock.advance(5)
    tv.states["inputSource"] = "Component"
    await running.poll()
    assert player(hass).attributes["source"] == "Component"


async def test_source_refused(hass: HomeAssistant, running: Watched, tv: FakeTv) -> None:
    """An input with nothing connected is refused, and the old one stays."""
    tv.script["inputSourceControl"] = [FAILED]
    await fails(running, "select_source", "refused", source="HDMI 4")
    assert player(hass).attributes["source"] == "HDMI 1"


async def test_source_lost_on_a_tv_that_is_on(hass: HomeAssistant, running: Watched, tv: FakeTv) -> None:
    """Only a TV that was just turned on is sent it again."""
    tv.script["inputSourceControl"] = [Reply(error=TimeoutError())]
    await fails(running, "select_source", "no_answer", source="HDMI 2")
    assert player(hass).attributes["source"] == "HDMI 1"
    await running.clock.advance(20)
    assert running.count("inputSourceControl") == 1


async def test_unknown_source(running: Watched, tv: FakeTv) -> None:
    """The error names the sources there are."""
    with pytest.raises(ServiceValidationError) as caught:
        await running.act("media_player", "select_source", source="VHS")
    assert caught.value.translation_placeholders == {"source": "VHS", "sources": "TV, HDMI 1, HDMI 2, HDMI 3, HDMI 4"}
    assert running.count("inputSourceControl") == 0


async def test_source_of_a_tv_that_is_off(hass: HomeAssistant, standby: Watched, tv: FakeTv) -> None:
    """The TV is turned on first, and the input sent again when the TV drops it."""
    selecting = standby.start_action("media_player", "select_source", source="HDMI 2")
    await standby.clock.advance(2)
    assert standby.count("inputSourceControl") == 1
    tv.states["inputSource"] = "HDMI1"
    tv.script["getTVStates"] = [Reply(b"<html>")]
    await standby.clock.run(selecting)
    assert player(hass).attributes["source"] == "HDMI 2"
    assert standby.count("inputSourceControl") == 2


@pytest.mark.parametrize("rest", [None, Reply(error=TimeoutError())], ids=["both answer", "REST is silent"])
async def test_source_right_after_the_remote(
    hass: HomeAssistant, standby: Watched, tv: FakeTv, rest: Reply | None
) -> None:
    """A TV that somebody has just turned on takes the input at once, before any poll."""
    tv.rest_reply = rest
    tv.switch(on=True)
    await standby.act("media_player", "select_source", source="HDMI 2")
    assert player(hass).state == "on"
    assert player(hass).attributes["source"] == "HDMI 2"
    assert tv.states["inputSource"] == "HDMI2"
    assert standby.count("powerControl", power="powerOn") == 0
    await standby.act("media_player", "volume_set", volume_level=0.2)
    await standby.clock.advance(40)
    assert player(hass).state == "on"
    assert player(hass).attributes["volume_level"] == 0.2


async def test_source_that_is_never_taken(standby: Watched, tv: FakeTv) -> None:
    """After three times the user is told."""
    started = standby.clock.now
    selecting = standby.start_action("media_player", "select_source", source="HDMI 2")
    while not selecting.done():
        await standby.clock.advance(0.5)
        tv.states["inputSource"] = "HDMI1"
    with pytest.raises(HomeAssistantError) as caught:
        await selecting
    assert caught.value.translation_key == "input_not_selected"
    assert standby.count("inputSourceControl") == 3
    assert standby.clock.now - started < 15


async def test_source_chosen_by_hand_meanwhile(hass: HomeAssistant, standby: Watched, tv: FakeTv) -> None:
    """What somebody chooses with the TV's own remote is left alone, before and after ours arrived."""
    selecting = standby.start_action("media_player", "select_source", source="HDMI 2")
    await standby.clock.advance(2)
    tv.states["inputSource"] = "HDMI3"
    with pytest.raises(HomeAssistantError) as caught:
        await standby.clock.run(selecting)
    assert caught.value.translation_key == "input_not_selected"
    assert player(hass).attributes["source"] == "HDMI 3"

    await standby.act("media_player", "turn_off")
    await standby.act("media_player", "select_source", source="HDMI 2")
    tv.states["inputSource"] = "HDMI3"
    await standby.clock.advance(30)
    assert player(hass).attributes["source"] == "HDMI 3"
    assert standby.count("inputSourceControl") == 2


async def test_source_chosen_by_hand_behind_refused_reads(standby: Watched, tv: FakeTv) -> None:
    """States from before the refusals are no reason to send the input again."""
    selecting = standby.start_action("media_player", "select_source", source="HDMI 2")
    await standby.clock.advance(1.9)
    tv.script["getTVStates"] = [FAILED, FAILED]
    tv.states["inputSource"] = "HDMI3"
    with pytest.raises(HomeAssistantError) as caught:
        await standby.clock.run(selecting)
    assert caught.value.translation_key == "input_not_selected"
    assert standby.count("inputSourceControl") == 1
    assert tv.states["inputSource"] == "HDMI3"


async def test_source_that_arrived_and_was_changed_back(standby: Watched, tv: FakeTv) -> None:
    """Whoever goes back to the earlier input has seen ours, and wants the other."""
    selecting = standby.start_action("media_player", "select_source", source="HDMI 2")
    # The read that confirms the command sees ours.
    await standby.clock.advance(2.8)
    assert standby.state().input_source == "HDMI2"
    tv.states["inputSource"] = "HDMI1"
    await standby.clock.run(selecting)
    assert standby.count("inputSourceControl") == 1
    assert tv.states["inputSource"] == "HDMI1"


@pytest.mark.parametrize("reply", [Reply(delay=1000), Reply(error=refused())])
async def test_source_that_got_no_answer(standby: Watched, tv: FakeTv, reply: Reply) -> None:
    """The first request can get lost while the TV starts, and is what the others are for."""
    tv.script["inputSourceControl"] = [reply]
    await standby.act("media_player", "select_source", source="HDMI 2")
    assert tv.states["inputSource"] == "HDMI2"
    assert standby.count("inputSourceControl") == 2


async def test_source_of_a_tv_that_gave_no_states(standby: Watched, tv: FakeTv) -> None:
    """The first input it reports is then the one from before."""
    tv.script["powerOn"] = [Reply(delay=1000)]
    selecting = standby.start_action("media_player", "select_source", source="HDMI 2")
    await standby.clock.advance(6)
    tv.ip_reply = Reply(error=refused())
    tv.switch(on=True)
    while standby.state().power is not TvPower.ON:
        await standby.clock.advance(1)
    tv.ip_reply = None
    await standby.clock.run(selecting)
    assert tv.states["inputSource"] == "HDMI2"


async def test_source_with_nothing_connected(standby: Watched, tv: FakeTv) -> None:
    """A refusal ends it at once."""
    tv.script["inputSourceControl"] = [FAILED]
    await fails(standby, "select_source", "refused", source="HDMI 4")
    assert standby.count("inputSourceControl") == 1


async def test_source_while_turning_off(standby: Watched, tv: FakeTv) -> None:
    """The TV is turned on again once it is off, as `turn_on` does."""
    await standby.act("media_player", "turn_on")
    tv.turns_off_after = 2
    turning_off = standby.start_action("media_player", "turn_off")
    await standby.clock.advance(0.5)
    await standby.act("media_player", "select_source", source="HDMI 2")
    assert turning_off.done()
    assert tv.power == "powerOn"
    assert tv.states["inputSource"] == "HDMI2"


async def test_source_refused_while_starting_changes_nothing(standby: Watched, tv: FakeTv) -> None:
    """The action that turns the TV on still sees to its own input."""
    tv.turns_on_after = 3
    selecting = standby.start_action("media_player", "select_source", source="HDMI 2")
    await standby.clock.advance(1)
    await fails(standby, "select_source", "tv_is_starting", source="HDMI 3")
    tv.script["inputSourceControl"] = [Reply(error=refused())]
    await standby.clock.run(selecting)
    assert tv.states["inputSource"] == "HDMI2"


async def test_unload_while_the_source_settles(standby: Watched, tv: FakeTv) -> None:
    """Whoever waits is told why, and nothing is sent any more."""
    selecting = standby.start_action("media_player", "select_source", source="HDMI 2")
    await standby.clock.advance(1.9)
    tv.states["inputSource"] = "HDMI1"
    assert await standby.clock.run(standby.hass.config_entries.async_unload(standby.entry.entry_id))
    asked = len(tv.calls)
    with pytest.raises(HomeAssistantError) as caught:
        await standby.clock.run(selecting)
    assert caught.value.translation_key == "interrupted"
    assert len(tv.calls) == asked


async def test_source_chosen_again_meanwhile(standby: Watched, tv: FakeTv) -> None:
    """The last action counts."""
    first = standby.start_action("media_player", "select_source", source="HDMI 2")
    await standby.clock.advance(2)
    await standby.act("media_player", "select_source", source="HDMI 4")
    await standby.clock.run(first)
    await standby.clock.advance(30)
    assert tv.states["inputSource"] == "HDMI4"
    assert standby.count("inputSourceControl") == 2


async def test_turned_off_while_the_source_settles(standby: Watched, tv: FakeTv) -> None:
    """A TV that somebody turns off is not sent the input again."""
    selecting = standby.start_action("media_player", "select_source", source="HDMI 2")
    await standby.clock.advance(2)
    tv.states["inputSource"] = "HDMI1"
    tv.switch(on=False)
    with pytest.raises(ServiceValidationError) as caught:
        await standby.clock.run(selecting)
    assert caught.value.translation_key == "tv_is_off"
    assert standby.count("inputSourceControl") == 1


async def test_source_with_the_power_read_lost(standby: Watched, tv: FakeTv) -> None:
    """The input is not sent again to a TV that may have been turned off."""
    selecting = standby.start_action("media_player", "select_source", source="HDMI 2")
    await standby.clock.advance(1.9)
    assert standby.count("inputSourceControl") == 1
    tv.states["inputSource"] = "HDMI1"
    tv.switch(on=False)
    tv.script["powerControl"] = [Reply(error=TimeoutError())]
    with pytest.raises(ServiceValidationError) as caught:
        await standby.clock.run(selecting)
    assert caught.value.translation_key == "tv_is_off"
    assert standby.count("inputSourceControl") == 1


async def test_firmware_is_kept_up_to_date(
    hass: HomeAssistant, running: Watched, tv: FakeTv, device_registry: dr.DeviceRegistry
) -> None:
    """An update of the TV shows on its device once the TV is on again; a failed read changes nothing."""

    def version() -> str | None:
        (device,) = dr.async_entries_for_config_entry(device_registry, running.entry.entry_id)
        return device.sw_version

    tv.firmware = "T-FAKE-0002.0"
    await running.clock.advance(60)
    assert running.count("getDeviceInformation") == 1
    assert version() == "T-FAKE-0001.0"

    for script, expected in (([FAILED], "T-FAKE-0001.0"), ([], "T-FAKE-0002.0")):
        await running.act("media_player", "turn_off")
        tv.script["getDeviceInformation"] = list(script)
        await running.act("media_player", "turn_on")
        await running.poll()
        assert version() == expected
    assert running.entry.data[CONF_FIRMWARE] == "T-FAKE-0002.0"
