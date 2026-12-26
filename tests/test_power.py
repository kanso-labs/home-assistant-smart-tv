"""The power state, and turning the TV on and off."""

import asyncio
from collections.abc import Awaitable
from typing import Any

import pytest
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError

from custom_components.smart_tv.power import TvPower
from custom_components.smart_tv.samsung.errors import TvRefusedError
from custom_components.smart_tv.samsung.ip_control import IpControlClient, PowerOnAnswer
from tests.fakes.fake_tv import FAILED, METHOD_NOT_FOUND, UNAUTHORIZED, FakeTv, Reply, device_answer, refused
from tests.watched import Watched

ON = {"power": "powerOn"}
OFF = {"power": "powerOff"}
SILENT = Reply(delay=1000)


@pytest.fixture(name="standby")
async def standby_fixture(watched: Watched, tv: FakeTv) -> Watched:
    """A TV that was in standby when Home Assistant started."""
    tv.switch(on=False)
    await watched.start()
    assert watched.power() is TvPower.STANDBY
    return watched


@pytest.fixture(name="running")
async def running_fixture(watched: Watched) -> Watched:
    """A TV that was on when Home Assistant started."""
    await watched.start()
    assert watched.power() is TvPower.ON
    return watched


async def fails(watched: Watched, work: Awaitable[None], key: str) -> None:
    """Check that a command fails, and why."""
    with pytest.raises(HomeAssistantError) as caught:
        await watched.clock.run(work)
    assert caught.value.translation_key == key


# Looking.


async def test_followed_on_and_off(running: Watched, tv: FakeTv) -> None:
    """A change made with the TV's own remote is followed within a poll and a second."""
    tv.switch(on=False)
    await running.clock.advance(12)
    assert running.power() is TvPower.STANDBY
    tv.switch(on=True)
    await running.clock.advance(12)
    assert running.power() is TvPower.ON
    assert running.shown() == [False, True]


async def test_false_on_is_not_published(standby: Watched, tv: FakeTv) -> None:
    """A TV that wakes for a moment, or whose REST is wrong, stays off."""
    tv.device = device_answer(PowerState="on")
    await standby.clock.advance(60)
    assert standby.shown() == []
    assert standby.power() is TvPower.STANDBY

    tv.rest_script = [Reply.json(device_answer(PowerState="on"))]
    tv.device = device_answer(PowerState="standby")
    await standby.clock.advance(60)
    assert standby.shown() == []


async def test_false_off_is_not_published(running: Watched, tv: FakeTv) -> None:
    """REST alone does not turn a TV off."""
    tv.device = device_answer(PowerState="standby")
    await running.clock.advance(60)
    assert running.shown() == []


async def test_ip_control_answers_for_rest(watched: Watched, tv: FakeTv) -> None:
    """A model whose REST does not report the power state is asked over IP Control."""
    tv.device = device_answer(PowerState=None)
    await watched.start()
    assert watched.power() is TvPower.ON
    tv.power = "powerOff"
    await watched.clock.advance(12)
    assert watched.power() is TvPower.STANDBY
    tv.power = "powerOn"
    await watched.clock.advance(12)
    assert watched.power() is TvPower.ON


async def test_unreachable(running: Watched, tv: FakeTv, caplog: pytest.LogCaptureFixture) -> None:
    """One missed poll says nothing, two say that the TV is gone; each way is logged once."""
    caplog.set_level("INFO", "custom_components.smart_tv")
    tv.rest_reply = tv.ip_reply = Reply(error=refused())
    await running.poll()
    assert running.power() is TvPower.ON
    await running.poll()
    assert running.power() is TvPower.UNREACHABLE
    assert running.state().is_on is False
    await running.clock.advance(600)
    assert running.coordinator.last_update_success

    tv.rest_reply = tv.ip_reply = None
    await running.clock.advance(12)
    assert running.power() is TvPower.ON
    assert running.shown() == [True, False, True]
    messages = [record.message for record in caplog.records if record.name.startswith("custom_components.smart_tv")]
    assert messages == ["Fake TV does not answer", "Fake TV answers again"]


