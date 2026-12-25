"""Other integrations that are set up for the same TV.

Two of them can get in each other's way: the TV may keep only one pairing, and it
is reported to take one IP Control connection at a time.
"""

from homeassistant.config_entries import SOURCE_IGNORE, ConfigEntry
from homeassistant.const import CONF_HOST, CONF_IP_ADDRESS, CONF_MAC
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import device_registry as dr
from homeassistant.loader import IntegrationNotFound, async_get_integration

from .const import DOMAIN


@callback
def async_other_entries(hass: HomeAssistant, *, host: str, mac: str | None, device_id: str) -> list[ConfigEntry]:
    """Config entries of other integrations that point at this TV.

    By its address, its MAC address or its ID, in what they store or in the device
    they registered. IDs are read as text: some integrations store numbers.
    """
    registered: set[str] = set()
    for device in dr.async_get(hass).devices:
        # Two parts each, as Home Assistant asks, but the registry takes any number.
        names = {str(part).lower() for identifier in device.identifiers for part in identifier[1:]}
        same_mac = mac is not None and (dr.CONNECTION_NETWORK_MAC, mac) in device.connections
        if same_mac or device_id in {name.removeprefix("uuid:") for name in names}:
            registered |= device.config_entries

    def points_here(entry: ConfigEntry) -> bool:
        stored_mac = entry.data.get(CONF_MAC)
        return (
            entry.entry_id in registered
            or host in (entry.data.get(CONF_HOST), entry.data.get(CONF_IP_ADDRESS))
            or (mac is not None and isinstance(stored_mac, str) and dr.format_mac(stored_mac) == mac)
            or str(entry.unique_id).lower().removeprefix("uuid:") == device_id
        )

    return [
        entry
        for entry in hass.config_entries.async_entries()
        if entry.domain != DOMAIN and entry.source != SOURCE_IGNORE and points_here(entry)
    ]


async def async_integration_names(hass: HomeAssistant, entries: list[ConfigEntry]) -> list[str]:
    """The names of the integrations that some config entries belong to."""
    names = set()
    for domain in {entry.domain for entry in entries}:
        try:
            names.add((await async_get_integration(hass, domain)).name)
        except IntegrationNotFound:
            names.add(domain)
    return sorted(names)
