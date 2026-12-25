"""The TV's REST interface: plain HTTP on port 8001, with no pairing."""

from http import HTTPStatus

import aiohttp
from yarl import URL

from .errors import TvResponseError
from .models import ApplicationStatus, DeviceInfo
from .transport import Answer, exchange

REST_PORT = 8001

# The Q70C answers in milliseconds on its own network, on or in standby.
TIMEOUT = 3.0


class RestClient:
    """Reads what the TV says about itself, and about its applications."""

    def __init__(self, session: aiohttp.ClientSession, host: str, port: int = REST_PORT) -> None:
        """Talk to one TV, through a session that somebody else owns."""
        self._session = session
        self._root = URL.build(scheme="http", host=host, port=port, path="/api/v2/")

    async def read_device(self) -> DeviceInfo:
        """Read the TV's description of itself, its power state included."""
        answer = await self._request("GET", self._root)
        _check(answer)
        return DeviceInfo.from_answer(answer.json_object())

    # The three below are written from the protocol facts in issue #28 (section
    # 9.2) and are a hypothesis until V12 measures them on a live TV.

    async def read_application(self, app_id: str) -> ApplicationStatus | None:
        """Read an application's status; None if the TV does not know it."""
        answer = await self._request("GET", self._application(app_id))
        if answer.status == HTTPStatus.NOT_FOUND:
            return None
        _check(answer)
        return ApplicationStatus.from_answer(answer.json_object())

    async def launch_application(self, app_id: str) -> None:
        """Ask for an application to open.

        Some models accept this and do nothing, so whoever calls it reads the
        status afterwards.
        """
        _check(await self._request("POST", self._application(app_id)))

    async def close_application(self, app_id: str) -> None:
        """Ask for an application to close."""
        _check(await self._request("DELETE", self._application(app_id)))

    def _application(self, app_id: str) -> URL:
        return self._root / "applications" / app_id

    async def _request(self, method: str, url: URL) -> Answer:
        return await exchange(self._session, method, url, timeout=TIMEOUT)


def _check(answer: Answer) -> None:
    """Refuse an answer that HTTP itself calls a failure."""
    if not HTTPStatus.OK <= answer.status < HTTPStatus.MULTIPLE_CHOICES:
        raise TvResponseError(f"The TV answered with HTTP status {answer.status}")
