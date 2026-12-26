"""One scripted model of a TV, behind an aiohttp session.

It is written from docs/protocol.md and, for the quirks of other models, from the
protocol facts in issue #28.

Nothing here opens a socket. A real ClientSession is handed out whose one method
that would, `_request`, is answered by the fake TV instead: the same seam that
Home Assistant's own `aioclient_mock` uses, but with every argument visible.
"""

import asyncio
import json
import math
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
SERIAL = "SERIAL0002"
TOKEN = "FAKE-TV-ACCESS"
FINGERPRINT = bytes(range(32))

# Measured on the Q70C, round C of V1 in docs/protocol.md.
SILENT_FOR = 8.6
REST_IS_LATER = 11

FAILED = {"code": -32002, "data": "Failed", "message": "Server error"}
METHOD_NOT_FOUND = {"code": -32601, "message": "Method not found"}
UNAUTHORIZED = {"code": -32010, "data": "Unauthorized", "message": "Server error"}

type Json = dict[str, Any]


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
    # How long it takes, where that matters.
    delay: float = 0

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

    host: str = HOST
    # Another address where the same answers come from.
    alias: str | None = None
    device: dict[str, Any] = field(default_factory=device_answer)
    applications: dict[str, dict[str, Any]] = field(default_factory=dict)
    # Set to answer every REST request with this instead.
    rest_reply: Reply | None = None
    # What REST does the next times it is asked, before it is itself again.
    rest_script: list[Reply] = field(default_factory=list)

    # IP Control. `states` is what `getTVStates` reports.
    power: str = "powerOn"
    states: Json = field(
        default_factory=lambda: {
            "inputSource": "HDMI1",
            "mute": "muteOff",
            "pictureMode": "FilmmakerMode",
            "pictureSize": "16:9",
            "soundMode": "Standard",
            "speakerSelect": "internal",
            "volume": 10,
        }
    )
    firmware: str | None = "T-FAKE-0001.0"
    fingerprint: bytes = FINGERPRINT
    tokens: set[str] = field(default_factory=lambda: {TOKEN})
    # The token that the next pairing hands out.
    next_token: str = "FAKE-TV-PAIRED"
    # How long an IP Control answer takes.
    latency: float = 0.1
    # Set to answer every IP Control request with this instead.
    ip_reply: Reply | None = None
    # What a method does the next times it is called, in order, before it is itself
    # again: an error object, or a whole reply. Also by `powerOn` and `powerOff`.
    script: dict[str, list[Json | Reply]] = field(default_factory=dict)

    # How long the TV takes to do what `powerOn` and `powerOff` ask; None: for ever.
    turns_on_after: float | None = 0
    turns_off_after: float | None = 0
    # Set for a TV that turns on without answering `powerOn`, and is gone from the
    # network this long meanwhile, as the Q70C does: requests time out at first, and
    # are refused later. REST is back later than IP Control.
    restarts_for: float | None = None

    requests: list[Request] = field(default_factory=list)
    # Every IP Control call that reached the TV: the method and its parameters.
    calls: list[tuple[str, Json]] = field(default_factory=list)
    _busy: bool = False
    _switches: list[tuple[float, bool]] = field(default_factory=list)
    _silent_until: float = 0
    _away_until: float = -math.inf

    def switch(self, *, on: bool, after: float | None = 0) -> None:
        """Turn the TV on or off, as its own remote would, now or later."""
        if after:
            self._switches.append((asyncio.get_running_loop().time() + after, on))
        elif after is not None:
            self.power = "powerOn" if on else "powerOff"
            self.device["device"]["PowerState"] = "on" if on else "standby"

    def _catch_up(self) -> None:
        """Do what was to happen by now."""
        now = asyncio.get_running_loop().time()
        for switch in [switch for switch in self._switches if switch[0] <= now]:
            self._switches.remove(switch)
            self.switch(on=switch[1])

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
        self._catch_up()
        async with asyncio.timeout(options["timeout"].total):
            await self._be_away(request)
            reply = await self.handler(request)(request)
        if reply.error is not None:
            raise reply.error
        return cast(aiohttp.ClientResponse, _FakeResponse(reply))

    async def _be_away(self, request: Request) -> None:
        """Fail a request that comes while the TV's network services restart."""
        now = asyncio.get_running_loop().time()
        if now < self._silent_until:
            await asyncio.sleep(1000)
        if now < self._away_until + (REST_IS_LATER if request.url.port == 8001 else 0):
            raise refused()

    def handler(self, request: Request) -> Handler:
        """The interface that a request is for."""
        assert request.url.host in (self.host, self.alias)
        return {8001: self._rest, 1516: self._ip_control}[request.url.port or 0]

    async def _rest(self, request: Request) -> Reply:
        if self.rest_script:
            reply = self.rest_script.pop(0)
            await asyncio.sleep(reply.delay)
            return reply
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

    async def _ip_control(self, request: Request) -> Reply:
        certificate = request.options["ssl"]
        assert isinstance(certificate, aiohttp.Fingerprint), "The certificate is not pinned"
        if self.ip_reply is not None and self.ip_reply.error is not None and not self.ip_reply.delay:
            return self.ip_reply
        assert not self._busy, "Two IP Control requests overlap"
        if certificate.fingerprint != self.fingerprint:
            return Reply(error=aiohttp.ServerFingerprintMismatch(certificate.fingerprint, self.fingerprint, HOST, 1516))

        self._busy = True
        try:
            return await self._answer(request)
        finally:
            self._busy = False

    async def _answer(self, request: Request) -> Reply:
        for header in ("Accept", "Content-Type"):
            if request.headers.get(header) != "application/json":
                return Reply(b"Bad Request", 400)
        call = json.loads(request.body or b"")
        assert call["jsonrpc"] == "2.0"
        method, params = call["method"], dict(call.get("params", {}))
        token = params.pop("AccessToken", None)
        self.calls.append((method, params))

        reply = self.ip_reply
        # `powerControl` reads and writes. Its writes can be scripted apart, by value.
        name = str(params.get("power"))
        if not self.script.get(name):
            name = method
        if reply is None and self.script.get(name):
            step = self.script[name].pop(0)
            reply = step if isinstance(step, Reply) else self._envelope(call, error=step)
        if reply is not None:
            await asyncio.sleep(reply.delay or self.latency)
            return reply
        await asyncio.sleep(self.latency)
        if method == "createAccessToken":
            assert "params" not in call
            self.tokens = {self.next_token}
            return self._envelope(call, result={"AccessToken": self.next_token})
        if token not in self.tokens:
            return self._envelope(call, error=UNAUTHORIZED)
        if params.get("power") == "powerOn" and self.restarts_for is not None:
            self._silent_until = asyncio.get_running_loop().time() + SILENT_FOR
            self._away_until = asyncio.get_running_loop().time() + self.restarts_for
            self.switch(on=True)
            await asyncio.sleep(1000)
        self._catch_up()
        return self._envelope(call, **self._perform(method, params))

    def _envelope(self, call: Json, **answer: Any) -> Reply:
        # The TV sends the id back as text.
        return Reply.json({"id": str(call["id"]), "jsonrpc": "2.0", **answer})

    def _perform(self, method: str, params: Json) -> Json:
        """Do what a method does, and return the result or the error."""
        if method == "powerControl":
            power = params.get("power")
            if power is not None:
                on = power == "powerOn"
                self.switch(on=on, after=self.turns_on_after if on else self.turns_off_after)
            return {"result": {"power": power or self.power}}
        if method == "getTVStates":
            return {"result": self.states}
        if method == "getDeviceInformation":
            return {
                "result": {
                    "FWVersion": self.firmware,
                    "modelID": self.device["device"].get("model"),
                    "serialNumber": SERIAL,
                }
            }
        if method == "remoteKeyControl":
            return {"result": params}
        if method == "volumeUpDnControl":
            if self.states["speakerSelect"] == "internal":
                self.states["volume"] += 1 if params["control"] == "volumeUp" else -1
            return {"result": params}
        name = {"directVolumeControl": "volume", "inputSourceControl": "inputSource", "muteControl": "mute"}.get(method)
        if name is None:
            return {"error": METHOD_NOT_FOUND}
        if name in params:
            self.states[name] = params[name]
        return {"result": {name: self.states[name]}}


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
