"""One HTTP exchange with the TV, with every failure turned into our own errors."""

import json
import ssl
from dataclasses import dataclass
from http import HTTPStatus
from typing import Any

import aiohttp
from aiohttp.abc import AbstractResolver
from yarl import URL

from .errors import TvCertificateError, TvConnectionError, TvRefusedError, TvResponseError, TvTimeoutError

# The largest answer seen on a real TV is under 2 KiB. Anything near this limit
# is not a TV's answer, and is not worth the memory.
MAX_BODY = 64 * 1024

# How long the connection itself may take: at most this, and always less than the
# whole exchange. Were they equal, aiohttp would report a connection that was never
# made as an answer that never came.
CONNECT_TIMEOUT = 3.0
CONNECT_SHARE = 0.8


@dataclass(frozen=True, slots=True)
class Answer:
    """An HTTP answer, read to its end."""

    status: int
    body: bytes

    def check_status(self) -> None:
        """Refuse an answer that HTTP itself does not call a success."""
        if not HTTPStatus.OK <= self.status < HTTPStatus.MULTIPLE_CHOICES:
            raise TvResponseError(f"The TV answered with HTTP status {self.status}")

    def json_object(self) -> dict[str, Any]:
        """The body as a JSON object, which is all a TV ever answers with."""
        try:
            value = json.loads(self.body)
        except ValueError:
            # Without a cause: the JSON error quotes what the TV sent.
            raise TvResponseError("The TV's answer is not JSON") from None
        if not isinstance(value, dict):
            raise TvResponseError("The TV's answer is not a JSON object")
        return value


def create_session(context: ssl.SSLContext, resolver: AbstractResolver | None = None) -> aiohttp.ClientSession:
    """A session that closes every connection after one answer; the caller closes it.

    A `Connection: close` header of ours would not do: aiohttp keeps a connection
    for 15 seconds unless the server's answer says otherwise, and the Q70C's does
    not (measured). Only the connector can be told.
    """
    return aiohttp.ClientSession(connector=aiohttp.TCPConnector(force_close=True, resolver=resolver, ssl=context))


async def exchange(
    session: aiohttp.ClientSession,
    method: str,
    url: URL,
    *,
    timeout: float,  # noqa: ASYNC109 (aiohttp enforces it, and tells connecting from waiting)
    headers: dict[str, str] | None = None,
    body: bytes | None = None,
    fingerprint: bytes | None = None,
) -> Answer:
    """Send one request and read its answer, or raise one of our errors.

    With a fingerprint, the TV's certificate must have that SHA-256. aiohttp checks
    it as part of connecting, before anything of the request is written.

    A redirect is never followed: no TV has a reason to send one, and the request
    may carry a token.
    """
    limits = aiohttp.ClientTimeout(total=timeout, connect=min(CONNECT_TIMEOUT, timeout * CONNECT_SHARE))
    certificate = aiohttp.Fingerprint(fingerprint) if fingerprint is not None else True
    try:
        async with session.request(
            method, url, data=body, headers=headers, timeout=limits, allow_redirects=False, ssl=certificate
        ) as response:
            return Answer(response.status, await _read(response.content))
    except aiohttp.ServerFingerprintMismatch as err:
        # First, because aiohttp counts it among the failed connections.
        raise TvCertificateError(err.got) from None
    except aiohttp.ConnectionTimeoutError as err:
        raise TvTimeoutError(sent=False) from err
    except TimeoutError as err:
        raise TvTimeoutError(sent=True) from err
    except aiohttp.ClientConnectorError as err:
        if isinstance(err.os_error, ConnectionRefusedError):
            raise TvRefusedError from err
        raise TvConnectionError("The TV could not be reached", sent=False) from err
    except aiohttp.ClientResponseError:
        # Not HTTP. Without a cause, again: this one quotes what the TV sent.
        raise TvResponseError("The TV's answer is not HTTP") from None
    except (aiohttp.ClientError, OSError) as err:
        # Without a cause: some of these quote what the TV sent.
        raise TvConnectionError(f"The connection to the TV broke off ({type(err).__name__})", sent=True) from None


async def _read(stream: aiohttp.StreamReader) -> bytes:
    """Read a body to its end, and give up on one that is too large."""
    body = bytearray()
    while chunk := await stream.readany():
        body += chunk
        if len(body) > MAX_BODY:
            raise TvResponseError("The TV's answer is too large")
    return bytes(body)
