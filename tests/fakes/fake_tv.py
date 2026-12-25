"""One scripted model of a TV, behind an aiohttp session.

Nothing here opens a socket. A real ClientSession is handed out whose one method
that would, `_request`, is answered by the fake TV instead: the same seam that
Home Assistant's own `aioclient_mock` uses, but with every argument visible.
"""

import asyncio
import json
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from types import SimpleNamespace
from typing import Any, cast
from unittest.mock import Mock

import aiohttp
from yarl import URL

HOST = "tv.example"
UUID = "00000000-0000-4000-8000-000000000002"
MAC = "00:00:5E:00:53:02"


def device_answer(**device: Any) -> dict[str, Any]:
    """What `GET /api/v2/` answers, with fields changed, or removed with None."""
    fields: dict[str, Any] = {
        "FrameTVSupport": "false",
        "OS": "Tizen",
        "PowerState": "on",
        "duid": f"uuid:{UUID}",
        "id": f"uuid:{UUID}",
        "model": "23_FAKE_QTV",
        "modelName": "QN55FAKE",
        "name": "Fake TV",
        "networkType": "wired",
        "type": "Samsung SmartTV",
        "udn": f"uuid:{UUID}",
        "wifiMac": MAC,
    }
    fields.update(device)
    return {
        "device": {key: value for key, value in fields.items() if value is not None},
        "id": f"uuid:{UUID}",
        "name": "Fake TV",
        "type": "Samsung SmartTV",
        "version": "2.0.25",
    }


@dataclass
class Request:
    """A request as the TV received it."""

    method: str
    url: URL
    headers: dict[str, str]
    body: bytes | None
    options: dict[str, Any]


@dataclass
class Reply:
    """What the TV does with a request: answer, or fail as a socket would."""

    body: bytes = b""
    status: int = 200
    error: BaseException | None = None

    @classmethod
    def json(cls, value: Any, status: int = 200) -> Reply:
        """Answer with JSON."""
        return cls(json.dumps(value).encode(), status)


def refused() -> aiohttp.ClientConnectorError:
    """The error of a port that nothing listens on."""
    return aiohttp.ClientConnectorError(cast(Any, connection_key()), ConnectionRefusedError(111, "refused"))


def unreachable() -> aiohttp.ClientConnectorError:
    """The error of an address that nothing answers on."""
    return aiohttp.ClientConnectorError(cast(Any, connection_key()), OSError(113, "no route"))


def connection_key() -> SimpleNamespace:
    """The part of aiohttp's connection key that its errors print."""
    return SimpleNamespace(host=HOST, port=0, ssl=True, is_ssl=False)


type Handler = Callable[[Request], Awaitable[Reply]]


@dataclass
class FakeTv:
    """The TV. A test changes its fields, or replaces a whole answer."""

    device: dict[str, Any] = field(default_factory=device_answer)
    applications: dict[str, dict[str, Any]] = field(default_factory=dict)
    # Set to answer every REST request with this instead.
    rest_reply: Reply | None = None
    requests: list[Request] = field(default_factory=list)

    def session(self) -> aiohttp.ClientSession:
        """A session whose every request this TV answers."""
        session = aiohttp.ClientSession()
        object.__setattr__(session, "_request", self.request)
        return session

    async def request(
        self,
        method: str,
        url: URL | str,
        *,
        data: bytes | None = None,
        headers: dict[str, str] | None = None,
        **options: Any,
    ) -> aiohttp.ClientResponse:
        """Stand in for ClientSession._request."""
        request = Request(method, URL(url), dict(headers or {}), data, options)
        self.requests.append(request)
        await asyncio.sleep(0)
        reply = await self.handler(request)(request)
        if reply.error is not None:
            raise reply.error
        return cast(aiohttp.ClientResponse, _FakeResponse(reply))

    def handler(self, request: Request) -> Handler:
        """The interface that a request is for."""
        assert request.url.port == 8001, f"The fake TV has nothing on port {request.url.port}"
        return self._rest

    async def _rest(self, request: Request) -> Reply:
        assert request.url.host == HOST
        if self.rest_reply is not None:
            return self.rest_reply
        if request.url.path == "/api/v2/":
            return Reply.json(self.device)
        app = self.applications.get(request.url.name)
        if app is None:
            return Reply.json({"code": 404, "message": "Not found"}, 404)
        if request.method in ("POST", "DELETE"):
            app["running"] = app["visible"] = request.method == "POST"
            return Reply.json(True)
        return Reply.json(app)


class _FakeResponse:
    """The little of aiohttp's response that the clients use."""

    def __init__(self, reply: Reply) -> None:
        self.status = reply.status
        self.content = aiohttp.StreamReader(Mock(_reading_paused=False), limit=2**16)
        # In two pieces, as a network may deliver it.
        half = len(reply.body) // 2
        for piece in (reply.body[:half], reply.body[half:]):
            if piece:
                self.content.feed_data(piece)
        self.content.feed_eof()

    async def __aenter__(self) -> _FakeResponse:
        return self

    async def __aexit__(self, *_: object) -> None:
        pass

    def release(self) -> None:
        """Nothing is held."""
