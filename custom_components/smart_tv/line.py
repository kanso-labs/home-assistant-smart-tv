"""One conversation at a time with each TV, whoever begins it.

A TV may take one connection at a time, and another one could break off the question
that it shows while it pairs. An entry makes a new client each time that it is set up,
and a flow has clients of its own, so what they share is kept here, by the TV's ID.
"""

import asyncio

from homeassistant.core import HomeAssistant, callback
from homeassistant.util.hass_dict import HassKey

from .const import DOMAIN

_LINES: HassKey[dict[str, asyncio.Lock]] = HassKey(f"{DOMAIN}_lines")


@callback
def async_line(hass: HomeAssistant, device_id: str) -> asyncio.Lock:
    """What to hold while talking to a TV's IP Control."""
    return hass.data.setdefault(_LINES, {}).setdefault(device_id, asyncio.Lock())


async def async_is_free(line: asyncio.Lock, limit: float) -> bool:
    """Wait until nobody holds it, but no longer than this."""
    try:
        async with asyncio.timeout(limit), line:
            return True
    except TimeoutError:
        return False
