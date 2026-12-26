"""The sensor that tells whether IP Control answers."""

import pytest
from homeassistant.core import HomeAssistant

from tests.fakes.fake_tv import FakeTv, Reply, device_answer, refused
from tests.watched import Watched


def shown(hass: HomeAssistant) -> str:
    """The sensor's state."""
    state = hass.states.get("binary_sensor.fake_tv_ip_control")
    assert state is not None
    return state.state


async def test_port_refuses(hass: HomeAssistant, watched: Watched, tv: FakeTv) -> None:
    """Off within a poll of the port being closed, and on again after it opens."""
    await watched.start()
    assert shown(hass) == "on"
    tv.ip_reply = Reply(error=refused())
    await watched.clock.advance(11)
    assert shown(hass) == "off"
    tv.ip_reply = None
    await watched.clock.advance(11)
    assert shown(hass) == "on"


async def test_standby(hass: HomeAssistant, watched: Watched, tv: FakeTv) -> None:
    """It is followed in standby too, once a minute."""
    tv.switch(on=False)
    await watched.start()
    assert shown(hass) == "on"
    tv.ip_reply = Reply(error=refused())
    await watched.clock.advance(75)
    assert shown(hass) == "off"


@pytest.mark.parametrize("on", [True, False])
async def test_one_lost_answer(hass: HomeAssistant, watched: Watched, tv: FakeTv, on: bool) -> None:
    """A lost request is not shown, and in standby the next one comes with the next poll."""
    tv.switch(on=on)
    await watched.start()
    method = "getTVStates" if on else "powerControl"
    tv.script[method] = [Reply(error=TimeoutError(), delay=2)]
    while tv.script[method]:
        await watched.clock.advance(1)
        assert shown(hass) == "on"
    asked = len(tv.calls)
    for _ in range(14):
        await watched.clock.advance(1)
        assert shown(hass) == "on"
    assert len(tv.calls) > asked


@pytest.mark.parametrize("on", [True, False])
async def test_silence(hass: HomeAssistant, watched: Watched, tv: FakeTv, on: bool) -> None:
    """Two requests in a row without an answer are, at the poll after the first."""
    tv.switch(on=on)
    await watched.start()
    tv.ip_reply = Reply(error=TimeoutError(), delay=2)
    waited = 0
    while shown(hass) == "on":
        await watched.clock.advance(1)
        waited += 1
        # In standby: a minute, the request, one more poll, and the second request.
        assert waited <= (25 if on else 85)
    # Once more after a lost one, and it is all from the start.
    tv.ip_reply = None
    await watched.clock.advance(75)
    assert shown(hass) == "on"


@pytest.mark.parametrize("fault", ["token", "certificate", "another_tv"])
async def test_not_ours_to_use(hass: HomeAssistant, watched: Watched, tv: FakeTv, fault: str) -> None:
    """When everything else is unavailable, this says why: it is off, not unavailable."""
    await watched.start()
    if fault == "token":
        tv.tokens.clear()
    elif fault == "certificate":
        tv.fingerprint = bytes(32)
    else:
        tv.device = device_answer(duid="uuid:other")
    await watched.clock.advance(15)
    assert shown(hass) == "off"
    player = hass.states.get("media_player.fake_tv")
    assert player is not None
    assert player.state == "unavailable"
