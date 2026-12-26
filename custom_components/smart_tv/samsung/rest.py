"""The TV's REST interface: plain HTTP on port 8001, with no pairing."""

from collections.abc import Mapping
from http import HTTPStatus
from typing import Any

import aiohttp
from yarl import URL

from .models import ApplicationStatus, DeviceInfo
from .traffic import Traffic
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
        self.traffic = Traffic(port)
        # What the TV last said about itself, for the diagnostics.
        self.last_answer: Mapping[str, Any] | None = None

    async def read_device(
        self,
        timeout: float = TIMEOUT,  # noqa: ASYNC109 (one request's own limit)
    ) -> DeviceInfo:
        """Read the TV's description of itself, its power state included."""
        with self.traffic.request():
            answer = await exchange(self._session, "GET", self._root, timeout=timeout)
            answer.check_status()
            self.last_answer = answer.json_object()
            return DeviceInfo.from_answer(self.last_answer)

    # The three below are written from the protocol facts in issue #28 (section
    # 9.2) and are a hypothesis until V12 measures them on a live TV.

    async def read_application(self, app_id: str) -> ApplicationStatus | None:
        """Read an application's status; None if the TV does not know it."""
        answer = await self._request("GET", self._application(app_id))
        if answer.status == HTTPStatus.NOT_FOUND:
            return None
        answer.check_status()
        return ApplicationStatus.from_answer(answer.json_object())

    async def launch_application(self, app_id: str) -> None:
        """Ask for an application to open.

        Some models accept this and do nothing, so whoever calls it reads the
        status afterwards.
        """
        (await self._request("POST", self._application(app_id))).check_status()

    async def close_application(self, app_id: str) -> None:
        """Ask for an application to close."""
        (await self._request("DELETE", self._application(app_id))).check_status()

    def _application(self, app_id: str) -> URL:
        return self._root / "applications" / app_id

    async def _request(self, method: str, url: URL) -> Answer:
        return await exchange(self._session, method, url, timeout=TIMEOUT)
