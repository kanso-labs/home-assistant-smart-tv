"""Reading the TV's answers."""

import json
from pathlib import Path
from typing import Any

import pytest

from custom_components.smart_tv.samsung.errors import TvResponseError
from custom_components.smart_tv.samsung.models import ApplicationStatus, DeviceInfo, PowerState
from tests.fakes.fake_tv import device_answer

FIXTURES = Path(__file__).parents[1] / "fixtures"


def load(path: Path) -> dict[str, Any]:
    """Read a fixture."""
    value = json.loads(path.read_text(encoding="utf-8"))
    assert isinstance(value, dict)
    return value


# Our own captures of the Q70C, one per state it was in.
@pytest.mark.parametrize("path", sorted(FIXTURES.glob("q70c/*-rest.json")), ids=lambda path: path.stem)
def test_q70c_answer(path: Path) -> None:
    """A real TV's answer parses, whatever the TV was doing."""
    capture = load(path)
    info = DeviceInfo.from_answer(capture["answer"])

    assert info.device_id == "00000000-0000-4000-8000-000000000001"
    assert info.name == "Smart TV"
    assert info.model_name == "QN65Q70CAGXZD"
    assert info.model == "23_PTML_QTV_T09"
    assert info.mac == "00:00:5e:00:53:01"
    assert info.is_tizen
    # After hours in standby this TV reports an empty string, not `standby`.
    assert info.power is (PowerState.STANDBY if capture["state"] == "standby" else PowerState.ON)
    assert info.raw is capture["answer"]


# Written by hand, each for one documented fact about TVs we do not own:
# - rest-no-power-state: only some models report `PowerState` (issue #28, section
#   9.2, 2026-12-22, from the documentation of Home Assistant's samsungtv).
# - rest-os-list: `OS` is a list on some models (issue #27, section 8.2,
#   2026-12-22).
# - rest-standby: `PowerState` reads `standby` in standby (issue #28, section 9.2,
#   2026-12-22; measured on the Q70C for the first minutes of standby).
@pytest.mark.parametrize(
    ("name", "device_id", "power"),
    [
        ("rest-no-power-state", "00000000-0000-4000-8000-000000000011", None),
        ("rest-os-list", "00000000-0000-4000-8000-000000000012", PowerState.ON),
        ("rest-standby", "00000000-0000-4000-8000-000000000013", PowerState.STANDBY),
    ],
)
def test_other_models(name: str, device_id: str, power: PowerState | None) -> None:
    """What differs on other models parses too."""
    info = DeviceInfo.from_answer(load(FIXTURES / "handwritten" / f"{name}.json"))
    assert info.device_id == device_id
    assert info.is_tizen
    assert info.power is power
    assert info.mac is None


@pytest.mark.parametrize(
    ("field", "value", "attribute", "expected"),
    [
        ("PowerState", "ON", "power", PowerState.ON),
        ("PowerState", "", "power", PowerState.STANDBY),
        ("PowerState", "dreaming", "power", None),
        ("PowerState", 1, "power", None),
        ("OS", "Linux", "is_tizen", False),
        ("OS", None, "is_tizen", False),
        ("name", "  ", "name", "Fake TV"),
        ("modelName", 7, "model_name", None),
        ("wifiMac", "00-00-5E-00-53-0A", "mac", "00:00:5e:00:53:0a"),
        ("wifiMac", "00:00:00:00:00:00", "mac", None),
        ("wifiMac", "none", "mac", None),
    ],
)
def test_odd_fields(field: str, value: object, attribute: str, expected: object) -> None:
    """A field that is missing or odd is not known, and breaks nothing else."""
    assert getattr(DeviceInfo.from_answer(device_answer(**{field: value})), attribute) == expected


@pytest.mark.parametrize(
    ("duid", "device", "top"),
    [
        ("uuid:0000-ABCD", "uuid:1", "uuid:2"),
        ("0000-abcd", None, None),
        (None, "uuid:0000-abcd", "uuid:2"),
        ("uuid:", "uuid:0000-abcd", "uuid:2"),
        (None, None, "uuid:0000-abcd"),
        (" ", "uuid: ", "uuid:0000-abcd"),
    ],
)
def test_device_id(duid: str | None, device: str | None, top: str | None) -> None:
    """The first of the three places that holds an ID counts, always spelled the same."""
    answer = {"device": {"duid": duid, "id": device}, "id": top}
    assert DeviceInfo.from_answer(answer).device_id == "0000-abcd"


def test_raw_answer_is_kept_whole() -> None:
    """The diagnostics get the answer as it came."""
    answer = device_answer()
    assert DeviceInfo.from_answer(answer).raw is answer


@pytest.mark.parametrize(
    "answer", [{"device": {"duid": "uuid:"}, "id": "uuid:"}, {}, {"device": "TV"}, {"device": {"name": "TV"}}]
)
def test_answer_without_a_device(answer: dict[str, Any]) -> None:
    """An answer that identifies no TV is an error."""
    with pytest.raises(TvResponseError):
        DeviceInfo.from_answer(answer)


def test_identifiers_stay_out_of_the_raw_repr() -> None:
    """The raw answer is not printed along with the model."""
    assert "udn" not in repr(DeviceInfo.from_answer(device_answer()))


def test_application() -> None:
    """An application's status parses, with its flags as JSON or as text."""
    status = ApplicationStatus.from_answer(
        {"id": "1", "name": "App", "running": True, "visible": "false", "version": "1.0"}
    )
    assert status == ApplicationStatus("1", "App", running=True, visible=False, version="1.0")


def test_application_with_odd_fields() -> None:
    """Unknown flags stay unknown; an answer that names nothing is an error."""
    assert ApplicationStatus.from_answer({"id": "1", "running": 3}) == ApplicationStatus("1", None, None, None, None)
    with pytest.raises(TvResponseError):
        ApplicationStatus.from_answer({"name": "App"})
