"""What to attach to a bug report: what the TV said last, with nothing private in it.

People publish this file. What a TV of another model puts into its answers is not
known, so a value is shown only when its field is on the list below. Of any other
field, the file has the name and the type.
"""

import json
import re
from collections.abc import Mapping
from datetime import datetime
from typing import Any

from homeassistant.components.diagnostics import REDACTED
from homeassistant.const import CONF_ACCESS_TOKEN, CONF_HOST, CONF_MAC, CONF_MODEL, CONF_MODEL_ID
from homeassistant.core import HomeAssistant
from homeassistant.loader import async_get_integration

from .const import CONF_FINGERPRINT, CONF_FIRMWARE, DOMAIN
from .coordinator import TvStateCoordinator
from .failures import key_for
from .media_player import INPUTS
from .neighbors import async_other_entries
from .power import PowerController
from .runtime import SmartTvConfigEntry
from .samsung.errors import TvCertificateError
from .samsung.ip_control import IpControlClient
from .samsung.rest import RestClient
from .samsung.traffic import Traffic

# Shown only when it is an input that we know: a person may have given it another name.
INPUT = "inputSource"

# The fields whose value is shown, exactly as the TV spells them, and what each is for.
# Nothing that a person can type, that names one TV or that says where it is.
SHOWN = {
    # In the entry.
    CONF_FIRMWARE: "bugs come and go with it",
    CONF_MODEL: "what the TV can do depends on it",
    CONF_MODEL_ID: "the platform, which several models share",
    # What REST answers.
    "FrameTVSupport": "The Frame is a line of its own",
    "OS": "only Tizen is supported",
    "PowerState": "half of the power state",
    "TokenAuthSupport": "whether the TV asks for permission",
    "modelName": "the model, as the TV names it",
    "networkType": "wired or wireless, for trouble with the network",
    "remote": "the version of the remote's interface",
    "resolution": "narrows the model down",
    "type": "that it is a TV at all",
    "version": "the version of REST",
    # What IP Control answers.
    "FWVersion": "the firmware, which REST does not say",
    INPUT: "the input",
    "modelID": "the platform, as IP Control names it",
    "mute": "whether the sound is off",
    "pictureMode": "in the same answer as the volume",
    "pictureSize": "in the same answer as the volume",
    "power": "the other half of the power state",
    "soundMode": "in the same answer as the volume",
    "speakerSelect": "the volume cannot be set on some outputs",
    "volume": "the volume",
}

# A text of JSON with one flag for each thing that the TV supports. Only flags are shown.
FLAGS = "isSupport"

# What REST answers about the TV itself: more fields, under the same rule.
DEVICE = "device"

TYPES = {bool: "true or false", dict: "object", float: "number", int: "number", list: "list", str: "text"}


async def async_get_config_entry_diagnostics(hass: HomeAssistant, entry: SmartTvConfigEntry) -> dict[str, Any]:
    """Describe a config entry and the conversations with its TV."""
    data: dict[str, Any] = {
        "entry": {"data": _shown(entry.data), "options": _shown(entry.options), "state": entry.state.value},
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
    safe: dict[str, Any] = _without(_secrets(entry), data)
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


def _shown(answer: Mapping[str, Any]) -> dict[str, Any]:
    """The fields of an answer, or of an entry, with the values that are known to be harmless."""
    return {name: _value(name, value) for name, value in answer.items()}


def _value(name: str, value: Any) -> Any:
    """One value, or its type."""
    if value is None or (name == INPUT and value in INPUTS.values()):
        return value
    if name in SHOWN and name != INPUT:
        if isinstance(value, bool | float | int | str):
            return value
        if isinstance(value, list):
            return [_value(name, item) for item in value]
    if name == DEVICE and isinstance(value, dict):
        return _shown(value)
    if name == FLAGS and (flags := _flags(value)) is not None:
        return flags
    return f"{REDACTED} ({TYPES[type(value)]})"


def _flags(value: Any) -> dict[str, Any] | None:
    """What the TV supports; None if it is not written as we know it."""
    try:
        flags = json.loads(value)
    except TypeError, ValueError:
        return None
    if not isinstance(flags, dict):
        return None
    return {
        name: flag if isinstance(flag, bool) or flag in ("true", "false") else _value("", flag)
        for name, flag in flags.items()
    }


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
        "last_answer": None if client.last_answer is None else _shown(client.last_answer),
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
        state = {None: "unknown", True: "answers", False: "no_answer"}[client.answers]
    if isinstance(client.fault, TvCertificateError):
        matches: bool | None = False
    else:
        matches = True if client.traffic.answered_at is not None else None
    return {
        **_traffic(client.traffic),
        "certificate_matches": matches,
        "last_answers": {method: _shown(answer) for method, answer in client.last_answers.items()},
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
    """What must not appear even in a field that is shown, whatever it is joined to."""
    host = entry.data[CONF_HOST]
    known = (entry.data[CONF_ACCESS_TOKEN], entry.data[CONF_FINGERPRINT], entry.unique_id, entry.data.get(CONF_MAC))
    # A TV may write each of these with other separators than ours, or with none.
    words = [r"[-:.]?".join(re.escape(char) for char in re.sub("[-:.]", "", word)) for word in known if word]
    if "." in host or ":" in host:
        # Any other, such as "tv", is a word that means nothing on its own.
        words.append(re.escape(host))
    return re.compile("|".join(words), re.IGNORECASE)


def _without(secrets: re.Pattern[str], value: Any) -> Any:
    """The same value, with every secret in any of its texts, names and numbers replaced."""
    if isinstance(value, str):
        return secrets.sub(REDACTED, value)
    if isinstance(value, Mapping):
        return {_without(secrets, key): _without(secrets, item) for key, item in value.items()}
    if isinstance(value, list):
        return [_without(secrets, item) for item in value]
    if isinstance(value, float | int) and secrets.search(str(value)):
        return REDACTED
    return value
