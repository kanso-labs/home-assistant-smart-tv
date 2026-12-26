"""Constants for the Smart TV integration."""

from typing import Final

DOMAIN: Final = "smart_tv"

# In the config entry's data, beside Home Assistant's own names.
CONF_FINGERPRINT: Final = "fingerprint"
CONF_FIRMWARE: Final = "firmware"

# Beside the entry's data, when a reauthentication starts because of a certificate.
CONF_PRESENTED: Final = "presented_fingerprint"
