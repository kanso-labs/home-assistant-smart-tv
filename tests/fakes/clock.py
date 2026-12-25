"""Time that only moves when a test says so.

The event loop reads its time here, so `asyncio.sleep`, timeouts and Home
Assistant's own timers all run on it, exactly and in order, and no test waits.
`async_fire_time_changed` cannot do that: it measures from the real time, so
after a jump of ten seconds a timer of one second fires at every step.

Three limits:

- A test must not wait by itself. `await asyncio.sleep(1)` in a test never ends,
  since nobody moves the time meanwhile, and pytest's own timeout has to stop it.
- Work in other threads is not waited for: Home Assistant's executor, and so its
  storage and imports. `hass.async_block_till_done()` waits for that.
- A timer runs a microsecond late, so one that sets itself again drifts: every ten
  seconds is 359 times an hour, not 360.
"""

import asyncio
from collections.abc import Awaitable

from freezegun.api import FrozenDateTimeFactory
from homeassistant.util.async_ import get_scheduled_timer_handles

# The loop runs a timer only once its time has passed, and frozen time is too large
# a number for the difference to be smaller than this.
JUST_AFTER = 1e-6

# More rounds of the loop than any test needs before everything waits for time.
ROUNDS = 1000


class Clock:
    """The event loop's time, and the wall clock with it."""

    def __init__(self, loop: asyncio.AbstractEventLoop, freezer: FrozenDateTimeFactory) -> None:
        """Take over a loop's time."""
        self._loop = loop
        self._freezer = freezer
        self.now = self.started = loop.time()
        # Time passing inside a callback is this class at work, not a slow callback.
        loop.slow_callback_duration = float("inf")
        loop.time = lambda: self.now  # type: ignore[method-assign]

    @property
    def elapsed(self) -> float:
        """Seconds since the clock started."""
        return self.now - self.started

    async def settle(self) -> None:
        """Let everything run that needs no time to pass."""
        for _ in range(ROUNDS):
            await asyncio.sleep(0)
            if not self._loop._ready:  # type: ignore[attr-defined]
                return
        raise AssertionError("Something runs for ever without waiting")

    async def advance(self, seconds: float) -> None:
        """Let some time pass, stopping at every timer on the way."""
        target = self.now + seconds
        await self.settle()
        while (due := self._next_timer()) is not None and due <= target:
            self._move(due + JUST_AFTER)
            await self.settle()
        self._move(target)
        await self.settle()

    async def run[T](self, work: Awaitable[T]) -> T:
        """Run something to its end, letting pass whatever time it needs."""
        task = asyncio.ensure_future(work)
        await self.settle()
        while not task.done():
            due = self._next_timer()
            assert due is not None, "This waits for something that no time will bring"
            self._move(due + JUST_AFTER)
            await self.settle()
        return await task

    def _next_timer(self) -> float | None:
        handles = get_scheduled_timer_handles(self._loop)
        return min((handle.when() for handle in handles if not handle.cancelled()), default=None)

    def _move(self, to: float) -> None:
        if to > self.now:
            self._freezer.tick(to - self.now)
            self.now = to
