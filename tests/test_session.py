"""The session for IP Control."""

import ssl
from unittest.mock import patch

from aiohttp import TCPConnector
from aiohttp.abc import ResolveResult
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import HomeAssistantTCPConnector

from custom_components.smart_tv.session import create_ip_control_session


async def test_session(hass: HomeAssistant) -> None:
    """It keeps no connection, verifies no certificate, and finds hosts as Home Assistant does."""
    async with create_ip_control_session(hass) as session:
        connector = session.connector
        assert isinstance(connector, TCPConnector)
        assert connector.force_close
        assert isinstance(connector._ssl, ssl.SSLContext)
        assert connector._ssl.verify_mode is ssl.CERT_NONE
        found = ResolveResult(hostname="tv.example", host="192.0.2.1", port=0, family=2, proto=0, flags=0)
        with patch.object(HomeAssistantTCPConnector, "async_resolve_host", return_value=[found]) as resolve:
            assert await connector._resolve_host("tv.example", 1516) == [{**found, "port": 1516}]
        resolve.assert_awaited_once_with("tv.example")