async def test_unreachable_from_the_start(watched: Watched, tv: FakeTv) -> None:
    """An unplugged TV is set up all the same, and found when it is back in standby."""
    tv.rest_reply = tv.ip_reply = Reply(error=refused())
    await watched.start()
    assert watched.power() is TvPower.UNREACHABLE
    assert watched.state().is_on is False
    tv.rest_reply = tv.ip_reply = None
    tv.switch(on=False)
    await watched.poll()
    assert watched.power() is TvPower.STANDBY


async def test_silent_tv_does_not_hold_up_setup(watched: Watched, tv: FakeTv) -> None:
    """Home Assistant warns about a setup that takes ten seconds."""
    tv.rest_reply = Reply(error=TimeoutError())
    tv.ip_reply = SILENT
    await watched.start()
    assert watched.clock.elapsed < 9


# Turning on.


async def test_turn_on(standby: Watched, tv: FakeTv) -> None:
    """The call ends once the TV is on and gives its states; `powerOn` is sent once."""
    tv.turns_on_after = 2
    await standby.clock.run(standby.coordinator.async_turn_on())
    assert standby.state().is_on
    assert standby.state().volume == 10
    assert standby.count("powerControl", **ON) == 1
    assert standby.shown() == [False, True]
    # From here on, silence is silence again.
    assert not standby.entry.runtime_data.ip_control.is_starting


async def test_turn_on_repeats(standby: Watched, tv: FakeTv) -> None:
    """A TV that answers and stays off is asked again after 3 and 10 seconds, no more."""
    tv.turns_on_after = None
    started = standby.clock.elapsed
    await fails(standby, standby.coordinator.async_turn_on(), "turn_on_failed")
    assert standby.count("powerControl", **ON) == 3
    assert standby.clock.elapsed - started == pytest.approx(91, abs=1.5)
    assert standby.power() is TvPower.STANDBY

    tv.turns_on_after = 1
    await standby.clock.run(standby.coordinator.async_turn_on())
    assert standby.power() is TvPower.ON


async def test_turn_on_refused_answer(standby: Watched, tv: FakeTv) -> None:
    """A TV that says "Failed" is asked again."""
    tv.script["powerOn"] = [FAILED]
    await standby.clock.run(standby.coordinator.async_turn_on())
    assert standby.count("powerControl", **ON) == 2
    assert standby.power() is TvPower.ON


async def test_turn_on_unanswered(standby: Watched, tv: FakeTv) -> None:
    """The Q70C can turn on without answering, and then be gone for over a minute."""
    tv.restarts_for = 72
    tv.script["getTVStates"] = [FAILED]
    turning_on = asyncio.ensure_future(standby.coordinator.async_turn_on())
    await standby.clock.advance(60)
    assert standby.power() is TvPower.TURNING_ON
    assert standby.state().is_on is False
    assert standby.coordinator.last_update_success

    # A second one is dropped, and a command is refused at once.
    await standby.coordinator.async_turn_on()
    for work in (standby.coordinator.async_set_volume(5), standby.coordinator.async_turn_off()):
        with pytest.raises(ServiceValidationError) as caught:
            await work
        assert caught.value.translation_key == "tv_is_starting"

    await standby.clock.run(turning_on)
    assert standby.power() is TvPower.ON
    assert standby.count("powerControl", **ON) == 1
    assert standby.count("directVolumeControl") == 0
    assert standby.shown() == [False, True]
    assert standby.clock.elapsed < 85


async def test_turn_on_never_heard_of_again(standby: Watched, tv: FakeTv) -> None:
    """A TV that is still gone when the window ends is unreachable, and can be asked again."""
    tv.restarts_for = 200
    await fails(standby, standby.coordinator.async_turn_on(), "turn_on_no_answer")
    assert standby.power() is TvPower.UNREACHABLE
    tv.restarts_for = None
    await standby.clock.advance(120)
    tv.switch(on=False)
    await standby.clock.advance(12)
    await standby.clock.run(standby.coordinator.async_turn_on())
    assert standby.power() is TvPower.ON


async def test_turn_on_seen_by_rest_alone(standby: Watched, tv: FakeTv) -> None:
    """A TV that REST says is on is shown as on, though IP Control never comes back."""
    tv.script["powerOn"] = [SILENT]
    turning_on = asyncio.ensure_future(standby.coordinator.async_turn_on())
    await standby.clock.advance(6)
    tv.ip_reply = Reply(error=refused())
    tv.switch(on=True)
    await standby.clock.advance(3)
    assert standby.power() is TvPower.TURNING_ON
    assert standby.state().is_on is True
    await standby.clock.run(turning_on)
    assert standby.power() is TvPower.ON
    assert standby.state().volume is None
    assert standby.state().ip_control is False


