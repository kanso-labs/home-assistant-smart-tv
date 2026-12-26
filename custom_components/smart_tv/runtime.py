"""What one config entry holds while it is loaded."""

from dataclasses import dataclass

from aiohttp import ClientSession
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_ACCESS_TOKEN, CONF_HOST
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .const import CONF_FINGERPRINT
from .coordinator import TvStateCoordinator
from .line import async_line
from .samsung.ip_control import IpControlClient
from .samsung.rest import RestClient
from .session import create_ip_control_session

type SmartTvConfigEntry = ConfigEntry[SmartTvRuntime]


@dataclass
class SmartTvRuntime:
    """The conversations with one TV."""

    rest: RestClient
    ip_control: IpControlClient
    ip_control_session: ClientSession
    coordinator: TvStateCoordinator

    async def async_close(self) -> None:
        """Stop what is under way, and end every conversation."""
        await self.coordinator.async_close()
        await self.ip_control.close()
        await self.ip_control_session.close()


def create_runtime(hass: HomeAssistant, entry: SmartTvConfigEntry) -> SmartTvRuntime:
    """Build the clients for a config entry."""
    session = create_ip_control_session(hass)
    host = entry.data[CONF_HOST]
    rest = RestClient(async_get_clientsession(hass), host)
    ip_control = IpControlClient(
        session,
        host,
        fingerprint=bytes.fromhex(entry.data[CONF_FINGERPRINT]),
        token=entry.data[CONF_ACCESS_TOKEN],
        line=async_line(hass, str(entry.unique_id)),
    )
    return SmartTvRuntime(rest, ip_control, session, TvStateCoordinator(hass, entry, rest, ip_control))
