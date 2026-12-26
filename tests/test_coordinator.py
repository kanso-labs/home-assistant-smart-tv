"""Reading the TV's state, and what commands do to it."""

import asyncio

import pytest
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError

from custom_components.smart_tv.failures import key_for
from custom_components.smart_tv.power import TvPower
from custom_components.smart_tv.samsung.errors import (
    CommandError,
    InvalidParamsError,
    NotSupportedError,
    SmartTvError,
    TokenRejectedError,
    TvCertificateError,
    TvConnectionError,
    TvResponseError,
)
from tests.fakes.fake_tv import FAILED, METHOD_NOT_FOUND, FakeTv, Reply, device_answer, refused
from tests.watched import Watched


@pytest.fixture(name="running")
async def running_fixture(watched: Watched) -> Watched:
    """A TV that was on when Home Assistant started."""
    await watched.start()
    return watched


def error_key(watched: Watched) -> str | None:
    """Why the last poll failed."""
    assert not watched.coordinator.last_update_success
    error = watched.coordinator.last_exception
    assert isinstance(error, HomeAssistantError)
    return error.translation_key


async def test_states(running: Watched, tv: FakeTv) -> None:
    """A poll reads everything in one call, and tells only of changes."""
    state = running.state()
    assert (state.is_on, state.volume, state.muted, state.input_source) == (True, 10, False, "HDMI1")
    assert (state.picture_mode, state.sound_mode, state.sound_output) == ("FilmmakerMode", "Standard", "internal")
    assert state.ip_control is True
    await running.clock.advance(60)
    assert running.seen == []
    tv.states["volume"] = 12
    await running.poll()
    assert running.state().volume == 12
    assert len(running.seen) == 1
    assert running.state().read_at is not None


async def test_standby_reads_nothing_else(watched: Watched, tv: FakeTv) -> None:
    """In standby there are no values, though the TV would give some; IP Control is checked once a minute."""
    tv.switch(on=False)
    await watched.start()
    assert watched.state().volume is None
    assert watched.state().ip_control is True
    await watched.clock.advance(600)
    assert watched.count("getTVStates") == 0
    assert 10 <= watched.count("powerControl") <= 11
    tv.ip_reply = Reply(error=refused())
    await watched.clock.advance(75)
    assert watched.state().ip_control is False
    assert watched.power() is TvPower.STANDBY


async def test_refusals(running: Watched, tv: FakeTv) -> None:
    """Four refused reads change nothing, a fifth is a fault, and a good one ends it."""
    tv.script["getTVStates"] = [FAILED, METHOD_NOT_FOUND, FAILED, FAILED]
    for _ in range(5):
        await running.poll()
    assert running.seen == []
    tv.script["getTVStates"] = [FAILED] * 5
    for _ in range(5):
        assert running.coordinator.last_update_success
        await running.poll()
    assert error_key(running) == "refused"
    await running.poll()
    assert running.coordinator.last_update_success


async def test_refusals_end_with_standby(running: Watched, tv: FakeTv) -> None:
    """What the TV refused before it was turned off does not count once it is on again."""
    tv.script["getTVStates"] = [FAILED] * 4
    for _ in range(4):
        await running.poll()
    tv.switch(on=False)
    await running.poll()
    assert running.power() is TvPower.STANDBY
    tv.switch(on=True)
    tv.script["getTVStates"] = [FAILED]
    await running.poll()
    assert running.power() is TvPower.ON
    assert running.coordinator.last_update_success


async def test_no_answer_keeps_the_values(running: Watched, tv: FakeTv) -> None:
    """IP Control that goes away while the TV is on is only shown as that."""
    tv.ip_reply = Reply(error=refused())
    await running.clock.advance(60)
    assert running.state().volume == 10
    assert running.state().ip_control is False
    assert running.coordinator.last_update_success