async def test_turn_on_falls_back(standby: Watched, tv: FakeTv) -> None:
    """A TV that reads on and then off again is not shown as on."""
    tv.script["getTVStates"] = [FAILED] * 3
    turning_on = asyncio.ensure_future(standby.coordinator.async_turn_on())
    await standby.clock.advance(2)
    assert standby.state().is_on is True
    tv.turns_on_after = None
    tv.switch(on=False)
    await standby.clock.advance(2)
    assert standby.state().is_on is False
    tv.switch(on=True)
    await standby.clock.run(turning_on)
    assert standby.power() is TvPower.ON


@pytest.mark.parametrize(
    ("reply", "key"),
    [
        (Reply(error=refused()), "no_connection"),
        (METHOD_NOT_FOUND, "refused"),
        (UNAUTHORIZED, "token_rejected"),
    ],
)
async def test_turn_on_cannot_be_sent(standby: Watched, tv: FakeTv, reply: Any, key: str) -> None:
    """A `powerOn` that did not arrive, or is not taken from us, fails at once."""
    if isinstance(reply, Reply):
        tv.ip_reply = reply
    else:
        tv.script["powerOn"] = [reply]
    started = standby.clock.elapsed
    await fails(standby, standby.coordinator.async_turn_on(), key)
    assert standby.clock.elapsed - started < 1
    assert standby.power() is TvPower.STANDBY


async def test_token_rejected_while_starting(standby: Watched, tv: FakeTv) -> None:
    """There is nothing to wait for once the TV rejects the token."""
    tv.turns_on_after = None
    turning_on = asyncio.ensure_future(standby.coordinator.async_turn_on())
    await standby.clock.advance(1)
    tv.tokens.clear()
    await fails(standby, asyncio.wait_for(turning_on, 5), "token_rejected")
    assert standby.power() is TvPower.STANDBY
    assert not standby.entry.runtime_data.ip_control.is_starting


async def test_repeat_that_fails(standby: Watched, tv: FakeTv, monkeypatch: pytest.MonkeyPatch) -> None:
    """A repeated `powerOn` that fails is not repeated, and does not end the wait."""
    tv.turns_on_after = None
    client = standby.entry.runtime_data.ip_control
    assert isinstance(client, IpControlClient)
    send = client.power_on
    sent: list[int] = []

    async def power_on() -> PowerOnAnswer:
        sent.append(1)
        if len(sent) > 1:
            raise TvRefusedError
        return await send()

    monkeypatch.setattr(client, "power_on", power_on)
    turning_on = asyncio.ensure_future(standby.coordinator.async_turn_on())
    await standby.clock.advance(40)
    assert len(sent) == 2
    tv.switch(on=True)
    await standby.clock.run(turning_on)
    assert standby.power() is TvPower.ON


async def test_rest_does_not_decide_at_the_end(standby: Watched, tv: FakeTv) -> None:
    """A REST that says "on" makes no success of a power-on that IP Control denies."""
    tv.turns_on_after = None
    tv.device = device_answer(PowerState="on")
    await fails(standby, standby.coordinator.async_turn_on(), "turn_on_failed")
    assert standby.power() is TvPower.STANDBY


async def test_rest_says_off_at_the_end(standby: Watched, tv: FakeTv) -> None:
    """Where IP Control never comes back, what REST says is better than nothing."""
    tv.script["powerOn"] = [SILENT]
    turning_on = asyncio.ensure_future(standby.coordinator.async_turn_on())
    await standby.clock.advance(6)
    tv.ip_reply = Reply(error=refused())
    await fails(standby, turning_on, "turn_on_failed")
    assert standby.power() is TvPower.STANDBY


async def test_turned_off_by_hand_right_after(standby: Watched, tv: FakeTv) -> None:
    """A TV that came on, and that somebody turns off at once, is not turned on again."""
    tv.script["getTVStates"] = [FAILED] * 9
    turning_on = asyncio.ensure_future(standby.coordinator.async_turn_on())
    await standby.clock.advance(1.5)
    assert standby.state().is_on is True
    tv.switch(on=False)
    await fails(standby, turning_on, "turn_on_failed")
    assert standby.count("powerControl", **ON) == 1


