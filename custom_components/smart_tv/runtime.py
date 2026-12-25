"""What one config entry holds while it is loaded."""

from dataclasses import dataclass

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_ACCESS_TOKEN, CONF_HOST
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .const import CONF_FINGERPRINT
from .coordinator import TvStateCoordinator
from .samsung.ip_control import IpControlClient
from .samsung.rest import RestClient

type SmartTvConfigEntry = ConfigEntry[SmartTvRuntime]


@dataclass
class SmartTvRuntime:
    """The conversations with one TV."""

    rest: RestClient
    ip_control: IpControlClient
    coordinator: TvStateCoordinator

    async def async_close(self) -> None:
        """Stop what is under way, and end every conversation."""
        await self.coordinator.async_close()
        await self.ip_control.close()


def create_runtime(hass: HomeAssistant, entry: SmartTvConfigEntry) -> SmartTvRuntime:
    """Build the clients for a config entry, on Home Assistant's own session."""
    # The TV's certificate is its own, so no authority can vouch for it. IP Control
    # accepts only the one whose fingerprint was stored at setup.
    session = async_get_clientsession(hass, verify_ssl=False)
    host = entry.data[CONF_HOST]
    rest = RestClient(session, host)
    ip_control = IpControlClient(
        session,
        host,
        fingerprint=bytes.fromhex(entry.data[CONF_FINGERPRINT]),
        token=entry.data[CONF_ACCESS_TOKEN],
    )
    return SmartTvRuntime(rest, ip_control, TvStateCoordinator(hass, entry, rest, ip_control))
