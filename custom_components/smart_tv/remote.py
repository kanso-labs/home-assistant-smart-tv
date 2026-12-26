"""The TV's remote control, as far as IP Control can press its keys."""

import asyncio
from collections.abc import Iterable
from itertools import chain, repeat
from typing import Any

from homeassistant.components.remote import (
    ATTR_DELAY_SECS,
    ATTR_HOLD_SECS,
    ATTR_NUM_REPEATS,
    DEFAULT_DELAY_SECS,
    DEFAULT_NUM_REPEATS,
    RemoteEntity,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import TvStateCoordinator
from .entity import SmartTvEntity
from .failures import not_valid
from .runtime import SmartTvConfigEntry

# No limit, for the same reason as the media player's. Keys keep their order by a
# lock of their own.
PARALLEL_UPDATES = 0

# What Home Assistant's own form for the action offers. Another action waits until the
# keys of this one are through.
MOST_REPEATS = 255
LONGEST_DELAY = 60

# The names that Home Assistant's users know, and the TV's own for `remoteKeyControl`,
# which are accepted too. Pressed on a Q70C: the four arrows, exit, home, menu and
# return (V9 in docs/protocol.md). The others are a hypothesis, listed there
# with their source.
KEYS = {
    "KEY_0": "number0",
    "KEY_1": "number1",
    "KEY_2": "number2",
    "KEY_3": "number3",
    "KEY_4": "number4",
    "KEY_5": "number5",
    "KEY_6": "number6",
    "KEY_7": "number7",
    "KEY_8": "number8",
    "KEY_9": "number9",
    "KEY_CAPTION": "caption",
    "KEY_CHDOWN": "channelDn",
    "KEY_CHUP": "channelUp",
    # The blue button.
    "KEY_CYAN": "blue",
    "KEY_DOWN": "cursorDn",
    "KEY_ENTER": "enter",
    "KEY_EXIT": "exit",
    "KEY_FF": "fastforward",
    "KEY_GREEN": "green",
    "KEY_HOME": "firstScreen",
    "KEY_LEFT": "cursorLeft",
    "KEY_MENU": "menu",
    "KEY_MINUS": "dash",
    "KEY_PAUSE": "pause",
    "KEY_PLAY": "play",
    "KEY_POWER": "power",
    "KEY_RED": "red",
    "KEY_RETURN": "return",
    "KEY_REWIND": "rewind",
    "KEY_RIGHT": "cursorRight",
    "KEY_STOP": "stop",
    "KEY_UP": "cursorUp",
    "KEY_VOLDOWN": "volumeDn",
    "KEY_VOLUP": "volumeUp",
    "KEY_YELLOW": "yellow",
}


async def async_setup_entry(
    hass: HomeAssistant, entry: SmartTvConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    """Add the remote of a TV."""
    async_add_entities([SmartTvRemote(entry.runtime_data.coordinator)])


class SmartTvRemote(SmartTvEntity, RemoteEntity):
    """The remote, on while the TV is. It has the device's name."""

    _attr_name = None

    def __init__(self, coordinator: TvStateCoordinator) -> None:
        """Press no key yet."""
        super().__init__(coordinator, "remote")
        self._pressing = asyncio.Lock()

    @property
    def is_on(self) -> bool | None:
        """Whether the TV is on."""
        return self.coordinator.data.is_on

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Turn the TV on."""
        await self.coordinator.async_turn_on()

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Turn the TV off."""
        await self.coordinator.async_turn_off()

    async def async_send_command(self, command: Iterable[str], **kwargs: Any) -> None:
        """Press keys, one after another; nothing at all if one of them does not exist."""
        if kwargs.get(ATTR_HOLD_SECS):
            raise not_valid("hold_not_possible")
        repeats = kwargs.get(ATTR_NUM_REPEATS, DEFAULT_NUM_REPEATS)
        if repeats > MOST_REPEATS:
            raise not_valid("too_many_repeats", most=str(MOST_REPEATS))
        delay = kwargs.get(ATTR_DELAY_SECS, DEFAULT_DELAY_SECS)
        if not 0 <= delay <= LONGEST_DELAY:
            raise not_valid("delay_not_possible", most=str(LONGEST_DELAY))
        keys = [_key(name) for name in command]
        async with self._pressing:
            for index, key in enumerate(chain.from_iterable(repeat(keys, repeats))):
                if index:
                    await self.coordinator.async_pause(delay)
                await self.coordinator.async_press_key(key)


def _key(name: str) -> str:
    """The TV's own name for a key, given by either name."""
    if name in KEYS:
        return KEYS[name]
    if name in KEYS.values():
        return name
    raise not_valid("unknown_key", key=name, keys=", ".join(KEYS))