async def test_turned_on_by_hand_just_before(standby: Watched, tv: FakeTv) -> None:
    """The TV is asked before `powerOn` is sent, however it is shown."""
    tv.switch(on=True)
    await standby.clock.run(standby.coordinator.async_turn_on())
    assert standby.count("powerControl", **ON) == 0
    await standby.clock.advance(12)
    assert standby.power() is TvPower.ON


@pytest.mark.parametrize("on", [True, False])
async def test_another_tv_is_sent_no_command(watched: Watched, tv: FakeTv, on: bool) -> None:
    """One with the same certificate that took the address less than a poll ago."""
    tv.switch(on=on)
    await watched.start()
    tv.device = device_answer(duid="uuid:other")
    asked = len(tv.calls)
    await fails(watched, watched.coordinator.async_turn_on(), "another_tv")
    await fails(watched, watched.coordinator.async_turn_off(), "another_tv")
    assert len(tv.calls) == asked


async def test_silent_rest_delays_a_command_little(standby: Watched, tv: FakeTv) -> None:
    """A TV whose REST is silent in standby is turned on all the same, a second later."""
    tv.rest_script = [Reply(delay=1000)]
    turning_on = asyncio.ensure_future(standby.coordinator.async_turn_on())
    await standby.clock.advance(1.5)
    assert standby.count("powerControl", **ON) == 1
    await standby.clock.run(turning_on)
    assert standby.power() is TvPower.ON


async def test_turn_on_when_on(running: Watched, tv: FakeTv) -> None:
    """A TV that says it is on is left alone; one that was turned off meanwhile is turned on."""
    await running.clock.run(running.coordinator.async_turn_on())
    assert running.count("powerControl", **ON) == 0
    tv.switch(on=False)
    await running.clock.run(running.coordinator.async_turn_on())
    assert running.count("powerControl", **ON) == 1
    assert running.power() is TvPower.ON


async def test_turn_on_while_turning_off(running: Watched, tv: FakeTv) -> None:
    """It waits until the TV is off, and then turns it on."""
    tv.turns_off_after = 2
    turning_off = asyncio.ensure_future(running.coordinator.async_turn_off())
    await running.clock.advance(1)
    await running.clock.run(running.coordinator.async_turn_on())
    assert turning_off.done()
    assert running.power() is TvPower.ON
    assert running.shown() == [False, True]


async def test_lost_read_is_no_reason_to_turn_on(running: Watched, tv: FakeTv) -> None:
    """REST answers for an IP Control read that got lost: nothing is sent, and nothing shown."""
    tv.script["powerControl"] = [SILENT]
    await running.clock.run(running.coordinator.async_turn_on())
    assert running.count("powerControl", **ON) == 0
    assert running.seen == []


@pytest.mark.parametrize(
    ("rest", "lost"),
    [(None, 0), (None, 1), (Reply(error=TimeoutError()), 0), (Reply(error=refused()), 0)],
    ids=["both answer", "a lost read", "REST is silent", "REST refuses"],
)
async def test_turn_on_right_after_the_remote(standby: Watched, tv: FakeTv, rest: Reply | None, lost: int) -> None:
    """A TV that somebody has just turned on is shown as on, takes commands, and stays on."""
    tv.rest_reply = rest
    tv.switch(on=True)
    tv.script["powerControl"] = [SILENT] * lost
    await standby.clock.run(standby.coordinator.async_turn_on())
    assert standby.state().is_on is True
    assert standby.state().volume == 10
    await standby.clock.run(standby.coordinator.async_set_volume(20))
    assert standby.count("powerControl", **ON) == 0
    await standby.clock.advance(40)
    assert standby.shown() == [True]
    assert standby.state().volume == 20


async def test_turn_on_right_after_the_remote_without_states(standby: Watched, tv: FakeTv) -> None:
    """It is on all the same, and the next poll brings its states."""
    tv.switch(on=True)
    tv.script["getTVStates"] = [FAILED]
    await standby.clock.run(standby.coordinator.async_turn_on())
    assert standby.state().is_on is True
    assert standby.state().volume is None
    await standby.clock.advance(11)
    assert standby.state().volume == 10