async def test_malformed_answer(running: Watched, tv: FakeTv) -> None:
    """An answer that makes no sense is a fault."""
    tv.script["getTVStates"] = [Reply(b"<html>")]
    await running.poll()
    assert error_key(running) == "strange_answer"
    await running.poll()
    assert running.coordinator.last_update_success


@pytest.mark.parametrize("on", [True, False])
async def test_token_rejected(watched: Watched, tv: FakeTv, on: bool) -> None:
    """A rejected token is a fault that lasts, on or in standby."""
    tv.switch(on=on)
    await watched.start()
    tv.tokens.clear()
    await watched.clock.advance(70)
    assert error_key(watched) == "token_rejected"
    asked = len(tv.calls)
    await watched.clock.advance(120)
    assert error_key(watched) == "token_rejected"
    assert len(tv.calls) == asked


async def test_certificate_changed(running: Watched, tv: FakeTv) -> None:
    """So is another certificate, and nothing is sent to it."""
    tv.fingerprint = bytes(32)
    asked = len(tv.calls)
    await running.poll()
    assert error_key(running) == "certificate_changed"
    assert len(tv.calls) == asked


async def test_another_tv(running: Watched, tv: FakeTv) -> None:
    """Another TV at the address is not taken for this one, and never sees the token."""
    ours = tv.device
    tv.device = device_answer(duid="uuid:other")
    asked = len(tv.calls)
    for _ in range(3):
        await running.poll()
    assert error_key(running) == "another_tv"
    assert len(tv.calls) == asked
    tv.device = ours
    await running.poll()
    assert running.coordinator.last_update_success


async def test_another_tv_stops_answering(running: Watched, tv: FakeTv) -> None:
    """It stays another one, and is sent nothing, until our TV says its own ID there."""
    ours = tv.device
    tv.device = device_answer(duid="uuid:other")
    await running.poll()
    assert error_key(running) == "another_tv"
    asked = len(tv.calls)
    tv.rest_reply = Reply(error=refused())
    for _ in range(3):
        await running.poll()
    assert error_key(running) == "another_tv"
    for command in (running.coordinator.async_turn_on, running.coordinator.async_turn_off):
        with pytest.raises(HomeAssistantError) as caught:
            await running.clock.run(command())
        assert caught.value.translation_key == "another_tv"
    assert len(tv.calls) == asked
    tv.rest_reply = None
    tv.device = ours
    await running.poll()
    assert running.coordinator.last_update_success
    assert running.state().is_on is True


async def test_rest_makes_no_sense_later(running: Watched, tv: FakeTv) -> None:
    """Once the TV is known, IP Control answers for a REST that is out of order."""
    tv.rest_reply = Reply(b"<html>", 500)
    await running.clock.advance(60)
    assert running.seen == []
    assert running.coordinator.last_update_success


# Commands.


async def test_command_shows_at_once(running: Watched, tv: FakeTv) -> None:
    """The new value is shown before the TV has it, and one read confirms it."""
    sending = asyncio.ensure_future(running.coordinator.async_set_volume(25))
    await asyncio.sleep(0)
    assert running.state().volume == 25
    assert tv.states["volume"] == 10
    await running.clock.run(sending)
    reads = running.count("getTVStates")
    await running.clock.advance(6)
    assert running.count("getTVStates") == reads + 1
    assert [state.volume for _, state in running.seen] == [25]


async def test_burst(running: Watched, tv: FakeTv) -> None:
    """A slider being dragged causes one read, and the number never jumps back."""
    reads = running.count("getTVStates")
    for level in range(11, 21):
        await running.clock.run(running.coordinator.async_set_volume(level))
        await running.clock.advance(0.2)
    await running.clock.advance(3)
    assert running.count("getTVStates") == reads + 1
    assert [state.volume for _, state in running.seen] == list(range(11, 21))


