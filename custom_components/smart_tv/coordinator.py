"""What is known about one TV, read every ten seconds."""

import asyncio
import logging
import math
from collections.abc import Awaitable, Callable
from contextlib import suppress
from dataclasses import dataclass, field
from datetime import timedelta
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .const import CONF_FIRMWARE, CONF_PRESENTED, DOMAIN
from .failures import failed, key_for, not_valid, translated_errors
from .power import PowerController, TvPower
from .samsung.errors import (
    CommandError,
    SmartTvError,
    TokenRejectedError,
    TvCertificateError,
    TvConnectionError,
    TvResponseError,
)
from .samsung.ip_control import IpControlClient, Priority
from .samsung.models import PowerState, TvStates
from .samsung.rest import RestClient

_LOGGER = logging.getLogger(__name__)

INTERVAL = timedelta(seconds=10)

# The TV refuses a read now and then, while it changes its input for example. Only
# this many in a row are a fault.
REFUSALS = 5

# How long IP Control may go unasked: in standby, REST alone tells the power state.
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
# Meanwhile the keys themselves have to see whether somebody turned the TV off, this
# often. After the interval without a key, the poll has looked.
KEYS_LOOK = 5.0
# A toggle: sent to a TV that is off, it could turn it on.
POWER_KEY = "power"

# The errors after which nobody knows whether the TV did what was asked.
LOST = ("no_answer", "no_connection")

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


@dataclass(eq=False, slots=True)
class _Selection:
    """An input that an action chose."""

    source: str
    # Whether the TV has reported it since.
    arrived: bool = False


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
        self._last_key = -math.inf
        # When a run of keys began, or last asked whether the TV is on.
        self._keys_looked = 0.0
        # The last input that an action chose.
        self._selection: _Selection | None = None
        self._closing = asyncio.Event()

    async def async_close(self) -> None:
        """Stop what is under way."""
        self._closing.set()
        await self.power.async_close()
        if self._confirmation is not None:
            self._confirmation.cancel()
            await asyncio.wait([self._confirmation])

    # Reading.

    async def _async_update_data(self) -> TvState:
        """Look at the TV once. A TV that is off, or silent, is not a failure."""
        await self._async_let_keys_pass()
        # One lost read is no reason to show IP Control as gone, but one to ask again.
        doubted = self._ip_control.missed == 1
        await self.power.async_poll()
        if self.power.stranger is not None:
            raise _update_failed(self.power.stranger)
        if self.power.state is TvPower.ON:
            try:
                await self._async_read_states()
            except TvResponseError as err:
                raise _update_failed("strange_answer") from err
            await self._async_read_firmware()
        unasked = self.hass.loop.time() - self._ip_control.asked_at
        if (doubted and self._ip_control.missed == 1) or unasked >= IP_CONTROL_CHECK:
            await self.power.async_ask()
        if (fault := self._ip_control.fault) is not None:
            self._start_reauth(fault)
            raise _update_failed(key_for(fault))
        if self._refusals >= REFUSALS:
            raise _update_failed("refused")
        return self._current()

    @callback
    def _start_reauth(self, fault: TokenRejectedError | TvCertificateError) -> None:
        """Ask the user to pair again, or to confirm the certificate.

        Home Assistant does nothing if it is asking already, or if the user is
        reconfiguring the entry. The entry stays loaded, so that the power state is
        followed until then: `ConfigEntryAuthFailed` would end a setup for good, and
        stop the polls of an entry that is loaded.
        """
        presented = {CONF_PRESENTED: fault.fingerprint.hex()} if isinstance(fault, TvCertificateError) else None
        self.config_entry.async_start_reauth(self.hass, data=presented)

    async def _async_let_keys_pass(self) -> None:
        """Wait for a run of keys to end."""
        clock = self.hass.loop.time
        latest = clock() + INTERVAL.total_seconds()
        until = self._last_key + AFTER_KEYS
        while until > clock():
            await asyncio.sleep(until - clock())
            until = min(self._last_key + AFTER_KEYS, latest)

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
        if self._selection is not None and states.input_source == self._selection.source:
            self._selection.arrived = True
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
        selection = _Selection(source)
        if self.power.state in (TvPower.ON, TvPower.TURNING_ON):
            await self._async_send_input(selection)
            return
        await self.async_turn_on()
        await self._async_settle_input(selection)

    async def _async_settle_input(self, selection: _Selection) -> None:
        """Select an input on a TV that has just come on, until the TV reports it.

        It is sent again only to a TV that says it is on and that still has the input
        from before. Whatever else it reports, somebody chose.
        """
        before = self._reported_input()
        await self._async_send_input(selection, may_be_lost=True)
        clock = self.hass.loop.time
        settled = clock() + SETTLING
        selections = 1
        while clock() < settled:
            await self.async_pause(SETTLING_STEP)
            power = await self.power.async_ask()
            if power is PowerState.STANDBY:
                raise not_valid("tv_is_off")
            earlier = self._states_at
            with suppress(TvResponseError):
                await self._async_read_states()
            if self._selection is not selection or selection.arrived:
                # Another action has chosen since, or it is done.
                return
            if self._states_at == earlier:
                # No new report, so nothing is known.
                continue
            before = before or self._reported_input()
            if self._reported_input() != before:
                break
            if power is PowerState.ON and selections < SELECTIONS:
                selections += 1
                await self._async_send_input(selection, may_be_lost=True)
        # What the TV reports counts from here on.
        self._pending.pop("input_source", None)
        self._publish()
        raise failed("input_not_selected")

    async def _async_send_input(self, selection: _Selection, *, may_be_lost: bool = False) -> None:
        """Send an input. A refusal is always an error: nothing may be connected there."""
        self._selection = selection
        source = selection.source
        try:
            await self._async_send(lambda: self._ip_control.select_input(source), input_source=source)
        except HomeAssistantError as err:
            if not may_be_lost or err.translation_key not in LOST:
                raise

    def _reported_input(self) -> str | None:
        """The input that the TV itself last reported."""
        return self._states.input_source if self._states is not None else None

    async def async_press_key(self, key: str) -> None:
        """Press a key of the remote, by the TV's name for it.

        What it changes, if anything, is for the next poll to see.
        """
        clock = self.hass.loop.time
        power: PowerState | None = None
        if clock() - self._last_key > INTERVAL.total_seconds():
            self._keys_looked = clock()
        try:
            self.power.check_ready()
            with translated_errors():
                if key == POWER_KEY:
                    # Without an answer nothing is sent either.
                    power = await self._ip_control.read_power()
                elif clock() - self._keys_looked >= KEYS_LOOK:
                    self._keys_looked = clock()
                    power = await self.power.async_ask()
                if power is PowerState.STANDBY:
                    raise not_valid("tv_is_off")
                await self._ip_control.send_key(key)
        except HomeAssistantError:
            self._check_open()
            raise
        self._last_key = clock()

    async def async_pause(self, seconds: float) -> None:
        """Wait between the steps of an action, which ends here if the entry is unloaded."""
        with suppress(TimeoutError):
            await asyncio.wait_for(self._closing.wait(), seconds)
        self._check_open()

    def _check_open(self) -> None:
        if self._closing.is_set():
            raise failed("interrupted")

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