async def test_repeat_needs_the_word_of_ip_control(standby: Watched, tv: FakeTv) -> None:
    """A TV that took `powerOn` and went silent is starting, whatever REST still says."""
    tv.turns_on_after = None
    turning_on = asyncio.ensure_future(standby.coordinator.async_turn_on())
    await standby.clock.advance(1)
    tv.ip_reply = SILENT
    await standby.clock.advance(20)
    assert standby.count("powerControl", **ON) == 1
    tv.ip_reply = None
    tv.switch(on=True)
    await standby.clock.run(turning_on)


async def test_turn_off_right_after_the_remote_with_a_lost_read(standby: Watched, tv: FakeTv) -> None:
    """REST is enough to send `powerOff` to a TV that is shown as off."""
    tv.switch(on=True)
    tv.script["powerControl"] = [SILENT]
    await standby.clock.run(standby.coordinator.async_turn_off())
    assert tv.power == "powerOff"


async def test_misses_from_before_do_not_count(standby: Watched, tv: FakeTv) -> None:
    """One poll without an answer in standby, and one after, are not two in a row."""
    gone = Reply(error=refused())
    tv.rest_reply = tv.ip_reply = gone
    await standby.poll()
    tv.rest_reply = tv.ip_reply = None
    tv.switch(on=True)
    await standby.clock.run(standby.coordinator.async_turn_on())
    tv.rest_reply = tv.ip_reply = gone
    await standby.poll()
    assert standby.power() is TvPower.ON


async def test_turn_on_a_tv_shown_as_on(running: Watched) -> None:
    """There is nothing to find out, so its states are not read for it."""
    reads = running.count("getTVStates")
    await running.clock.run(running.coordinator.async_turn_on())
    assert running.count("getTVStates") == reads


async def test_poll_does_not_undo_what_turn_on_found(standby: Watched, tv: FakeTv) -> None:
    """A poll that read "off" before somebody turned the TV on ends after the turn-on."""
    tv.rest_script = [Reply.json(tv.device)]
    tv.rest_script[0].delay = 2
    polling = asyncio.ensure_future(standby.coordinator.async_refresh())
    await standby.clock.advance(0.5)
    tv.switch(on=True)
    await standby.clock.run(standby.coordinator.async_turn_on())
    await standby.clock.run(polling)
    assert standby.shown() == [True]


async def test_turn_on_when_nothing_answers(running: Watched, tv: FakeTv) -> None:
    """Then `powerOn` is sent, in case the TV is off, but it is not shown as off for it."""
    tv.script["powerControl"] = [SILENT]
    tv.rest_script = [Reply(error=refused())] * 2
    await running.clock.run(running.coordinator.async_turn_on())
    assert running.count("powerControl", **ON) == 1
    assert set(running.shown()) == {True}


async def test_lost_read_while_starting(standby: Watched, tv: FakeTv) -> None:
    """A TV that said it is on stays so when a read is lost and REST is still behind."""
    tv.script["getTVStates"] = [FAILED] * 4
    turning_on = asyncio.ensure_future(standby.coordinator.async_turn_on())
    await standby.clock.advance(2)
    assert standby.state().is_on is True
    tv.device = device_answer(PowerState="standby")
    tv.script["powerControl"] = [SILENT]
    await standby.clock.run(turning_on)
    assert standby.shown() == [False, True]


async def test_poll_does_not_undo_a_command(running: Watched, tv: FakeTv) -> None:
    """A poll whose second look ends after a command began leaves the state to the command."""
    tv.switch(on=False)
    tv.turns_on_after = 5
    polling = asyncio.ensure_future(running.coordinator.async_refresh())
    await running.clock.advance(0.5)
    turning_on = asyncio.ensure_future(running.coordinator.async_turn_on())
    await running.clock.advance(1.5)
    assert polling.done()
    assert running.power() is TvPower.TURNING_ON
    await running.clock.run(turning_on)


async def test_poll_that_began_before_a_command(standby: Watched, tv: FakeTv) -> None:
    """Its first look says nothing about the state that the command has set since."""
    tv.turns_on_after = 5
    tv.rest_script = [Reply.json(tv.device)]
    tv.rest_script[0].delay = 2
    polling = asyncio.ensure_future(standby.coordinator.async_refresh())
    await standby.clock.advance(0.1)
    turning_on = asyncio.ensure_future(standby.coordinator.async_turn_on())
    await standby.clock.advance(2)
    assert polling.done()
    assert standby.power() is TvPower.TURNING_ON
    await standby.clock.run(turning_on)


