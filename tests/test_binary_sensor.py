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
