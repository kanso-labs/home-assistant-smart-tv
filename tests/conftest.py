"""Fixtures every test can use."""

import pytest

from tests.fakes.fake_tv import FakeTv


@pytest.fixture
def tv() -> FakeTv:
    """A TV that is on."""
    return FakeTv()