async def test_missed_polls_from_before_a_command(standby: Watched, tv: FakeTv) -> None:
    """They do not count after it."""
    tv.rest_reply = tv.ip_reply = Reply(error=refused())
    await standby.poll()
    tv.rest_reply = tv.ip_reply = None
    await standby.clock.run(standby.coordinator.async_turn_on())
    tv.rest_reply = tv.ip_reply = Reply(error=refused())
    await standby.poll()
    assert standby.power() is TvPower.ON


async def test_two_at_once(running: Watched, tv: FakeTv) -> None:
    """Two that start on the same stale state send one command."""
    tv.power = "powerOff"
    await running.clock.run(
        asyncio.wait_for(asyncio.gather(*(running.coordinator.async_turn_on() for _ in range(2))), 30)
    )
    assert running.count("powerControl", **ON) == 1


async def test_turning_on_outlives_its_caller(standby: Watched, tv: FakeTv) -> None:
    """An automation that is stopped does not leave the TV half way."""
    tv.turns_on_after = 5
    turning_on = asyncio.ensure_future(standby.coordinator.async_turn_on())
    await standby.clock.advance(1)
    turning_on.cancel()
    await standby.clock.advance(10)
    assert standby.power() is TvPower.ON


async def test_failure_nobody_waits_for(standby: Watched, tv: FakeTv, caplog: pytest.LogCaptureFixture) -> None:
    """It is a line in the debug log, not an error of the event loop."""
    caplog.set_level("DEBUG", "custom_components.smart_tv.power")
    tv.turns_on_after = None
    turning_on = asyncio.ensure_future(standby.coordinator.async_turn_on())
    await standby.clock.advance(1)
    turning_on.cancel()
    await standby.clock.advance(100)
    assert "power on failed for Fake TV" in caplog.text


# Turning off.


async def test_turn_off(running: Watched, tv: FakeTv) -> None:
    """The TV is shown as off at once, and stays off while REST is behind."""
    tv.turns_off_after = 2.3
    await running.clock.run(running.coordinator.async_turn_off())
    assert running.power() is TvPower.STANDBY
    tv.device = device_answer(PowerState="on")
    await running.clock.advance(30)
    assert running.shown() == [False]
    assert running.count("remoteKeyControl") == 0


async def test_turn_off_twice(running: Watched, tv: FakeTv) -> None:
    """The second waits for the first."""
    tv.turns_off_after = 3
    first = asyncio.ensure_future(running.coordinator.async_turn_off())
    await running.clock.advance(1)
    await running.clock.run(running.coordinator.async_turn_off())
    assert first.done()
    assert running.count("powerControl", **OFF) == 1


async def test_two_turn_off_at_once(watched: Watched, tv: FakeTv) -> None:
    """Two that start on the same stale state send one command."""
    tv.switch(on=False)
    await watched.start()
    tv.power = "powerOn"
    await watched.clock.run(
        asyncio.wait_for(asyncio.gather(*(watched.coordinator.async_turn_off() for _ in range(2))), 30)
    )
    assert watched.count("powerControl", **OFF) == 1


async def test_turn_off_when_off(standby: Watched, tv: FakeTv) -> None:
    """A TV that says it is off is left alone; one that was turned on meanwhile is turned off."""
    await standby.clock.run(standby.coordinator.async_turn_off())
    assert standby.count("powerControl", **OFF) == 0
    tv.switch(on=True)
    await standby.clock.run(standby.coordinator.async_turn_off())
    assert standby.count("powerControl", **OFF) == 1
    assert standby.power() is TvPower.STANDBY


async def test_turn_off_fails(running: Watched, tv: FakeTv) -> None:
    """A TV that still says "on" after 20 seconds did not turn off."""
    tv.turns_off_after = None
    await fails(running, running.coordinator.async_turn_off(), "turn_off_failed")
    assert running.power() is TvPower.ON


async def test_turn_off_into_silence(running: Watched, tv: FakeTv) -> None:
    """A TV that stops answering after `powerOff` is off."""
    tv.script["powerOff"] = [SILENT]
    turning_off = asyncio.ensure_future(running.coordinator.async_turn_off())
    await running.clock.advance(1)
    tv.ip_reply = SILENT
    await running.clock.run(turning_off)
    assert running.count("powerControl", **OFF) == 1
    assert running.power() is TvPower.STANDBY


