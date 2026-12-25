"""Fixtures every test can use."""

import asyncio
from collections.abc import AsyncGenerator

import pytest
from freezegun.api import FrozenDateTimeFactory

from tests.fakes.clock import Clock
from tests.fakes.fake_tv import FakeTv


@pytest.fixture
def tv() -> FakeTv:
    """A TV that is on."""
    return FakeTv()


@pytest.fixture
async def clock(freezer: FrozenDateTimeFactory) -> AsyncGenerator[Clock]:
    """Time that stands still until the test moves it."""
    loop = asyncio.get_running_loop()
    yield Clock(loop, freezer)
    del loop.time
