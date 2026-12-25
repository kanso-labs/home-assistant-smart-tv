"""What is known about one TV, read every ten seconds."""

import asyncio
import logging
from collections.abc import Awaitable, Callable
from contextlib import suppress
from dataclasses import dataclass, field
from datetime import timedelta
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .const import CONF_FIRMWARE, DOMAIN
from .failures import failed, key_for, not_valid, translated_errors
from .power import PowerController, TvPower
from .samsung.errors import CommandError, SmartTvError, TvCertificateError, TvConnectionError, TvResponseError
from .samsung.ip_control import IpControlClient, Priority
from .samsung.models import TvStates
from .samsung.rest import RestClient

_LOGGER = logging.getLogger(__name__)

INTERVAL = timedelta(seconds=10)

# The TV refuses a read now and then, while it changes its input for example. Only
# this many in a row are a fault.
REFUSALS = 5

# How often to see whether IP Control answers while the TV is in standby.
IP_CONTROL_CHECK = 60.0

# After the last command of a burst, the TV is read after this long, and again when
# it does not report the new value yet. After the last wait, what it reports counts.
CONFIRMATIONS = (1.0, 2.0)
PENDING = 5.0

# A TV that was just turned on can drop an input that was selected. So it is asked for
# this long which one it has, and told at most this many times. (A hypothesis for the
# Q70C: only the screens that it opens by itself were measured, V19 in
# docs/protocol.md.)
SETTLING = 10.0
SETTLING_STEP = 2.0
SELECTIONS = 3

# Keys go first: the poll waits until this long after the last one, so that a run of
# them does not queue behind its reads, but for no longer than one interval in all.
AFTER_KEYS = 2.0

# What a command can change.
COMMANDED = ("volume", "muted", "input_source")


@dataclass(frozen=True, slots=True)
class TvState:
    """One TV, as the entities show it. While it is off, the rest is None."""

    power: TvPower
    # None before anybody has looked.
    is_on: bool | None
    # Whether IP Control answers to our token.
    ip_control: bool | None
    volume: int | None = None
    muted: bool | None = None
    input_source: str | None = None
    picture_mode: str | None = None
    sound_mode: str | None = None
    sound_output: str | None = None
    # When the TV gave these, on the event loop's clock.
    read_at: float | None = field(default=None, compare=False)


@dataclass(eq=False, slots=True)
class _Pending:
    """A value that was sent, and that the TV has not reported yet."""

    value: Any
    until: float
    # Whether the next report replaces it, whatever that says.
    superseded: bool = False


