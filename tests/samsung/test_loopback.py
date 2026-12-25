"""What only a real socket shows, on the loopback address."""

import socket
from collections.abc import Generator

import aiohttp
import pytest
from yarl import URL

from custom_components.smart_tv.samsung.errors import TvTimeoutError
from custom_components.smart_tv.samsung.transport import exchange

pytestmark = pytest.mark.usefixtures("socket_enabled")

LOOPBACK = "127.0.0.1"


@pytest.fixture
def deaf_port(socket_enabled: None) -> Generator[int]:
    """A port that accepts no connection and refuses none: its queue is full."""
    with socket.socket() as listener:
        listener.bind((LOOPBACK, 0))
        listener.listen(0)
        waiting = [socket.socket() for _ in range(4)]
        for client in waiting:
            client.setblocking(False)
            client.connect_ex(listener.getsockname())
        yield listener.getsockname()[1]
        for client in waiting:
            client.close()


@pytest.fixture
def mute_port(socket_enabled: None) -> Generator[int]:
    """A port that accepts connections and never says a word."""
    with socket.socket() as listener:
        listener.bind((LOOPBACK, 0))
        listener.listen()
        yield listener.getsockname()[1]


async def test_connection_never_made(deaf_port: int) -> None:
    """When the connection itself times out, the request was not sent."""
    async with aiohttp.ClientSession() as session:
        with pytest.raises(TvTimeoutError) as caught:
            await exchange(session, "GET", URL(f"http://{LOOPBACK}:{deaf_port}/"), timeout=0.3)
    assert not caught.value.sent


async def test_answer_never_came(mute_port: int) -> None:
    """When only the answer is missing, the request may have been heard."""
    async with aiohttp.ClientSession() as session:
        with pytest.raises(TvTimeoutError) as caught:
            await exchange(session, "GET", URL(f"http://{LOOPBACK}:{mute_port}/"), timeout=0.3)
    assert caught.value.sent
