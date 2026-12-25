"""What to attach to a bug report: what the TV said last, with nothing private in it."""

import re
from collections.abc import Mapping
from datetime import datetime
from typing import Any

from homeassistant.components.diagnostics import REDACTED, async_redact_data
from homeassistant.const import CONF_ACCESS_TOKEN, CONF_HOST, CONF_MAC
from homeassistant.core import HomeAssistant
from homeassistant.loader import async_get_integration

from .const import CONF_FINGERPRINT, DOMAIN
from .coordinator import TvStateCoordinator
from .failures import key_for
from .neighbors import async_other_entries
from .power import PowerController
from .runtime import SmartTvConfigEntry
from .samsung.errors import TvCertificateError
from .samsung.ip_control import IpControlClient
from .samsung.rest import RestClient
from .samsung.traffic import Traffic

# By name, wherever they appear: in the entry, and in what the TV answers.
TO_REDACT = {
    CONF_ACCESS_TOKEN,
    CONF_FINGERPRINT,
    CONF_HOST,
    CONF_MAC,
    "developerIP",
    "duid",
    "id",
    "ip",
    # The user's own name for the TV, often that of a room.
    "name",
    "serialNumber",
    "ssid",
    "udn",
    "uri",
    "wifiMac",
}


async def async_get_config_entry_diagnostics(hass: HomeAssistant, entry: SmartTvConfigEntry) -> dict[str, Any]:
    """Describe a config entry and the conversations with its TV."""
    data: dict[str, Any] = {
        "entry": {"data": dict(entry.data), "options": dict(entry.options), "state": entry.state.value},
        "other_integrations": _other_integrations(hass, entry),
        "version": str((await async_get_integration(hass, DOMAIN)).version),
    }
    # An entry that is disabled has nothing to say. One that waits to try again does.
    if (runtime := getattr(entry, "runtime_data", None)) is not None:
        data |= {
            "ip_control": _ip_control(runtime.ip_control),
            "poll": _poll(runtime.coordinator),
            "power": _power(runtime.coordinator.power),
            "rest": _rest(runtime.rest),
        }
    safe: dict[str, Any] = _without(_secrets(entry), async_redact_data(data, TO_REDACT))
    return safe


def _other_integrations(hass: HomeAssistant, entry: SmartTvConfigEntry) -> list[dict[str, Any]]:
    """Who else is set up for this TV, by domain and nothing more."""
    others = async_other_entries(
        hass, host=entry.data[CONF_HOST], mac=entry.data.get(CONF_MAC), device_id=str(entry.unique_id)
    )
    return [
        {"domain": other.domain, "enabled": other.disabled_by is None}
        for other in sorted(others, key=lambda other: other.domain)
    ]


def _traffic(traffic: Traffic) -> dict[str, Any]:
    return {
        "answered_at": _time(traffic.answered_at),
        "last_error": traffic.last_error,
        "last_error_at": _time(traffic.last_error_at),
        "port": traffic.port,
        "requests": traffic.requests,
        "timeouts": traffic.timeouts,
    }


def _rest(client: RestClient) -> dict[str, Any]:
    return {
        **_traffic(client.traffic),
        "last_answer": client.last_answer,
        "state": {None: "not_asked", True: "answers", False: "no_answer"}[client.traffic.answers],
    }


def _ip_control(client: IpControlClient) -> dict[str, Any]:
    if client.fault is not None:
        state = key_for(client.fault)
    elif client.is_starting:
        state = "tv_is_starting"
    elif client.is_paused:
        state = "paused"
    else:
        state = {None: "not_asked", True: "answers", False: "no_answer"}[client.answers]
    if isinstance(client.fault, TvCertificateError):
        matches: bool | None = False
    else:
        matches = True if client.traffic.answered_at is not None else None
    return {
        **_traffic(client.traffic),
        "certificate_matches": matches,
        "last_answers": dict(client.last_answers),
        "merged_reads": client.merged_reads,
        "methods": {
            method: {
                "last_error": record.last_error,
                "last_error_at": _time(record.last_error_at),
                "supported": record.supported,
            }
            for method, record in client.methods.items()
        },
        "pauses": client.pauses,
        "state": state,
    }


def _poll(coordinator: TvStateCoordinator) -> dict[str, Any]:
    error = coordinator.last_exception
    return {
        "last_error": getattr(error, "translation_key", None) or (type(error).__name__ if error else None),
        "succeeded": coordinator.last_update_success,
    }


def _power(power: PowerController) -> dict[str, Any]:
    return {
        "state": power.state.value,
        "transitions": [
            {"at": _time(change.at), "from": change.before.value, "to": change.after.value, "why": change.why.value}
            for change in power.changes
        ],
    }


def _time(time: datetime | None) -> str | None:
    return None if time is None else time.isoformat(timespec="seconds")


def _secrets(entry: SmartTvConfigEntry) -> re.Pattern[str]:
    """What must not appear under any name, for the fields that no model of ours has."""
    host, mac = entry.data[CONF_HOST], entry.data.get(CONF_MAC)
    known = {entry.data[CONF_ACCESS_TOKEN], entry.data[CONF_FINGERPRINT], entry.unique_id}
    if mac:
        known |= {mac, mac.replace(":", "-"), mac.replace(":", "")}
    if "." in host or ":" in host:
        # Any other, such as "tv", is a word that means nothing on its own.
        known.add(host)
    words = "|".join(re.escape(word) for word in sorted(filter(None, known), key=len, reverse=True))
    return re.compile(rf"(?<!\w)(?:{words})(?!\w)", re.IGNORECASE)


def _without(secrets: re.Pattern[str], value: Any) -> Any:
    """The same value, with every secret in any of its texts replaced."""
    if isinstance(value, str):
        return secrets.sub(REDACTED, value)
    if isinstance(value, Mapping):
        return {_without(secrets, key): _without(secrets, item) for key, item in value.items()}
    if isinstance(value, list):
        return [_without(secrets, item) for item in value]
    return value
