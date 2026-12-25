"""Typed, validated views of what the TV answers.

A value that is missing, or that is not what it should be, becomes None: these
TVs leave fields out from one model to the next, and "not known" is never taken
for "no". Only an answer that cannot be used at all is an error.
"""

import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any, Self

from .errors import TvResponseError

_MAC = re.compile(r"[0-9a-f]{2}(?::[0-9a-f]{2}){5}")
_NO_MAC = "00:00:00:00:00:00"


class PowerState(StrEnum):
    """Whether the TV is on."""

    ON = "on"
    STANDBY = "standby"


# What `device.PowerState` reads. The empty string is what the Q70C reports after
# a few hours in standby (measured; see V2 in docs/protocol.md).
_REST_POWER = {"on": PowerState.ON, "standby": PowerState.STANDBY, "": PowerState.STANDBY}


@dataclass(frozen=True, slots=True)
class DeviceInfo:
    """The TV's description of itself, from `GET /api/v2/`."""

    # The TV's UUID, without the `uuid:` it is written with.
    device_id: str
    # What the TV calls itself: the user can change it in the TV's menu.
    name: str | None
    # The full model name, such as QN65Q70CAGXZD.
    model_name: str | None
    # The platform's code name, such as 23_PTML_QTV_T09.
    model: str | None
    # The field is called wifiMac on wired TVs too.
    mac: str | None
    is_tizen: bool
    # None on a model that does not report it.
    power: PowerState | None
    # The answer as it came, for the diagnostics.
    raw: Mapping[str, Any] = field(compare=False, repr=False)

    @classmethod
    def from_answer(cls, answer: Mapping[str, Any]) -> Self:
        """Read the answer to `GET /api/v2/`."""
        device = answer.get("device")
        if not isinstance(device, dict):
            raise TvResponseError("The answer describes no device")
        device_id = _uuid(device.get("duid")) or _uuid(device.get("id")) or _uuid(answer.get("id"))
        if device_id is None:
            raise TvResponseError("The answer has no device ID")
        reported = device.get("PowerState")
        return cls(
            device_id=device_id,
            name=_text(device.get("name")) or _text(answer.get("name")),
            model_name=_text(device.get("modelName")),
            model=_text(device.get("model")),
            mac=_mac(device.get("wifiMac")),
            is_tizen=_names_tizen(device.get("OS")),
            power=_REST_POWER.get(reported.lower()) if isinstance(reported, str) else None,
            raw=answer,
        )


@dataclass(frozen=True, slots=True)
class ApplicationStatus:
    """An installed application, from `GET /api/v2/applications/<id>`."""

    app_id: str
    name: str | None
    running: bool | None
    visible: bool | None
    version: str | None

    @classmethod
    def from_answer(cls, answer: Mapping[str, Any]) -> Self:
        """Read the answer to `GET /api/v2/applications/<id>`."""
        app_id = _text(answer.get("id"))
        if app_id is None:
            raise TvResponseError("The answer names no application")
        return cls(
            app_id=app_id,
            name=_text(answer.get("name")),
            running=_flag(answer.get("running")),
            visible=_flag(answer.get("visible")),
            version=_text(answer.get("version")),
        )


@dataclass(frozen=True, slots=True)
class TvStates:
    """What `getTVStates` answers in one read."""

    volume: int | None
    muted: bool | None
    # The last input chosen. It stays while an app or the home screen covers it.
    input_source: str | None
    picture_mode: str | None
    picture_size: str | None
    sound_mode: str | None
    sound_output: str | None
    raw: Mapping[str, Any] = field(compare=False, repr=False)

    @classmethod
    def from_result(cls, result: Mapping[str, Any]) -> Self:
        """Read the result of `getTVStates`."""
        return cls(
            volume=_level(result.get("volume")),
            muted=_choice(result.get("mute"), {"muteOn": True, "muteOff": False}),
            input_source=_text(result.get("inputSource")),
            picture_mode=_text(result.get("pictureMode")),
            picture_size=_text(result.get("pictureSize")),
            sound_mode=_text(result.get("soundMode")),
            sound_output=_text(result.get("speakerSelect")),
            raw=result,
        )


@dataclass(frozen=True, slots=True)
class DeviceInformation:
    """What `getDeviceInformation` answers."""

    model_id: str | None
    firmware: str | None
    serial_number: str | None = field(repr=False)
    raw: Mapping[str, Any] = field(compare=False, repr=False)

    @classmethod
    def from_result(cls, result: Mapping[str, Any]) -> Self:
        """Read the result of `getDeviceInformation`."""
        return cls(
            model_id=_text(result.get("modelID")),
            firmware=_text(result.get("FWVersion")),
            serial_number=_text(result.get("serialNumber")),
            raw=result,
        )


def power_from_result(result: Mapping[str, Any]) -> PowerState:
    """Read the result of `powerControl`."""
    power = _choice(result.get("power"), {"powerOn": PowerState.ON, "powerOff": PowerState.STANDBY})
    if power is None:
        raise TvResponseError("The TV reported a power state that is not known")
    return power


def _choice[T](value: object, choices: Mapping[str, T]) -> T | None:
    """One of a few known words."""
    return choices.get(value) if isinstance(value, str) else None


def _level(value: object) -> int | None:
    """A volume from 0 to 100, as a number or as text."""
    if isinstance(value, bool) or not isinstance(value, int | str):
        return None
    try:
        level = int(value)
    except ValueError:
        return None
    return level if 0 <= level <= 100 else None


def _text(value: object) -> str | None:
    """A text with something in it."""
    return value.strip() or None if isinstance(value, str) else None


def _uuid(value: object) -> str | None:
    """The TV's UUID, in lower case and without the prefix it is written with."""
    text = _text(value)
    return text.lower().removeprefix("uuid:").strip() or None if text else None


def _flag(value: object) -> bool | None:
    """A yes or no, which REST writes as text in some places."""
    if isinstance(value, bool):
        return value
    return _choice(value, {"true": True, "false": False})


def _mac(value: object) -> str | None:
    """A MAC address in lower case, unless it is the empty one."""
    if not isinstance(value, str):
        return None
    mac = value.strip().lower().replace("-", ":")
    return mac if _MAC.fullmatch(mac) and mac != _NO_MAC else None


def _names_tizen(value: object) -> bool:
    """Whether `OS` names Tizen: a text on most models, a list on some."""
    names = value if isinstance(value, list) else [value]
    return any(isinstance(name, str) and name.lower() == "tizen" for name in names)