async def test_silence_counts_from_the_last_on(running: Watched, tv: FakeTv) -> None:
    """Five seconds of silence are off, and a TV that says "on" in between starts them again."""
    tv.turns_off_after = None
    turning_off = asyncio.ensure_future(running.coordinator.async_turn_off())
    await running.clock.advance(0.5)
    tv.ip_reply = Reply(error=refused())
    await running.clock.advance(3)
    tv.ip_reply = None
    await running.clock.advance(1.2)
    tv.ip_reply = Reply(error=refused())
    await running.clock.advance(3.5)
    assert running.power() is TvPower.TURNING_OFF
    await running.clock.advance(2.5)
    assert turning_off.done()
    assert running.power() is TvPower.STANDBY


@pytest.mark.parametrize(
    ("reply", "key"), [(Reply(error=refused()), "no_connection"), (Reply.json({"error": FAILED}), "refused")]
)
async def test_turn_off_refused(running: Watched, tv: FakeTv, reply: Reply, key: str) -> None:
    """A `powerOff` that was not taken fails at once, and the TV is still on."""
    tv.ip_reply = reply
    await fails(running, running.coordinator.async_turn_off(), key)
    assert running.power() is TvPower.ON


async def test_unload_while_turning_on(standby: Watched, tv: FakeTv) -> None:
    """Unloading ends the wait, tells whoever waits, and leaves nothing behind."""
    tv.turns_on_after = None
    coordinator = standby.coordinator
    turning_on = asyncio.ensure_future(coordinator.async_turn_on())
    await standby.clock.advance(5)
    assert await standby.clock.run(standby.hass.config_entries.async_unload(standby.entry.entry_id))
    await fails(standby, asyncio.wait_for(turning_on, 1), "interrupted")
    assert coordinator.power.state is TvPower.UNKNOWN
    assert not [task for task in asyncio.all_tasks() if "smart_tv" in task.get_name()]
    asked = len(tv.requests)
    await standby.clock.advance(120)
    assert len(tv.requests) == asked


async def test_close_waits_for_the_command(standby: Watched, tv: FakeTv) -> None:
    """The coordinator ends the command itself, and is closed only once it has ended."""
    tv.turns_on_after = None
    turning_on = asyncio.ensure_future(standby.coordinator.async_turn_on())
    await standby.clock.advance(5)
    await standby.coordinator.async_close()
    assert not [task for task in asyncio.all_tasks() if "power on" in task.get_name()]
    await fails(standby, turning_on, "interrupted")


async def test_close_ends_the_confirmation(running: Watched) -> None:
    """The coordinator ends it itself too."""
    await running.clock.run(running.coordinator.async_set_volume(20))
    await running.coordinator.async_close()
    assert not [task for task in asyncio.all_tasks() if "confirmation" in task.get_name()]


async def test_unload_sends_no_waiting_power_on(running: Watched, tv: FakeTv) -> None:
    """A `turn_on` that waits for the TV to turn off is given up, not sent, by an unload."""
    tv.turns_off_after = None
    await running.clock.run(running.coordinator.async_set_volume(20))
    turning_off = asyncio.ensure_future(running.coordinator.async_turn_off())
    await running.clock.advance(0.5)
    turning_on = asyncio.ensure_future(running.coordinator.async_turn_on())
    await running.clock.advance(0.2)
    assert await running.clock.run(running.hass.config_entries.async_unload(running.entry.entry_id))
    await fails(running, turning_off, "interrupted")
    await fails(running, turning_on, "interrupted")
    await running.clock.advance(30)
    assert running.count("powerControl", **ON) == 0


async def test_unload_while_asking_who(standby: Watched, tv: FakeTv) -> None:
    """A `turn_on` that had not got to its command yet sends none."""
    tv.rest_script = [Reply(error=refused(), delay=0.5)]
    turning_on = asyncio.ensure_future(standby.coordinator.async_turn_on())
    await standby.clock.advance(0.1)
    assert await standby.clock.run(standby.hass.config_entries.async_unload(standby.entry.entry_id))
    await fails(standby, turning_on, "interrupted")
    assert standby.count("powerControl", **ON) == 0
