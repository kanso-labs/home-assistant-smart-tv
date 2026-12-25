"""A config entry that is set up, and what its listeners were told."""

import asyncio
from typing import Any

from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.loader import async_get_integration
from homeassistant.setup import async_setup_component
from pytest_homeassistant.common import MockConfigEntry

from custom_components.smart_tv import PLATFORMS
from custom_components.smart_tv.const import DOMAIN
from custom_components.smart_tv.coordinator import TvState, TvStateCoordinator
from custom_components.smart_tv.power import TvPower
from tests.fakes.clock import Clock
from tests.fakes.fake_tv import FakeTv


class Watched:
    """One TV in Home Assistant, watched."""

    def __init__(self, hass: HomeAssistant, clock: Clock, tv: FakeTv, entry: MockConfigEntry) -> None:
        """Watch nothing yet: `start` sets the entry up."""
        self.hass = hass
        self.clock = clock
        self.tv = tv
        self.entry = entry
        # Every state that the listeners were told, and when.
        self.seen: list[tuple[float, TvState]] = []

    async def start(self) -> None:
        """Set the entry up, and listen."""
        # Loaded first, in threads that take real time: it is not theirs to wait for.
        integration = await async_get_integration(self.hass, DOMAIN)
        await integration.async_get_component()
        await integration.async_get_platforms(PLATFORMS)
        for platform in PLATFORMS:
            await async_setup_component(self.hass, platform, {})
        await self.hass.async_block_till_done()
        self.entry.add_to_hass(self.hass)
        assert await self.clock.run(self.hass.config_entries.async_setup(self.entry.entry_id))
        assert self.entry.state is ConfigEntryState.LOADED
        self.coordinator.async_add_listener(self._note)

    @property
    def coordinator(self) -> TvStateCoordinator:
        """The coordinator of the entry."""
        coordinator = self.entry.runtime_data.coordinator
        assert isinstance(coordinator, TvStateCoordinator)
        return coordinator

    # Methods, not properties: mypy would keep the first value it saw compared.

    def state(self) -> TvState:
        """What the entities would show now."""
        return self.coordinator.data

    def power(self) -> TvPower:
        """The power state now."""
        return self.coordinator.power.state

    async def poll(self) -> None:
        """Read the TV once, now."""
        await self.clock.run(self.coordinator.async_refresh())

    def shown(self) -> list[bool | None]:
        """What the TV was shown as, one after another, without repetitions."""
        values: list[bool | None] = []
        for _, state in self.seen:
            if not values or values[-1] is not state.is_on:
                values.append(state.is_on)
        return values

    def count(self, method: str, **params: str) -> int:
        """How many times a method was called, with these parameters if any are given."""
        return sum(name == method and (not params or sent == params) for name, sent in self.tv.calls)

    async def act(self, domain: str, action: str, **data: Any) -> None:
        """Run an action on the TV's entity of a domain, as a user would, to its end."""
        await self.clock.run(self.start_action(domain, action, **data))

    def start_action(self, domain: str, action: str, **data: Any) -> asyncio.Task[None]:
        """Run an action, and leave the time to the test."""
        data["entity_id"] = f"{domain}.fake_tv"
        return asyncio.ensure_future(self._call(domain, action, data))

    async def _call(self, domain: str, action: str, data: dict[str, Any]) -> None:
        await self.hass.services.async_call(domain, action, data, blocking=True)

    def _note(self) -> None:
        self.seen.append((self.clock.elapsed, self.state()))
