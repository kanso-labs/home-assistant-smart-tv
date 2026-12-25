"""The session for IP Control, which Home Assistant's own cannot be."""

import socket

import aiohttp
from aiohttp.abc import AbstractResolver, ResolveResult
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.aiohttp_client import HomeAssistantTCPConnector, async_get_clientsession
from homeassistant.util.ssl import get_default_no_verify_context

from .samsung.transport import create_session


class _Resolver(AbstractResolver):
    """Finds hosts as Home Assistant's session does, names ending in `.local` included."""

    def __init__(self, hass: HomeAssistant) -> None:
        self._hass = hass

    async def resolve(
        self, host: str, port: int = 0, family: socket.AddressFamily = socket.AF_INET
    ) -> list[ResolveResult]:
        """The addresses of a host."""
        connector = async_get_clientsession(self._hass).connector
        assert isinstance(connector, HomeAssistantTCPConnector)
        found = await connector.async_resolve_host(host)
        return [ResolveResult(**{**address, "port": port}) for address in found]

    async def close(self) -> None:
        """Nothing of its own to close."""


@callback
def create_ip_control_session(hass: HomeAssistant) -> aiohttp.ClientSession:
    """A session that closes every connection after one answer. Whoever asks for it closes it.

    Home Assistant's sessions share connectors that keep connections open, and there
    is no other way to tell them not to. No authority can vouch for the TV's
    certificate, so it is not verified here: each request names its fingerprint.
    """
    return create_session(get_default_no_verify_context(), _Resolver(hass))
