"""The remote, through Home Assistant's actions."""

import asyncio
from typing import Any

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError

from custom_components.smart_tv.remote import KEYS
from tests.fakes.fake_tv import FAILED, FakeTv
from tests.watched import Watched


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


def shown(hass: HomeAssistant) -> str:
    """The remote's state."""
    state = hass.states.get("remote.fake_tv")
    assert state is not None
    return state.state


def pressed(tv: FakeTv) -> list[str]:
    """The keys that reached the TV, in order."""
    return [params["remoteKey"] for method, params in tv.calls if method == "remoteKeyControl"]


async def fails(watched: Watched, key: str, **data: Any) -> HomeAssistantError:
    """Check that sending keys fails, and why."""
    with pytest.raises(HomeAssistantError) as caught:
        await watched.act("remote", "send_command", **data)
    assert caught.value.translation_key == key
    return caught.value


async def test_on_and_off(hass: HomeAssistant, standby: Watched) -> None:
    """The same two commands as the media player's, and never a power key."""
    assert shown(hass) == "off"
    await standby.act("remote", "turn_on")
    assert shown(hass) == "on"
    await standby.act("remote", "turn_off")
    assert shown(hass) == "off"
    assert standby.count("powerControl", power="powerOn") == 1
    assert standby.count("powerControl", power="powerOff") == 1
    assert standby.count("remoteKeyControl") == 0


async def test_both_names(running: Watched, tv: FakeTv) -> None:
    """Keys are known by Home Assistant's names and by the TV's own."""
    await running.act("remote", "send_command", command=["KEY_HOME", "firstScreen", "KEY_ENTER"])
    assert pressed(tv) == ["firstScreen", "firstScreen", "enter"]
    assert len(set(KEYS.values())) == len(KEYS)


async def test_repeats_and_delay(running: Watched, tv: FakeTv) -> None:
    """The whole list is repeated, with the delay between any two keys and none after the last."""
    started = running.clock.now
    await running.act("remote", "send_command", command=["KEY_DOWN", "KEY_RIGHT"], num_repeats=2, delay_secs=1.5)
    assert pressed(tv) == ["cursorDn", "cursorRight"] * 2
    assert running.clock.now - started == pytest.approx(3 * 1.5 + 4 * tv.latency, abs=0.01)

    started = running.clock.now
    await running.act("remote", "send_command", command=["KEY_UP", "KEY_UP"])
    assert running.clock.now - started == pytest.approx(0.4 + 2 * tv.latency, abs=0.01)


async def test_unknown_key(running: Watched, tv: FakeTv) -> None:
    """The error lists the keys there are, and the keys before it are not pressed either."""
    error = await fails(running, "unknown_key", command=["KEY_UP", "KEY_AMBIENT"])
    assert isinstance(error, ServiceValidationError)
    assert error.translation_placeholders == {"key": "KEY_AMBIENT", "keys": ", ".join(KEYS)}
    assert "KEY_ENTER" in str(error)
    assert pressed(tv) == []


async def test_holding(running: Watched, tv: FakeTv) -> None:
    """IP Control only presses: a hold is refused, not shortened."""
    await fails(running, "hold_not_possible", command=["KEY_UP"], hold_secs=2)
    assert pressed(tv) == []


async def test_refused_key(running: Watched, tv: FakeTv) -> None:
    """The rest is not sent after a key that the TV refused."""
    tv.script["remoteKeyControl"] = [FAILED]
    await fails(running, "refused", command=["KEY_UP", "KEY_ENTER"])
    assert pressed(tv) == ["cursorUp"]


async def test_off(standby: Watched, tv: FakeTv) -> None:
    """A TV that is off is sent nothing; one that is starting neither."""
    await fails(standby, "tv_is_off", command=["KEY_POWER"])
    tv.turns_on_after = 5
    turning_on = standby.start_action("remote", "turn_on")
    await standby.clock.advance(1)
    await fails(standby, "tv_is_starting", command=["KEY_HOME"])
    assert pressed(tv) == []
    await standby.clock.run(turning_on)


async def test_two_sequences_do_not_mix(running: Watched, tv: FakeTv) -> None:
    """The second waits for the first."""
    await running.clock.run(
        asyncio.gather(
            running.start_action("remote", "send_command", command=["KEY_1", "KEY_2"]),
            running.start_action("remote", "send_command", command=["KEY_3", "KEY_4"]),
        )
    )
    assert pressed(tv) == ["number1", "number2", "number3", "number4"]


async def test_keys_go_first(running: Watched, tv: FakeTv) -> None:
    """The poll waits for two seconds without a key, and for ten seconds at most."""
    await running.clock.advance(9)
    reads = running.count("getTVStates")
    await running.act("remote", "send_command", command=["KEY_UP"])
    await running.clock.advance(1.8)
    assert running.count("getTVStates") == reads
    await running.clock.advance(1)
    assert running.count("getTVStates") == reads + 1

    pressing = running.start_action("remote", "send_command", command=["KEY_UP"], num_repeats=60, delay_secs=0.5)
    await running.clock.advance(30)
    assert not pressing.done()
    assert reads + 2 <= running.count("getTVStates") <= reads + 3
    await running.clock.run(pressing)