async def test_value_that_is_not_taken(running: Watched, tv: FakeTv) -> None:
    """A value that the TV accepts and does not report is given up after five seconds."""
    tv.script["muteControl"] = [Reply.json({"id": str(100), "result": {}})]
    tv.script["getTVStates"] = [FAILED]
    running.entry.runtime_data.ip_control._next_id = 100
    await running.clock.run(running.coordinator.async_set_mute(muted=True))
    await running.clock.advance(4.5)
    assert running.state().muted is True
    await running.clock.advance(1)
    assert running.state().muted is False


async def test_second_read_confirms(running: Watched, tv: FakeTv) -> None:
    """A read that is refused right after a change of input is made again."""
    tv.script["getTVStates"] = [FAILED]
    reads = running.count("getTVStates")
    await running.clock.run(running.coordinator.async_select_input("HDMI2"))
    await running.clock.advance(6)
    assert running.count("getTVStates") == reads + 2
    assert running.state().input_source == "HDMI2"


async def test_refused_command(running: Watched, tv: FakeTv) -> None:
    """A refused command is an error, and the old value comes back; the next one is sent."""
    tv.script["directVolumeControl"] = [FAILED]
    with pytest.raises(HomeAssistantError) as caught:
        await running.clock.run(running.coordinator.async_set_volume(30))
    assert caught.value.translation_key == "refused"
    assert running.state().volume == 10
    await running.clock.run(running.coordinator.async_set_volume(30))
    assert running.state().volume == 30


async def test_earlier_failure_leaves_the_later_value(running: Watched, tv: FakeTv) -> None:
    """The first of two failing does not take the second one's value away."""
    tv.script["directVolumeControl"] = [FAILED]
    first, second = (asyncio.ensure_future(running.coordinator.async_set_volume(level)) for level in (20, 30))
    await running.clock.settle()
    with pytest.raises(HomeAssistantError):
        await running.clock.run(first)
    assert running.state().volume == 30
    await running.clock.run(second)


async def test_volume_step(running: Watched, tv: FakeTv) -> None:
    """What a step does is read, not guessed."""
    await running.clock.run(running.coordinator.async_step_volume(up=True))
    assert running.state().volume == 10
    await running.clock.advance(2)
    assert running.state().volume == 11


async def test_commands_do_not_stop_the_poll(running: Watched, tv: FakeTv) -> None:
    """Half a minute of commands, one after another, and the poll still runs."""
    for number in range(60):
        await running.clock.run(running.coordinator.async_set_mute(muted=bool(number % 2)))
        await running.clock.advance(0.4)
        tv.states["pictureMode"] = "Movie"
    assert running.state().picture_mode == "Movie"


async def test_command_when_off(watched: Watched, tv: FakeTv) -> None:
    """A TV that is off is sent nothing."""
    tv.switch(on=False)
    await watched.start()
    with pytest.raises(ServiceValidationError) as caught:
        await watched.coordinator.async_set_volume(5)
    assert caught.value.translation_key == "tv_is_off"
    assert watched.count("directVolumeControl") == 0


async def test_turned_off_before_the_confirmation(running: Watched, tv: FakeTv) -> None:
    """There is nothing to confirm on a TV that is off."""
    await running.clock.run(running.coordinator.async_set_volume(5))
    await running.clock.run(running.coordinator.async_turn_off())
    reads = running.count("getTVStates")
    await running.clock.advance(5)
    assert running.count("getTVStates") == reads
    assert running.state().volume is None


@pytest.mark.parametrize(
    ("error", "key"),
    [
        (TokenRejectedError("x", -32010), "token_rejected"),
        (TvCertificateError(b""), "certificate_changed"),
        (InvalidParamsError("x", -32602), "value_not_accepted"),
        (NotSupportedError("x", -32001), "not_supported"),
        (CommandError("x", 1), "refused"),
        (TvConnectionError("x", sent=False), "no_connection"),
        (TvConnectionError("x", sent=True), "no_answer"),
        (TvResponseError("x"), "strange_answer"),
    ],
)
def test_error_words(error: SmartTvError, key: str) -> None:
    """Every kind of error has words of its own."""
    assert key_for(error) == key