class TvStateCoordinator(DataUpdateCoordinator[TvState]):
    """Reads one TV, and sends it commands."""

    config_entry: ConfigEntry

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, rest: RestClient, ip_control: IpControlClient) -> None:
        """Read the TV of a config entry."""
        super().__init__(
            hass, _LOGGER, config_entry=entry, name=entry.title, update_interval=INTERVAL, always_update=False
        )
        self._ip_control = ip_control
        self.power = PowerController(
            rest,
            ip_control,
            device_id=entry.unique_id,
            name=entry.title,
            spawn=lambda work, name: entry.async_create_background_task(hass, work, name),
            changed=self._power_changed,
        )
        self._states: TvStates | None = None
        self._states_at: float | None = None
        self._refusals = 0
        # The firmware is read once each time the TV is found on.
        self._firmware_due = True
        self._pending: dict[str, _Pending] = {}
        self._confirmation: asyncio.Task[None] | None = None
        self._keys_until = 0.0
        # Which selection of an input was the last.
        self._selection = object()

    async def async_close(self) -> None:
        """Stop what is under way."""
        await self.power.async_close()
        if self._confirmation is not None:
            self._confirmation.cancel()
            await asyncio.wait([self._confirmation])

    # Reading.

    async def _async_update_data(self) -> TvState:
        """Look at the TV once. A TV that is off, or silent, is not a failure."""
        await self._async_let_keys_pass()
        await self.power.async_poll()
        if self.power.stranger is not None:
            raise _update_failed(self.power.stranger)
        if self.power.state is TvPower.ON:
            try:
                await self._async_read_states()
            except TvResponseError as err:
                raise _update_failed("strange_answer") from err
            await self._async_read_firmware()
        elif (
            self.power.state is TvPower.STANDBY
            and self.hass.loop.time() - self._ip_control.asked_at >= IP_CONTROL_CHECK
        ):
            await self.power.async_check_ip_control()
        if (fault := self._ip_control.fault) is not None:
            raise _update_failed(key_for(fault))
        if self._refusals >= REFUSALS:
            raise _update_failed("refused")
        return self._current()

    async def _async_let_keys_pass(self) -> None:
        """Wait for a run of keys to end."""
        clock = self.hass.loop.time
        latest = clock() + INTERVAL.total_seconds()
        until = self._keys_until
        while until > clock():
            await asyncio.sleep(until - clock())
            until = min(self._keys_until, latest)

    async def _async_read_states(self) -> None:
        """Read the volume, the input and the modes; keep the old ones if that fails."""
        try:
            states = await self._ip_control.read_states(Priority.BACKGROUND)
        except CommandError:
            self._refusals += 1
        except TvConnectionError, TvCertificateError:
            # Nobody answered, or somebody else: the client remembers which.
            pass
        else:
            self._keep(states)

    async def _async_read_firmware(self) -> None:
        """Keep the firmware version of the device up to date."""
        if not self._firmware_due:
            return
        self._firmware_due = False
        try:
            firmware = (await self._ip_control.read_device_information(Priority.BACKGROUND)).firmware
        except SmartTvError:
            return
        if firmware is None or firmware == self.config_entry.data.get(CONF_FIRMWARE):
            return
        self.hass.config_entries.async_update_entry(
            self.config_entry, data={**self.config_entry.data, CONF_FIRMWARE: firmware}
        )
        devices = dr.async_get(self.hass)
        for device in dr.async_entries_for_config_entry(devices, self.config_entry.entry_id):
            devices.async_update_device(device.id, sw_version=firmware)

    @property
    def ip_control_answers(self) -> bool | None:
        """Whether IP Control answers to our token; None before it was asked.

        Another TV at the address is not asked, and does not count.
        """
        return False if self.power.stranger is not None else self._ip_control.answers

    def _keep(self, states: TvStates) -> None:
        self._refusals = 0
        self._states = states
        self._states_at = self.hass.loop.time()
        for name in COMMANDED:
            pending = self._pending.get(name)
            if pending is not None and (pending.superseded or getattr(states, name) == pending.value):
                del self._pending[name]

    def _current(self) -> TvState:
        """Put together what is known."""
        power = self.power
        if power.state is not TvPower.ON:
            self._states = None
            self._states_at = None
            self._refusals = 0
            self._firmware_due = True
            self._pending.clear()
        now = self.hass.loop.time()
        self._pending = {name: pending for name, pending in self._pending.items() if now < pending.until}
        known: dict[str, Any] = {}
        if (states := self._states) is not None:
            known = {
                "volume": states.volume,
                "muted": states.muted,
                "input_source": states.input_source,
                "picture_mode": states.picture_mode,
                "sound_mode": states.sound_mode,
                "sound_output": states.sound_output,
                "read_at": self._states_at,
            }
        known |= {name: pending.value for name, pending in self._pending.items()}
        return TvState(power=power.state, is_on=power.is_on, ip_control=self.ip_control_answers, **known)

    @callback
    def _publish(self) -> None:
        """Tell the entities, without touching the timer of the next poll.

        `async_set_updated_data` would start the interval again, so commands that
        keep coming would put the poll off for ever.
        """
        state = self._current()
        if state != self.data:
            self.data = state
            self.async_update_listeners()

    @callback
    def _power_changed(self, states: TvStates | None) -> None:
        """Follow the power state, and take the first states of a TV that is ready."""
        if states is not None:
            self._keep(states)
        self._publish()

    # Commands.

    async def async_turn_on(self) -> None:
        """Turn the TV on, and wait until it can take commands."""
        with translated_errors():
            await self.power.async_turn_on()

    async def async_turn_off(self) -> None:
        """Turn the TV off, and wait until it is."""
        with translated_errors():
            await self.power.async_turn_off()

    async def async_set_volume(self, level: int) -> None:
        """Set the volume, from 0 to 100."""
        await self._async_send(lambda: self._ip_control.set_volume(level), volume=level)

    async def async_step_volume(self, *, up: bool) -> None:
        """Turn the volume one step up or down.

        What that makes of the volume is for the TV to say: with a receiver on its
        optical output it reports 0 all along.
        """
        await self._async_send(lambda: self._ip_control.step_volume(up=up))
        if (pending := self._pending.get("volume")) is not None:
            # Set a moment ago, and no longer the volume to expect.
            pending.superseded = True

    async def async_set_mute(self, *, muted: bool) -> None:
        """Mute, or unmute."""
        await self._async_send(lambda: self._ip_control.set_mute(muted=muted), muted=muted)

    async def async_select_input(self, source: str) -> None:
        """Change to an input, by the TV's name for it. A TV that is off is turned on first."""
        if self.power.state in (TvPower.ON, TvPower.TURNING_ON, TvPower.TURNING_OFF):
            await self._async_send_input(source)
            return
        await self.async_turn_on()
        before = self._reported_input()
        ours = await self._async_send_input(source)
        clock = self.hass.loop.time
        settled = clock() + SETTLING
        selections = 1
        while clock() < settled:
            await asyncio.sleep(SETTLING_STEP)
            if await self.power.async_says_off():
                raise not_valid("tv_is_off")
            with suppress(TvResponseError):
                await self._async_read_states()
            if self._selection is not ours:
                # Another action has chosen since.
                return
            reported = self._reported_input()
            if reported == source:
                return
            if reported != before:
                # Neither ours nor the one from before: somebody chose it, and it stays.
                break
            if selections < SELECTIONS:
                selections += 1
                ours = await self._async_send_input(source)
        # What the TV reports counts from here on.
        self._pending.pop("input_source", None)
        self._publish()
        raise failed("input_not_selected")

    async def _async_send_input(self, source: str) -> object:
        """Select an input, and return what tells this selection from a later one."""
        self.power.check_ready()
        self._selection = ours = object()
        await self._async_send(lambda: self._ip_control.select_input(source), input_source=source)
        return ours

    def _reported_input(self) -> str | None:
        """The input that the TV itself last reported."""
        return self._states.input_source if self._states is not None else None

    async def async_press_key(self, key: str) -> None:
        """Press a key of the remote, by the TV's name for it.

        What it changes, if anything, is for the next poll to see.
        """
        self.power.check_ready()
        self._keys_pressed()
        with translated_errors():
            await self._ip_control.send_key(key)
        self._keys_pressed()

    def _keys_pressed(self) -> None:
        self._keys_until = self.hass.loop.time() + AFTER_KEYS

    async def _async_send(self, send: Callable[[], Awaitable[None]], **expected: Any) -> None:
        """Send a command, show at once what it should do, and see later if it did."""
        self.power.check_ready()
        now = self.hass.loop.time
        # Until it is sent, it cannot run out.
        pending = {name: _Pending(value, float("inf")) for name, value in expected.items()}
        self._pending |= pending
        self._publish()
        try:
            with translated_errors():
                await send()
        except BaseException:
            for name, value in pending.items():
                if self._pending.get(name) is value:
                    del self._pending[name]
            self._publish()
            raise
        for value in pending.values():
            value.until = now() + PENDING
        if self._confirmation is not None:
            self._confirmation.cancel()
        self._confirmation = self.config_entry.async_create_background_task(
            self.hass, self._async_confirm(), "smart_tv confirmation"
        )

    async def _async_confirm(self) -> None:
        """Read back what the last commands did."""
        for wait in CONFIRMATIONS:
            await asyncio.sleep(wait)
            if self.power.state is not TvPower.ON:
                return
            with suppress(TvResponseError):
                await self._async_read_states()
            self._publish()
            if not self._pending:
                return
        await asyncio.sleep(PENDING - sum(CONFIRMATIONS))
        self._publish()


def _update_failed(key: str) -> UpdateFailed:
    return UpdateFailed(translation_domain=DOMAIN, translation_key=key)
