"""Whether the TV is on, and turning it on and off.

The rules come from docs/protocol.md (V1, V6 and V18). A TV that is off answers
like one that is on, a TV that is starting may answer nothing for over a minute,
and `getTVStates` answers in both cases, so it never says whether the TV is on.
"""

import asyncio
import logging
from collections import deque
from collections.abc import Callable, Coroutine
from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from typing import Any

from .failures import failed, not_valid
from .samsung.errors import SmartTvError, TvConnectionError, TvResponseError
from .samsung.ip_control import PROBE_TIMEOUT, IpControlClient, PowerOnAnswer, Priority
from .samsung.models import PowerState, TvStates
from .samsung.rest import TIMEOUT, RestClient
from .samsung.traffic import now

_LOGGER = logging.getLogger(__name__)

# How long after the first look the second one confirms it.
SECOND_LOOK = 1.0

# Before a command, REST says who is at the address. It answers in milliseconds, and a
# command does not wait longer than this for a TV whose REST is silent.
WHO = 1.0

# While a command takes effect, the TV is asked this often.
STEP = 1.0

# When `powerOn` is sent again to a TV that answers and still says that it is off.
REPEATS = (3.0, 10.0)

# A TV that says nothing for this long after `powerOff` is taken to be off, and one
# that still says "on" after the second did not turn off. The Q70C took 2 to 4 s.
SILENT_OFF = 5.0
POWER_OFF_WINDOW = 20.0

type Spawn = Callable[[Coroutine[Any, Any, None], str], asyncio.Task[None]]


class TvPower(Enum):
    """What is known about the TV."""

    # Nobody has looked yet.
    UNKNOWN = "unknown"
    ON = "on"
    STANDBY = "standby"
    TURNING_ON = "turning_on"
    TURNING_OFF = "turning_off"
    # It answers nothing: unplugged, off the network, or in a deeper standby.
    UNREACHABLE = "unreachable"


class Why(Enum):
    """What a change of the power state rests on."""

    # A poll found it, or a turn-on, with nothing to contradict.
    SEEN = "seen"
    # A second look, at both interfaces, said the same.
    CONFIRMED = "confirmed"
    # Two polls in a row got no answer.
    NO_ANSWER = "no_answer"
    # An action asked for it, or did it.
    COMMANDED = "commanded"
    # An action was not taken by the TV.
    REFUSED = "refused"
    # An action was taken, and did nothing in time.
    TIMED_OUT = "timed_out"
    # An action was stopped half way.
    STOPPED = "stopped"


@dataclass(frozen=True, slots=True)
class PowerChange:
    """One change of the power state, for the diagnostics."""

    at: datetime
    before: TvPower
    after: TvPower
    why: Why


