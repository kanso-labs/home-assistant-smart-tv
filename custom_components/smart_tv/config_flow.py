"""The config flow for Smart TV.

Home Assistant imports this module before it sets up any config entry of the
integration, so it exists from the first entry on. It has no steps yet: adding
a TV from the interface comes with the flow itself, in milestone M1.
"""

from homeassistant.config_entries import ConfigFlow

from .const import DOMAIN


class SmartTvConfigFlow(ConfigFlow, domain=DOMAIN):
    """Add a Smart TV."""

    VERSION = 1
