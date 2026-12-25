"""The REST client, against the fake TV."""

import json
from unittest.mock import Mock

import aiohttp
import pytest

from custom_components.smart_tv.samsung.errors import (
    TvConnectionError,
    TvRefusedError,
    TvResponseError,
    TvTimeoutError,
)
from custom_components.smart_tv.samsung.models import ApplicationStatus, PowerState
from custom_components.smart_tv.samsung.rest import RestClient
from tests.fakes.fake_tv import HOST, UUID, FakeTv, Reply, device_answer, refused, unreachable


async def test_read_device(tv: FakeTv) -> None:
    """One plain GET, with a short timeout and no redirects."""
    async with tv.session() as session:
        info = await RestClient(session, HOST).read_device()

    assert info.device_id == UUID
    assert info.power is PowerState.ON
    (request,) = tv.requests
    assert (request.method, str(request.url)) == ("GET", f"http://{HOST}:8001/api/v2/")
    timeout = request.options["timeout"]
    assert (timeout.total, timeout.connect) == (3, pytest.approx(2.4))
    assert request.options["allow_redirects"] is False


@pytest.mark.parametrize(
    ("error", "expected", "sent"),
    [
        (refused(), TvRefusedError, False),
        (unreachable(), TvConnectionError, False),
        (aiohttp.ConnectionTimeoutError(), TvTimeoutError, False),
        (TimeoutError(), TvTimeoutError, True),
        (aiohttp.SocketTimeoutError(), TvTimeoutError, True),
        (aiohttp.ServerDisconnectedError(), TvConnectionError, True),
        (aiohttp.ClientPayloadError(), TvConnectionError, True),
        (ConnectionResetError(), TvConnectionError, True),
    ],
)
async def test_failed_connections(
    tv: FakeTv, error: BaseException, expected: type[TvConnectionError], sent: bool
) -> None:
    """Every way a connection fails has its type, and says if the TV may have heard."""
    tv.rest_reply = Reply(error=error)
    async with tv.session() as session:
        with pytest.raises(TvConnectionError) as caught:
            await RestClient(session, HOST).read_device()
    assert type(caught.value) is expected
    assert caught.value.sent is sent


@pytest.mark.parametrize(
    "reply",
    [
        Reply(b"<html>secret</html>"),
        Reply(b"\xff\xfe"),
        Reply(b"[" * 1000),
        Reply(b'["secret"]'),
        Reply(b"{}"),
        # Everything a good answer has, but for the status.
        Reply.json(device_answer(), status=500),
        Reply(json.dumps(device_answer()).encode().ljust(64 * 1024 + 1)),
        Reply(error=aiohttp.ClientResponseError(Mock(), (), message="secret")),
    ],
    ids=["html", "binary", "cut", "list", "empty", "status", "large", "not-http"],
)
async def test_malformed_answers(tv: FakeTv, reply: Reply) -> None:
    """An answer that makes no sense is a typed error that does not quote it."""
    tv.rest_reply = reply
    async with tv.session() as session:
        with pytest.raises(TvResponseError) as caught:
            await RestClient(session, HOST).read_device()
    assert "secret" not in str(caught.value)
    assert caught.value.__cause__ is None


async def test_largest_answer(tv: FakeTv) -> None:
    """An answer of exactly 64 KiB is still read."""
    tv.rest_reply = Reply(json.dumps(device_answer()).encode().ljust(64 * 1024))
    async with tv.session() as session:
        assert (await RestClient(session, HOST).read_device()).device_id == UUID


async def test_applications(tv: FakeTv) -> None:
    """An application's status is read, and follows a launch and a close."""
    tv.applications["org.app"] = {
        "id": "org.app",
        "name": "App",
        "running": False,
        "visible": False,
        "version": "1.0",
    }
    async with tv.session() as session:
        client = RestClient(session, HOST)
        assert await client.read_application("org.app") == ApplicationStatus("org.app", "App", False, False, "1.0")
        await client.launch_application("org.app")
        launched = await client.read_application("org.app")
        await client.close_application("org.app")
        closed = await client.read_application("org.app")

    assert launched is not None
    assert launched.running
    assert closed is not None
    assert not closed.running
    assert [request.method for request in tv.requests] == ["GET", "POST", "GET", "DELETE", "GET"]
    assert tv.requests[0].url.path == "/api/v2/applications/org.app"


async def test_unknown_application(tv: FakeTv) -> None:
    """The TV not knowing an application is an answer when reading, an error otherwise."""
    async with tv.session() as session:
        client = RestClient(session, HOST)
        assert await client.read_application("org.none") is None
        with pytest.raises(TvResponseError):
            await client.launch_application("org.none")
        with pytest.raises(TvResponseError):
            await client.close_application("org.none")
        tv.rest_reply = Reply.json({"id": "org.none"}, status=500)
        with pytest.raises(TvResponseError):
            await client.read_application("org.none")