class PowerController:
    """Follows one TV's power state, and changes it."""

    def __init__(
        self,
        rest: RestClient,
        ip_control: IpControlClient,
        *,
        device_id: str | None,
        name: str,
        spawn: Spawn,
        changed: Callable[[TvStates | None], None],
    ) -> None:
        """Follow the TV with the given ID.

        `changed` is called whenever the state changes other than by `async_poll`,
        with the TV's first states once it is ready.
        """
        self._rest = rest
        self._ip_control = ip_control
        self._device_id = device_id
        self._name = name
        self._spawn = spawn
        self._changed = changed
        self._state = TvPower.UNKNOWN
        self.changes: deque[PowerChange] = deque(maxlen=10)
        # While turning on: whether the TV already says that it is on.
        self._reads_on = False
        self._missed = 0
        # Whether the log says that the TV went away.
        self._gone = False
        # Turning on or off runs in a task of its own, so that it goes on when the
        # automation that asked for it is stopped.
        self._task: asyncio.Task[None] | None = None
        self._runs = 0
        self._closed = False
        # Whether REST answers, but not about the power: some models leave it out.
        self._rest_leaves_it_out = False
        # Why whoever answers at the address is not our TV, as a translation key.
        self.stranger: str | None = None

    @property
    def state(self) -> TvPower:
        """What is known about the TV."""
        return self._state

    @property
    def is_on(self) -> bool | None:
        """Whether to show the TV as on; None before anybody has looked."""
        if self._state is TvPower.UNKNOWN:
            return None
        return self._state is TvPower.ON or (self._state is TvPower.TURNING_ON and self._reads_on)

    def check_ready(self) -> None:
        """Raise unless the TV can take a command now."""
        if self._state is TvPower.TURNING_ON:
            raise not_valid("tv_is_starting")
        if self._state is not TvPower.ON:
            raise not_valid("tv_is_off")

    async def async_close(self) -> None:
        """Stop what is under way, and start nothing any more."""
        self._closed = True
        if self._task is not None:
            self._task.cancel()
            await asyncio.wait([self._task])

    # Looking.

    async def async_poll(self) -> None:
        """Look whether the TV is on.

        A change that no command of ours explains is only believed after a second
        look. While a command is under way, its task looks, and this does nothing.
        """
        runs = self._runs
        if self._task is not None:
            return
        reading = await self._async_look()
        if reading is None and self._state is TvPower.UNKNOWN and self.stranger is None:
            await asyncio.sleep(SECOND_LOOK)
            self._missed = 1
            reading = await self._async_look()
        if self._runs != runs or self.stranger is not None:
            return
        if reading is None:
            # No answer is no information. Two in a row are.
            self._missed += 1
            if self._missed > 1:
                self._set(TvPower.UNREACHABLE, Why.NO_ANSWER)
            return
        self._missed = 0
        found = _known(reading)
        why = Why.SEEN
        if self.is_on is not None and self.is_on is not (found is TvPower.ON):
            await asyncio.sleep(SECOND_LOOK)
            confirmed = await self._async_look_twice()
            if self._runs != runs or confirmed is not reading:
                return
            why = Why.CONFIRMED
        self._set(found, why)

    async def _async_look(self) -> PowerState | None:
        """Ask REST, and IP Control if REST does not say."""
        reading = await self._async_ask_rest()
        if reading is None and self.stranger is None:
            reading = await self._async_ask_ip_control(Priority.BACKGROUND)
        return reading

    async def _async_look_twice(self) -> PowerState | None:
        """Ask both at once: on only if both say so, off if one does and none says on.

        REST does not count on a model where it leaves the power state out.
        """
        rest, ip_control = await self._async_ask_both(Priority.BACKGROUND)
        if self._rest_leaves_it_out:
            return ip_control
        if rest is ip_control:
            return rest
        return None if PowerState.ON in (rest, ip_control) else PowerState.STANDBY

    async def _async_ask_both(self, priority: Priority = Priority.USER) -> tuple[PowerState | None, PowerState | None]:
        """What REST and IP Control say, asked at once."""
        return await asyncio.gather(self._async_ask_rest(), self._async_ask_ip_control(priority))

    async def _async_ask_rest(self, limit: float = TIMEOUT) -> PowerState | None:
        """What REST says; None if it does not answer, or not about this."""
        self._rest_leaves_it_out = False
        try:
            device = await self._rest.read_device(limit)
        except TvResponseError:
            if self._state is TvPower.UNKNOWN:
                self.stranger = "not_recognized"
            return None
        except SmartTvError:
            if limit == TIMEOUT:
                # Nobody there, so no stranger either.
                self.stranger = None
            return None
        if self._device_id is not None and device.device_id != self._device_id:
            self.stranger = "another_tv"
            return None
        self.stranger = None
        self._rest_leaves_it_out = device.power is None
        return device.power

    async def _async_ask_ip_control(self, priority: Priority) -> PowerState | None:
        """What IP Control says; None if it does not answer.

        A rejected token or another certificate stays in the client's `fault`.
        """
        try:
            return await self._ip_control.read_power(priority, PROBE_TIMEOUT)
        except SmartTvError:
            return None

    async def async_ask(self) -> PowerState | None:
        """Ask IP Control now, whatever became of the last request."""
        return await self._async_ask_ip_control(Priority.USER)

    # Turning on and off.

    async def async_turn_on(self) -> None:
        """Turn the TV on, and wait until it can take commands.

        While that is under way, asking again does nothing: what a second `powerOn`
        does to a TV that is starting has not been measured.
        """
        if self._state is TvPower.TURNING_OFF and self._task is not None:
            await asyncio.wait([self._task])
        if self._task is not None:
            return
        rest = await self._async_ask_who()
        ip_control = await self._async_ask_ip_control(Priority.USER)
        if ip_control is None and rest is PowerState.ON and self._state is not TvPower.ON:
            # Somebody turned it on. A read got lost, and IP Control has the last word.
            ip_control = await self._async_ask_ip_control(Priority.USER)
        if ip_control is PowerState.ON and self._task is None and self._state is not TvPower.ON:
            # The commands after this one must not wait for the poll to find out.
            self._missed = 0
            self._set(TvPower.ON, Why.SEEN)
            self._changed(await self._async_first_states())
        if (ip_control or rest) is PowerState.ON:
            return
        if self._task is None:
            await self._async_run(self._async_turn_on, "power on")

    async def async_turn_off(self) -> None:
        """Turn the TV off, and wait until it is."""
        if self._state is TvPower.TURNING_ON:
            raise not_valid("tv_is_starting")
        if self._state is TvPower.TURNING_OFF and self._task is not None:
            await self._async_wait(self._task)
            return
        rest = await self._async_ask_who()
        if (
            self._state is not TvPower.ON
            and (await self._async_ask_ip_control(Priority.USER) or rest) is not PowerState.ON
        ):
            return
        if self._task is None:
            await self._async_run(self._async_turn_off, "power off")

    async def _async_ask_who(self) -> PowerState | None:
        """Ask REST, before a command, whether this is our TV; return what it says of the power.

        Many TVs seem to share one certificate, so another one at the address could be
        sent the token, and the command, otherwise. A REST that does not answer stops
        nothing: a TV in standby may be silent there.
        """
        if self._closed:
            raise failed("interrupted")
        rest = await self._async_ask_rest(WHO)
        if self.stranger is not None:
            raise failed(self.stranger)
        return rest

    async def _async_run(self, work: Callable[[], Coroutine[Any, Any, None]], name: str) -> None:
        """Run a command to its end, whatever becomes of whoever asked for it."""
        if self._closed:
            raise failed("interrupted")
        self._runs += 1
        self._task = task = self._spawn(work(), f"smart_tv {name}")
        task.add_done_callback(self._ended)
        await self._async_wait(task)

    def _ended(self, task: asyncio.Task[None]) -> None:
        self._task = None
        self._missed = 0
        if self._state in (TvPower.TURNING_ON, TvPower.TURNING_OFF):
            # Stopped half way: the next look tells.
            self._set(TvPower.UNKNOWN, Why.STOPPED)
        if not task.cancelled() and (error := task.exception()) is not None:
            # Whoever waits raises it. This is for when nobody does any more.
            _LOGGER.debug("%s failed for %s: %r", task.get_name(), self._name, error)

    async def _async_wait(self, task: asyncio.Task[None]) -> None:
        await asyncio.wait([task])
        if task.cancelled():
            raise failed("interrupted")
        task.result()

    async def _async_turn_on(self) -> None:
        """Send `powerOn`, then look every second until the TV is ready."""
        clock = asyncio.get_running_loop().time
        before = self._state
        started = clock()
        # A TV that was shown as on stays so until it says otherwise.
        self._reads_on = before is TvPower.ON
        self._set(TvPower.TURNING_ON, Why.COMMANDED, tell=True)
        try:
            answer = await self._ip_control.power_on()
        except SmartTvError:
            # It never reached the TV, or the TV does not take it from us.
            self._set(before, Why.REFUSED, tell=True)
            raise
        repeats = list(REPEATS)
        while self._ip_control.is_starting:
            await asyncio.sleep(STEP)
            rest, ip_control = await self._async_ask_both()
            # IP Control decides where it answers. REST can be a minute behind, so its
            # "off" says nothing here.
            reading = ip_control or (rest if rest is PowerState.ON else None)
            if self._ip_control.fault is not None:
                self._ip_control.end_starting()
                self._set(before, Why.REFUSED, tell=True)
                raise self._ip_control.fault
            if reading is not None and (reading is PowerState.ON) is not self._reads_on:
                self._reads_on = not self._reads_on
                self._changed(None)
            if reading is PowerState.ON:
                # If it is off again after this, somebody turned it off.
                repeats.clear()
            if reading is PowerState.ON and (states := await self._async_first_states()) is not None:
                self._ip_control.end_starting()
                self._set(TvPower.ON, Why.COMMANDED)
                self._changed(states)
                return
            if (
                ip_control is PowerState.STANDBY
                and answer is not PowerOnAnswer.UNANSWERED
                and repeats
                and clock() - started >= repeats[0]
            ):
                # It answered before and it answers now, so it is not starting.
                repeats.pop(0)
                answer = await self._async_repeat()
        rest, ip_control = await self._async_ask_both()
        reading = ip_control or rest
        self._set(TvPower.UNREACHABLE if reading is None else _known(reading), Why.TIMED_OUT, tell=True)
        if reading is None:
            raise failed("turn_on_no_answer")
        if reading is PowerState.STANDBY:
            raise failed("turn_on_failed")

    async def _async_first_states(self) -> TvStates | None:
        """The TV's states, once it gives them. Until then it takes no commands."""
        try:
            return await self._ip_control.read_states()
        except SmartTvError:
            return None

    async def _async_repeat(self) -> PowerOnAnswer:
        """Send `powerOn` once more. A failure now is no reason to send a third."""
        try:
            return await self._ip_control.power_on()
        except SmartTvError:
            return PowerOnAnswer.UNANSWERED

    async def _async_turn_off(self) -> None:
        """Send `powerOff`, then look every second until the TV is off.

        Nothing else is ever sent. A power key is a toggle, and would turn a TV that
        is on its way to standby back on.
        """
        clock = asyncio.get_running_loop().time
        before = self._state
        self._set(TvPower.TURNING_OFF, Why.COMMANDED, tell=True)
        try:
            await self._ip_control.power_off()
        except TvConnectionError as err:
            if not err.sent:
                self._set(before, Why.REFUSED, tell=True)
                raise
        except SmartTvError:
            self._set(before, Why.REFUSED, tell=True)
            raise
        started = said_on = clock()
        while clock() - started < POWER_OFF_WINDOW:
            await asyncio.sleep(STEP)
            reading = await self._async_ask_ip_control(Priority.USER)
            if reading is PowerState.ON:
                said_on = clock()
            elif reading is PowerState.STANDBY or clock() - said_on >= SILENT_OFF:
                self._set(TvPower.STANDBY, Why.COMMANDED, tell=True)
                return
        self._set(TvPower.ON, Why.TIMED_OUT, tell=True)
        raise failed("turn_off_failed")

    def _set(self, state: TvPower, why: Why, *, tell: bool = False) -> None:
        """Change the state; log when the TV goes away and when it is back."""
        if state is TvPower.UNREACHABLE and not self._gone:
            self._gone = True
            _LOGGER.info("%s does not answer", self._name)
        elif state in (TvPower.ON, TvPower.STANDBY) and self._gone:
            self._gone = False
            _LOGGER.info("%s answers again", self._name)
        if state is not self._state:
            self.changes.append(PowerChange(now(), self._state, state, why))
        self._state = state
        if tell:
            self._changed(None)


def _known(reading: PowerState) -> TvPower:
    return TvPower.ON if reading is PowerState.ON else TvPower.STANDBY
