"""The capture script, against a fake TV: nothing here opens a socket.

The fake TV's answers are hand-written in the shapes the protocol notes in
issue #47 describe (REST `/api/v2/`, IP Control's JSON-RPC 2.0, both error
shapes). Identifiers in them are assembled at run time, so this file does not
trip the publication test, and so that each one is a value the sanitizer has
to catch.
"""

import argparse
import http.client
import json
import os
import ssl
import stat
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, ClassVar

import pytest

from scripts import capture

# Identifiers as a real TV would answer them, built so no literal is in the file.
HOST = ".".join(["192", "168", "1", "77"])
OTHER_IP = ".".join(["10", "0", "0", "9"])
MAC = ":".join(["a4", "30", "7a", "1c", "2d", "3e"])
OTHER_MAC = "-".join(["A4", "30", "7A", "1C", "2D", "3F"])
UUID = "-".join(["3f2c8a1e", "9b7d", "4c11", "a5e3", "0d6b2f9c4a71"])
SERIAL = "0" + "8XK3HCPR" + "900123"
TOKEN = "".join(["71", "40", "55", "93"])
TV_NAME = "Living" + " room TV"


def rest_answer() -> dict[str, Any]:
    """`GET /api/v2/` in the shape the protocol notes give."""
    return {
        "device": {
            "PowerState": "on",
            "duid": f"uuid:{UUID}",
            "firmwareVersion": "Unknown",
            "id": f"uuid:{UUID}",
            "ip": HOST,
            "model": "23_PONTUSM_QTV",
            "modelName": "QN55Q70CAGXZD",
            "name": TV_NAME,
            "networkType": "wired",
            "wifiMac": MAC,
        },
        "id": f"uuid:{UUID}",
        "isSupport": json.dumps({"remote_available": "true", "DMP_DRM_PLAYREADY": "false", "uuid": UUID}),
        "name": TV_NAME,
        "type": "Samsung SmartTV",
        "uri": f"http://{HOST}:8001/api/v2/",
        "version": "2.0.25",
    }


class FakeTv:
    """IP Control and REST, answering from memory and recording every call."""

    def __init__(self) -> None:
        self.methods: list[str] = []
        self.requests: list[dict[str, Any]] = []
        self.settings: dict[str, Any] = {"backlight": 20, "power": "powerOn"}
        self.rest_calls = 0
        self.id_as_text = False

    def post(self, body: bytes) -> bytes:
        request = json.loads(body)
        self.requests.append(request)
        method = request["method"]
        self.methods.append(method)
        params = request.get("params") or {}
        answer: dict[str, Any] = {"id": str(request["id"]) if self.id_as_text else request["id"], "jsonrpc": "2.0"}
        if method == capture.PAIRING_METHOD:
            answer["result"] = {"AccessToken": TOKEN}
        elif params.get("AccessToken") != TOKEN:
            answer["error"] = {"code": -32010, "message": "Unauthorized"}
        elif method == "powerControl":
            answer["result"] = {"power": self.settings["power"]}
        elif method == "getDeviceInformation":
            answer["result"] = {"FWVersion": "T-PTMDEUC-1250.0", "modelID": "QN55Q70C", "serialNumber": SERIAL}
        elif method == "getTVStates":
            answer["result"] = {"inputSource": "HDMI1", "mute": "muteOff", "volume": 12, "pictureMode": "Standard"}
        elif method == "backlightControl":
            if "backlight" in params:
                self.settings["backlight"] = params["backlight"]
            answer["result"] = {"backlight": self.settings["backlight"]}
        elif method == "soundModeControl":
            # The flat error shape some sets answer with.
            return json.dumps({"code": -32001, "id": request["id"], "message": "Not supported model"}).encode()
        else:
            answer["error"] = {"code": -32601, "data": f"{method} on {MAC}", "message": "Method not found"}
        return json.dumps(answer).encode()

    def get_json(self, path: str) -> Any:
        self.rest_calls += 1
        assert path == "/api/v2/"
        return rest_answer()


class Clock:
    """A clock that moves only when the script sleeps."""

    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.now += seconds


def make_context(
    tv: FakeTv, tmp_path: Path, token: str | None = TOKEN, answers: Iterator[str] | None = None, **kwargs: Any
) -> capture.Context:
    """A context wired to the fake TV, writing under tmp_path."""
    said: list[str] = []
    clock = Clock()
    replies = answers or iter(())
    context = capture.Context(
        host=HOST,
        token=token,
        out=tmp_path / "out",
        state_path=tmp_path / "state" / "state.json",
        allow_pairing=kwargs.pop("allow_pairing", False),
        token_file=kwargs.pop("token_file", None),
        get_json=kwargs.pop("get_json", tv.get_json),
        ip_control=capture.IpControl(tv.post, token, kwargs.pop("ip_allow_pairing", False)),
        sanitizer=capture.Sanitizer(secrets=[token] if token else [], hosts=[HOST]),
        port_answers=lambda host, port: port != 8002,
        ask=lambda prompt: next(replies),
        say=said.append,
        now=lambda: datetime(2026, 12, 23, 12, 0, tzinfo=UTC),
        clock=clock,
        sleep=clock.sleep,
        **kwargs,
    )
    context.said = said  # type: ignore[attr-defined]
    return context


def all_text(directory: Path) -> str:
    """Every file written under a directory, joined."""
    return "\n".join(path.read_text(encoding="utf-8") for path in sorted(directory.rglob("*.json")))


def assert_no_identifier(text: str) -> None:
    """None of the real values survives in a text."""
    for real in (HOST, OTHER_IP, MAC, OTHER_MAC, MAC.upper(), UUID, SERIAL, TOKEN, TV_NAME):
        assert real not in text


# --------------------------------------------------------------------------
# The sanitizer


def test_sanitizer_replaces_every_identifier_in_a_rest_answer() -> None:
    """No UUID, MAC, address, name or token survives, even in a nested string."""
    sanitizer = capture.Sanitizer(secrets=[TOKEN], hosts=[HOST])

    text = json.dumps(sanitizer.value(rest_answer()))

    assert_no_identifier(text)
    assert sanitizer.leftovers(text) == []
    clean = json.loads(text)
    assert clean["device"]["wifiMac"] == "00:00:5E:00:53:01"
    assert clean["device"]["id"] == "uuid:00000000-0000-4000-8000-000000000001"
    assert clean["device"]["name"] == capture.FAKE_NAME
    assert clean["uri"] == f"http://{capture.FAKE_HOST}:8001/api/v2/"
    assert "00000000-0000-4000-8000-000000000001" in clean["isSupport"]


def test_sanitizer_keeps_facts() -> None:
    """Model, power state, versions and settings are facts, and stay."""
    clean = capture.Sanitizer().value(rest_answer())

    assert clean["device"]["modelName"] == "QN55Q70CAGXZD"
    assert clean["device"]["PowerState"] == "on"
    assert clean["version"] == "2.0.25"
    assert capture.Sanitizer().value({"FWVersion": "1.2.3.4"}) == {"FWVersion": "1.2.3.4"}


def test_sanitizer_is_consistent() -> None:
    """One real value maps to one fake value; two real values to two."""
    sanitizer = capture.Sanitizer()

    clean = sanitizer.value({"a": MAC, "b": MAC.upper(), "c": OTHER_MAC, "d": HOST, "e": OTHER_IP, "f": HOST})

    assert clean["a"] == clean["b"] == "00:00:5E:00:53:01"
    assert clean["c"] == "00:00:5E:00:53:02"
    assert clean["d"] == clean["f"] == "192.0.2.1"
    assert clean["e"] == "192.0.2.2"


@pytest.mark.parametrize(
    ("key", "real"),
    [("serialNumber", SERIAL), ("AccessToken", TOKEN), ("token", TOKEN), ("ssid", "Home" + "Net"), ("name", TV_NAME)],
)
def test_sanitizer_replaces_values_by_key(key: str, real: str) -> None:
    """Serial numbers, tokens and names are replaced whatever they look like."""
    clean = capture.Sanitizer().value({"result": {key: real}})

    assert real not in json.dumps(clean)


@pytest.mark.parametrize("value", ["true", "false"])
def test_sanitizer_keeps_a_capability_flag(value: str) -> None:
    """A flag such as `TokenAuthSupport` says what the TV can do; its value is kept."""
    clean = capture.Sanitizer().value({"device": {"TokenAuthSupport": value}})

    assert clean == {"device": {"TokenAuthSupport": value}}


@pytest.mark.parametrize(("key", "real"), [("TokenAuthSupport", TOKEN), ("authSupported", "yes")])
def test_sanitizer_replaces_a_flag_key_that_holds_anything_else(key: str, real: str) -> None:
    """Under a flag-looking key, anything but "true" or "false" is still a secret."""
    clean = capture.Sanitizer().value({"device": {key: real}})

    assert clean == {"device": {key: capture.FAKE_TOKEN}}


def test_sanitizer_replaces_a_known_token_anywhere() -> None:
    """The token in use is replaced even inside an unrelated string."""
    clean = capture.Sanitizer(secrets=[TOKEN]).value({"message": f"bad token {TOKEN} given"})

    assert clean == {"message": f"bad token {capture.FAKE_TOKEN} given"}


def test_sanitizer_replaces_ipv6() -> None:
    """A link-local or global IPv6 address is replaced too."""
    real = "fe80::" + "1a2b:3c4d:5e6f:7a8b"

    clean = capture.Sanitizer().value({"ipv6": real})

    assert clean == {"ipv6": "2001:db8::1"}


def test_write_json_refuses_a_file_with_a_survivor(tmp_path: Path) -> None:
    """A record that still holds an address after sanitizing is not written."""
    path = tmp_path / "out.json"

    with pytest.raises(capture.CaptureError, match="survived"):
        capture.write_json(path, {"FWVersion": OTHER_IP}, capture.Sanitizer())

    assert not path.exists()


def test_write_json_writes_sorted_sanitized_json(tmp_path: Path) -> None:
    """What is written is the sanitized record, with sorted keys."""
    path = capture.write_json(tmp_path / "a" / "out.json", {"b": MAC, "a": 1}, capture.Sanitizer())

    assert path.read_text(encoding="utf-8") == '{\n  "a": 1,\n  "b": "00:00:5E:00:53:01"\n}\n'


# --------------------------------------------------------------------------
# IP Control


def test_call_sends_the_token_in_a_json_rpc_request() -> None:
    """A read is the method with only the token, in JSON-RPC 2.0."""
    tv = FakeTv()

    answer = capture.IpControl(tv.post, TOKEN).call("powerControl")

    assert tv.requests == [{"id": 1, "jsonrpc": "2.0", "method": "powerControl", "params": {"AccessToken": TOKEN}}]
    assert answer.result == {"power": "powerOn"}
    assert answer.error is None


def test_call_accepts_an_id_answered_as_text() -> None:
    """Some sets answer the id as a string; it is compared as text."""
    tv = FakeTv()
    tv.id_as_text = True

    assert capture.IpControl(tv.post, TOKEN).call("powerControl").result == {"power": "powerOn"}


def test_call_refuses_another_requests_id() -> None:
    """An answer to another request is not taken for this one."""
    client = capture.IpControl(lambda body: b'{"id": 99, "result": {}}', TOKEN)

    with pytest.raises(capture.CaptureError, match="id"):
        client.call("powerControl")


@pytest.mark.parametrize("raw", [b"not json", b"[1, 2]"])
def test_call_refuses_an_answer_that_is_not_an_object(raw: bytes) -> None:
    """Only a JSON object is an answer."""
    with pytest.raises(capture.CaptureError):
        capture.IpControl(lambda body: raw, TOKEN).call("powerControl")


def test_both_error_shapes_are_parsed() -> None:
    """The JSON-RPC error object and the flat code and message both read."""
    client = capture.IpControl(FakeTv().post, TOKEN)

    assert client.call("getVideoStates").error == {
        "code": -32601,
        "data": f"getVideoStates on {MAC}",
        "message": "Method not found",
    }
    assert client.call("soundModeControl").error == {"code": -32001, "data": None, "message": "Not supported model"}


def test_call_without_a_token_sends_nothing() -> None:
    """No token, no request."""
    tv = FakeTv()

    with pytest.raises(capture.CaptureError, match="token"):
        capture.IpControl(tv.post, None).call("powerControl")

    assert tv.methods == []


def test_call_never_pairs() -> None:
    """The pairing method cannot be reached through call()."""
    tv = FakeTv()

    with pytest.raises(capture.CaptureError):
        capture.IpControl(tv.post, TOKEN, allow_pairing=True).call(capture.PAIRING_METHOD)

    assert tv.methods == []


def test_pair_needs_the_explicit_option() -> None:
    """Without allow_pairing, pair() sends nothing at all."""
    tv = FakeTv()

    with pytest.raises(capture.CaptureError, match="--allow-pairing"):
        capture.IpControl(tv.post, None).pair()

    assert tv.methods == []


def test_pair_with_the_option_returns_the_token() -> None:
    """With allow_pairing, the method is sent without params."""
    tv = FakeTv()

    assert capture.IpControl(tv.post, None, allow_pairing=True).pair() == TOKEN
    assert tv.requests == [{"id": 1, "jsonrpc": "2.0", "method": capture.PAIRING_METHOD}]


def test_pair_fails_without_a_token_in_the_answer() -> None:
    """A refusal is reported, not stored."""
    client = capture.IpControl(lambda body: b'{"id": 1, "error": {"code": -32011}}', None, allow_pairing=True)

    with pytest.raises(capture.CaptureError, match="-32011"):
        client.pair()


# --------------------------------------------------------------------------
# Commands


def test_read_writes_one_sanitized_file_per_answer(tmp_path: Path) -> None:
    """The REST answer and every read, each in its own file, all sanitized."""
    tv = FakeTv()
    context = make_context(tv, tmp_path)

    written = capture.command_read(context, "home")

    assert len(written) == 1 + len(capture.READS)
    assert tv.methods.count(capture.PAIRING_METHOD) == 0
    assert all(method in tv.methods for method in capture.READS)
    text = all_text(context.out)
    assert_no_identifier(text)
    info = json.loads((context.out / "home-getDeviceInformation.json").read_text(encoding="utf-8"))
    assert info["firmware"] == "T-PTMDEUC-1250.0"
    assert info["state"] == "home"
    assert info["captured"] == "2026-12-23T12:00:00+00:00"
    assert info["params"] == {"AccessToken": capture.FAKE_TOKEN}
    assert info["result"]["serialNumber"] == "SERIAL0001"


def test_read_without_a_token_stores_only_rest(tmp_path: Path) -> None:
    """With no token, nothing is sent to IP Control."""
    tv = FakeTv()
    context = make_context(tv, tmp_path, token=None)

    written = capture.command_read(context, "standby")

    assert [path.name for path in written] == ["standby-rest.json"]
    assert tv.methods == []


def test_read_records_an_unreachable_rest_port(tmp_path: Path) -> None:
    """A REST port that does not answer is recorded, not fatal."""
    tv = FakeTv()
    context = make_context(tv, tmp_path, token=None)

    def refuse(path: str) -> Any:
        raise ConnectionRefusedError

    context.get_json = refuse

    capture.command_read(context, "standby")

    rest = json.loads((context.out / "standby-rest.json").read_text(encoding="utf-8"))
    assert rest["answer"] == {"unreachable": "ConnectionRefusedError"}


def test_power_capture_only_reads(tmp_path: Path) -> None:
    """Once a second, REST, ports and the power read; never a command."""
    tv = FakeTv()
    context = make_context(tv, tmp_path)

    path = capture.command_power(context, 3, "test")

    record = json.loads(path.read_text(encoding="utf-8"))
    assert [sample["t"] for sample in record["samples"]] == [0.0, 1.0, 2.0]
    assert record["samples"][0]["rest_power"] == "on"
    assert record["samples"][0]["ip_power"] == "powerOn"
    assert record["samples"][0]["ports"] == {"8001": True, "8002": False, "1516": True, "9197": True, "8080": True}
    assert set(tv.methods) == {"powerControl"}
    assert all(request["params"] == {"AccessToken": TOKEN} for request in tv.requests)


def test_power_capture_survives_a_silent_tv(tmp_path: Path) -> None:
    """Errors from a TV in standby are samples, not failures."""
    tv = FakeTv()

    def drop(body: bytes) -> bytes:
        raise ConnectionResetError

    def refuse(path: str) -> Any:
        raise TimeoutError

    context = make_context(tv, tmp_path, get_json=refuse)
    context.ip_control = capture.IpControl(drop, TOKEN)

    record = json.loads(capture.command_power(context, 1, "silent").read_text(encoding="utf-8"))

    assert record["samples"] == [
        {
            "ip_error": "ConnectionResetError",
            "ip_power": None,
            "ports": {"8001": True, "8002": False, "1516": True, "9197": True, "8080": True},
            "rest_error": "TimeoutError",
            "rest_power": None,
            "t": 0.0,
        }
    ]


def test_power_capture_writes_on_interrupt(tmp_path: Path) -> None:
    """Ctrl-C ends an open-ended capture and keeps what was recorded."""
    tv = FakeTv()
    context = make_context(tv, tmp_path)
    ticks = iter(range(100))

    def sleep(seconds: float) -> None:
        if next(ticks) == 64:
            raise KeyboardInterrupt

    context.sleep = sleep
    context.clock = lambda: 0.0

    record = json.loads(capture.command_power(context, None, "night").read_text(encoding="utf-8"))

    assert len(record["samples"]) == 65


def test_power_capture_records_a_broken_answer(tmp_path: Path) -> None:
    """An answer cut off halfway is an HTTPException, not an OSError, and is a sample too."""
    tv = FakeTv()

    def cut(body: bytes) -> bytes:
        raise http.client.IncompleteRead(b"{")

    def garble(path: str) -> Any:
        raise http.client.BadStatusLine("")

    context = make_context(tv, tmp_path, get_json=garble)
    context.ip_control = capture.IpControl(cut, TOKEN)

    record = json.loads(capture.command_power(context, 2, "broken").read_text(encoding="utf-8"))

    assert [(s["rest_error"], s["ip_error"]) for s in record["samples"]] == [("BadStatusLine", "IncompleteRead")] * 2


def test_power_capture_writes_what_it_has_on_any_failure(tmp_path: Path) -> None:
    """A failure the run does not expect is reported, after the samples so far are written."""
    tv = FakeTv()
    context = make_context(tv, tmp_path)
    calls = 0

    def ports(host: str, port: int) -> bool:
        nonlocal calls
        calls += 1
        if calls > 5 * len(capture.PROBED_PORTS):
            raise RuntimeError
        return True

    context.port_answers = ports

    with pytest.raises(RuntimeError):
        capture.command_power(context, None, "night")

    record = json.loads((context.out / "power-night.json").read_text(encoding="utf-8"))
    assert len(record["samples"]) == 5


def test_read_goes_on_after_a_broken_answer(tmp_path: Path) -> None:
    """A read that fails is recorded in its own file, and the other reads still run."""
    tv = FakeTv()

    def garble(path: str) -> Any:
        raise http.client.BadStatusLine("")

    def flaky(body: bytes) -> bytes:
        if json.loads(body)["method"] in {"getDeviceInformation", "contrastControl"}:
            raise http.client.IncompleteRead(b"{")
        return tv.post(body)

    context = make_context(tv, tmp_path, get_json=garble)
    context.ip_control = capture.IpControl(flaky, TOKEN)

    written = capture.command_read(context, "home")

    assert len(written) == 1 + len(capture.READS)
    rest = json.loads((context.out / "home-rest.json").read_text(encoding="utf-8"))
    assert rest["answer"] == {"unreachable": "BadStatusLine"}
    contrast = json.loads((context.out / "home-contrastControl.json").read_text(encoding="utf-8"))
    assert contrast["unreachable"] == "IncompleteRead"
    assert contrast["firmware"] is None
    assert contrast["firmware_error"] == "IncompleteRead"
    backlight = json.loads((context.out / "home-backlightControl.json").read_text(encoding="utf-8"))
    assert backlight["result"] == {"backlight": 20}


def test_certs_records_only_whether_a_fingerprint_changed(tmp_path: Path) -> None:
    """The fingerprint goes to the state file; the capture holds only changes."""
    tv = FakeTv()
    prints = iter(["aa", "bb", "aa", "bb", "cc", "bb"])
    context = make_context(tv, tmp_path, fingerprint_of=lambda host, port: next(prints))

    first = json.loads(capture.command_certs(context).read_text(encoding="utf-8"))
    second = json.loads(capture.command_certs(context).read_text(encoding="utf-8"))
    third = json.loads(capture.command_certs(context).read_text(encoding="utf-8"))

    assert first["ports"]["1516"] == {"changed": False, "first_seen": True}
    assert second["ports"]["1516"] == {"changed": False, "first_seen": False}
    assert third["ports"] == {
        "1516": {"changed": True, "first_seen": False},
        "8002": {"changed": False, "first_seen": False},
    }
    state = json.loads(context.state_path.read_text(encoding="utf-8"))
    assert state["fingerprints"][f"{HOST}:1516"] == "cc"
    assert stat.S_IMODE(context.state_path.stat().st_mode) == 0o600
    assert "cc" not in all_text(context.out)


def test_certs_records_an_unreachable_port(tmp_path: Path) -> None:
    """A TLS port that does not answer is recorded as such."""

    def refuse(host: str, port: int) -> str:
        raise ConnectionRefusedError

    context = make_context(FakeTv(), tmp_path, fingerprint_of=refuse)

    record = json.loads(capture.command_certs(context).read_text(encoding="utf-8"))

    assert record["ports"]["8002"] == {"unreachable": "ConnectionRefusedError"}


def test_probe_reads_writes_reads_restores_and_reads(tmp_path: Path) -> None:
    """The five steps, in order, with the original restored."""
    tv = FakeTv()
    # One answer only: the restore never asks.
    context = make_context(tv, tmp_path, answers=iter(["y"]))

    path = capture.command_probe(context, "backlightControl", "backlight", "21", "home")

    record = json.loads(path.read_text(encoding="utf-8"))
    assert [step["step"] for step in record["steps"]] == [
        "read original",
        "write",
        "read back",
        "restore",
        "read again",
    ]
    assert record["steps"][1]["params"] == {"AccessToken": capture.FAKE_TOKEN, "backlight": 21}
    assert record["steps"][2]["result"] == {"backlight": 21}
    assert record["steps"][3]["params"]["backlight"] == 20
    assert record["restored"] is True
    assert tv.settings["backlight"] == 20


def test_probe_declined_changes_nothing(tmp_path: Path) -> None:
    """Answering no to the write sends no write."""
    tv = FakeTv()
    context = make_context(tv, tmp_path, answers=iter(["n"]))

    record = json.loads(
        capture.command_probe(context, "backlightControl", "backlight", "21", "home").read_text(encoding="utf-8")
    )

    assert [step["step"] for step in record["steps"]] == ["read original", "declined"]
    assert all(set(request["params"]) == {"AccessToken"} for request in tv.requests)


def test_probe_warns_when_the_original_does_not_come_back(tmp_path: Path) -> None:
    """A setting that does not read back the original is reported."""
    tv = FakeTv()
    original_post = tv.post

    def stuck(body: bytes) -> bytes:
        request = json.loads(body)
        if request["params"].get("backlight") == 20:
            request["params"]["backlight"] = 19
        return original_post(json.dumps(request).encode())

    context = make_context(tv, tmp_path, answers=iter(["y"]))
    context.ip_control = capture.IpControl(stuck, TOKEN)

    with pytest.raises(capture.CaptureError, match="by hand"):
        capture.command_probe(context, "backlightControl", "backlight", "21", "home")

    record = json.loads((context.out / "home-probe-backlightControl.json").read_text(encoding="utf-8"))
    assert record["restored"] is False
    assert any(line.startswith("Warning:") for line in context.said)  # type: ignore[attr-defined]


@pytest.mark.parametrize(("method", "param"), [("powerControl", "volume"), (capture.PAIRING_METHOD, "x")])
def test_probe_refuses_what_it_cannot_restore(tmp_path: Path, method: str, param: str) -> None:
    """No original value, or the pairing method: nothing is written."""
    tv = FakeTv()
    context = make_context(tv, tmp_path, answers=iter(["y"]))

    with pytest.raises(capture.CaptureError):
        capture.command_probe(context, method, param, "1", "home")

    assert capture.PAIRING_METHOD not in tv.methods
    assert all(set(request["params"]) == {"AccessToken"} for request in tv.requests)


def test_pair_stores_the_token_without_printing_it(tmp_path: Path) -> None:
    """The new token goes to the token file, readable by its owner only."""
    tv = FakeTv()
    token_file = tmp_path / "secret" / "token"
    context = make_context(tv, tmp_path, token=None, allow_pairing=True, ip_allow_pairing=True, token_file=token_file)

    capture.command_pair(context)

    assert token_file.read_text(encoding="utf-8") == TOKEN + "\n"
    assert stat.S_IMODE(token_file.stat().st_mode) == 0o600
    assert not any(TOKEN in line for line in context.said)  # type: ignore[attr-defined]


def test_pair_needs_a_token_file(tmp_path: Path) -> None:
    """Without somewhere to store it, pairing does not start."""
    tv = FakeTv()
    context = make_context(tv, tmp_path, token=None, allow_pairing=True, ip_allow_pairing=True)

    with pytest.raises(capture.CaptureError, match="--token-file"):
        capture.command_pair(context)

    assert tv.methods == []


# --------------------------------------------------------------------------
# The command line


def run_main(tmp_path: Path, tv: FakeTv, *argv: str, token: str | None = TOKEN) -> int:
    """main() with the fake TV in place of sockets."""

    def fake(arguments: argparse.Namespace, environ: dict[str, str]) -> capture.Context:
        return make_context(
            tv,
            tmp_path,
            token=token,
            allow_pairing=arguments.allow_pairing,
            ip_allow_pairing=arguments.allow_pairing,
            token_file=tmp_path / "secret" / "token",
            fingerprint_of=lambda host, port: "aa",
            answers=iter(["n"]),
        )

    return capture.main(list(argv), {}, fake)


def test_main_does_not_pair_without_the_option(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """`pair` alone is refused before anything reaches the TV."""
    tv = FakeTv()

    assert run_main(tmp_path, tv, "pair", token=None) == 2

    assert tv.methods == []
    assert "--allow-pairing" in capsys.readouterr().err


def test_main_pairs_with_the_option(tmp_path: Path) -> None:
    """`--allow-pairing pair` sends the pairing method, once."""
    tv = FakeTv()

    assert run_main(tmp_path, tv, "--allow-pairing", "pair", token=None) == 0

    assert tv.methods == [capture.PAIRING_METHOD]


@pytest.mark.parametrize(
    "argv",
    [
        ("--allow-pairing", "read", "--state", "home"),
        ("--allow-pairing", "power", "--duration", "2"),
        ("--allow-pairing", "certs"),
        ("--allow-pairing", "probe", "backlightControl", "backlight", "21", "--state", "home"),
    ],
)
def test_no_other_command_pairs(tmp_path: Path, argv: tuple[str, ...]) -> None:
    """Even with the option, only `pair` sends the pairing method."""
    tv = FakeTv()

    assert run_main(tmp_path, tv, *argv) == 0

    assert capture.PAIRING_METHOD not in tv.methods


def test_main_reports_a_refusal(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """A CaptureError ends the run with status 2 and a message."""
    tv = FakeTv()

    assert run_main(tmp_path, tv, "probe", "powerControl", "volume", "1", "--state", "home") == 2

    assert "did not report volume" in capsys.readouterr().err


def namespace(command: str = "read", **values: Any) -> argparse.Namespace:
    """Parsed arguments, as the command line would give them."""
    defaults = {
        "allow_pairing": False,
        "host": HOST,
        "out": Path("out"),
        "state_file": Path("/nonexistent/state.json"),
        "token_file": None,
    }
    return argparse.Namespace(command=command, **{**defaults, **values})


def test_build_context_needs_a_host() -> None:
    """There is no default address."""
    with pytest.raises(capture.CaptureError, match="--host"):
        capture.build_context(namespace(host=None), {})


def test_build_context_sends_a_token_only_to_a_known_certificate(tmp_path: Path) -> None:
    """With a token and no recorded fingerprint, only `certs` may run."""
    environ = {"SMART_TV_TOKEN": TOKEN}
    state = tmp_path / "state.json"

    with pytest.raises(capture.CaptureError, match="certs"):
        capture.build_context(namespace(state_file=state), environ)

    assert capture.build_context(namespace("certs", state_file=state), environ).token == TOKEN
    capture.save_state(state, {"fingerprints": {f"{HOST}:1516": "aa"}})
    context = capture.build_context(namespace(state_file=state), environ)
    assert context.sanitizer.secrets == [TOKEN]
    assert context.sanitizer.hosts == [HOST]


def test_build_context_reads_the_token_file_from_the_environment(tmp_path: Path) -> None:
    """SMART_TV_TOKEN_FILE names the file when --token-file is not given."""
    token_file = tmp_path / "token"
    token_file.write_text(TOKEN + "\n", encoding="utf-8")
    state = tmp_path / "state.json"
    capture.save_state(state, {"fingerprints": {f"{HOST}:1516": "aa"}})

    context = capture.build_context(namespace(state_file=state), {"SMART_TV_TOKEN_FILE": str(token_file)})

    assert context.token == TOKEN
    assert context.token_file == token_file


def test_token_file_inside_the_repository_is_refused() -> None:
    """A token is never read from a file Git could track."""
    with pytest.raises(capture.CaptureError, match="outside the repository"):
        capture.read_token(capture.REPOSITORY / "token.txt", {})


def test_token_sources(tmp_path: Path) -> None:
    """The file wins over the environment; a missing or empty file is no token."""
    token_file = tmp_path / "token"
    environ = {"SMART_TV_TOKEN": "from-environment"}

    assert capture.read_token(token_file, environ) is None
    token_file.write_text("\n", encoding="utf-8")
    assert capture.read_token(token_file, environ) is None
    token_file.write_text(TOKEN + "\n", encoding="utf-8")
    assert capture.read_token(token_file, environ) == TOKEN
    assert capture.read_token(None, environ) == "from-environment"
    assert capture.read_token(None, {}) is None


def test_state_file_that_is_not_an_object_is_empty(tmp_path: Path) -> None:
    """A damaged state file is treated as no state."""
    path = tmp_path / "state.json"
    path.write_text("[]", encoding="utf-8")

    assert capture.load_state(path) == {}
    assert capture.known_fingerprint({}, HOST, 1516) is None


def test_fingerprint_is_sha256_hex() -> None:
    """The fingerprint is the SHA-256 of the DER bytes, in hex."""
    assert capture.fingerprint(b"") == "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"


# --------------------------------------------------------------------------
# The transports, with http.client replaced: the test harness blocks sockets.


class FakeSslSocket(ssl.SSLSocket):
    """A TLS socket that presents a given certificate and nothing else."""

    der = b"certificate"

    def getpeercert(self, binary_form: bool = False) -> Any:
        return self.der


class FakeResponse:
    def __init__(self, status: int, body: bytes) -> None:
        self.status = status
        self.body = body

    def read(self, limit: int) -> bytes:
        return self.body[:limit]


class FakeConnection:
    """http.client's connection, recording what would have been sent."""

    sent: ClassVar[list[tuple[str, str, Any]]] = []
    status = 200
    body = b'{"id": 1, "result": {}}'
    tls = True

    def __init__(self, host: str, port: int, timeout: float, context: Any = None) -> None:
        self.sock: Any = None

    def connect(self) -> None:
        self.sock = FakeSslSocket.__new__(FakeSslSocket) if self.tls else object()

    def request(self, method: str, path: str, body: Any = None, headers: Any = None) -> None:
        FakeConnection.sent.append((method, path, headers))

    def getresponse(self) -> FakeResponse:
        return FakeResponse(self.status, self.body)

    def close(self) -> None:
        pass


@pytest.fixture
def connections(monkeypatch: pytest.MonkeyPatch) -> type[FakeConnection]:
    """http.client's connections replaced by the recording fake."""
    FakeConnection.sent = []
    FakeConnection.status = 200
    FakeConnection.tls = True
    monkeypatch.setattr(http.client, "HTTPSConnection", FakeConnection)
    monkeypatch.setattr(http.client, "HTTPConnection", FakeConnection)
    return FakeConnection


def test_https_post_sends_to_the_known_certificate(connections: type[FakeConnection]) -> None:
    """With the recorded fingerprint, the request goes out with JSON headers."""
    post = capture.https_post(HOST, 1516, capture.fingerprint(FakeSslSocket.der))

    assert post(b"{}") == b'{"id": 1, "result": {}}'
    assert connections.sent == [("POST", "/", {"Accept": "application/json", "Content-Type": "application/json"})]


def test_https_post_sends_nothing_to_another_certificate(connections: type[FakeConnection]) -> None:
    """A different certificate stops the request, and the token with it."""
    post = capture.https_post(HOST, 1516, capture.fingerprint(b"another certificate"))

    with pytest.raises(capture.CaptureError, match="different certificate"):
        post(b"{}")

    assert connections.sent == []


def test_https_post_sends_nothing_without_tls(connections: type[FakeConnection]) -> None:
    """A connection that did not set up TLS is not used."""
    connections.tls = False

    with pytest.raises(capture.CaptureError, match="TLS"):
        capture.https_post(HOST, 1516, None)(b"{}")

    assert connections.sent == []


def test_http_get_json(connections: type[FakeConnection]) -> None:
    """A 200 answer is decoded; any other status is an error."""
    get = capture.http_get_json(HOST)

    assert get("/api/v2/") == {"id": 1, "result": {}}
    connections.status = 404
    with pytest.raises(capture.CaptureError, match="404"):
        get("/api/v2/")


# --------------------------------------------------------------------------
# Review of PR #108: each of these failed before its fix.

BARE_MAC = "".join(["a4", "30", "b1", "0c", "11", "22"])
DOTTED_MAC = ".".join(["a430", "b10c", "1122"])
DASHED_MAC = "-".join(["a4", "30", "b1", "0c", "11", "22"])
SLASHY_TOKEN = "Ab3d" + "Ef9hIj+kL/mn"
NAMED_HOST = "Samsung-TV" + ".lan"


@pytest.mark.parametrize(
    "record",
    [
        {"x": BARE_MAC},
        {"bt": BARE_MAC.upper()},
        {"x": DOTTED_MAC},
        {"x": DASHED_MAC},
        {"url": "https://h/?t=" + "Ab3dEf9hIj%2BkL%2Fmn"},
        {"url": "https://h/?t=" + "Ab3dEf9hIj%2bkL%2fmn"},
        {"text": SLASHY_TOKEN.upper()},
        {"header": "Host: " + NAMED_HOST.lower() + ":8001"},
        {"access_token": "zzzz" + "zzzzzzzz"},
        {"token": "zz" + "zzzzzz"},
        {"Authorization": "Bearer " + "zzzzzzzz"},
        {"SerialNo": "Z" + "9A8B7C6"},
        {"serial_number": "Z" + "9A8B7C6"},
        {"SERIALNUMBER": "Z" + "9A8B7C6"},
        {"duid": "abc" + "123"},
        {"UUID": "abc" + "123"},
        {"BSSID": "zz" + "zz"},
    ],
)
def test_sanitizer_catches_identifier_variants(tmp_path: Path, record: dict[str, str]) -> None:
    """No variant of an identifier, or value under a sensitive key, is written."""
    sanitizer = capture.Sanitizer(secrets=[SLASHY_TOKEN], hosts=[NAMED_HOST])

    text = capture.write_json(tmp_path / "out.json", record, sanitizer).read_text(encoding="utf-8")

    for real in record.values():
        assert real not in text
        assert real.lower() not in text.lower()
    assert sanitizer.leftovers(text) == []


@pytest.mark.parametrize(
    "survivor",
    [
        BARE_MAC,
        BARE_MAC.upper(),
        DOTTED_MAC,
        DASHED_MAC.upper(),
        "fe80::" + "1a2b:3c4d:5e6f:7a8b",
        SLASHY_TOKEN.lower(),
        "Ab3dEf9hIj%2BkL%2Fmn",
        "Ab3dEf9hIj+kL\\/mn",
        NAMED_HOST.upper(),
    ],
)
def test_leftovers_finds_every_variant(survivor: str) -> None:
    """The survivor check looks for everything the sanitizer replaces."""
    sanitizer = capture.Sanitizer(secrets=[SLASHY_TOKEN], hosts=[NAMED_HOST])

    assert sanitizer.leftovers(f'{{"x": "{survivor}"}}') != []


def test_leftovers_passes_the_fake_values() -> None:
    """The sanitizer's own output is not a survivor."""
    sanitizer = capture.Sanitizer(secrets=[SLASHY_TOKEN], hosts=[NAMED_HOST])
    record = {"a": BARE_MAC, "b": UUID, "c": OTHER_IP, "d": "fe80::" + "1", "e": NAMED_HOST, "f": SLASHY_TOKEN}

    assert sanitizer.leftovers(json.dumps(sanitizer.value(record))) == []


def test_one_mac_in_three_forms_maps_to_one_fake() -> None:
    """Colons, dots or bare digits: one MAC address, one fake value."""
    clean = capture.Sanitizer().value({"a": DASHED_MAC, "b": DOTTED_MAC, "c": BARE_MAC.upper(), "wifiMac": BARE_MAC})

    assert set(clean.values()) == {"00:00:5E:00:53:01"}


class Interrupted(BaseException):
    """Stands for any exception at all, KeyboardInterrupt included."""


def failing_tv(tv: FakeTv, fail_on: int, error: BaseException) -> capture.Post:
    """The fake TV's transport, raising on the nth request after applying it."""
    count = 0

    def post(body: bytes) -> bytes:
        nonlocal count
        count += 1
        answer = tv.post(body)
        if count == fail_on:
            raise error
        return answer

    return post


@pytest.mark.parametrize(
    ("fail_on", "error"),
    [
        (2, TimeoutError()),  # the write was applied, its answer lost
        (3, capture.CaptureError("bad read-back")),  # the read-back fails
        (3, KeyboardInterrupt()),  # Ctrl-C during the read-back
        (2, Interrupted()),  # anything else, which goes on after the restore
    ],
)
def test_probe_restores_on_every_path(tmp_path: Path, fail_on: int, error: BaseException) -> None:
    """Whatever stops the probe after the write, the original is written back and read."""
    tv = FakeTv()
    context = make_context(tv, tmp_path, answers=iter(["y"]))
    context.ip_control = capture.IpControl(failing_tv(tv, fail_on, error), TOKEN)

    with pytest.raises(Interrupted if isinstance(error, Interrupted) else capture.CaptureError):
        capture.command_probe(context, "backlightControl", "backlight", "21", "home")

    assert tv.settings["backlight"] == 20
    assert tv.requests[-2]["params"] == {"AccessToken": TOKEN, "backlight": 20}
    assert tv.requests[-1]["params"] == {"AccessToken": TOKEN}
    record = json.loads((context.out / "home-probe-backlightControl.json").read_text(encoding="utf-8"))
    assert record["restored"] is True
    assert "stopped" in [step["step"] for step in record["steps"]]


@pytest.mark.parametrize("error", [EOFError(), KeyboardInterrupt()])
def test_probe_closed_input_or_ctrl_c_at_the_prompt_changes_nothing(tmp_path: Path, error: BaseException) -> None:
    """No answer to the write prompt is a no: nothing is written to the TV."""
    tv = FakeTv()
    context = make_context(tv, tmp_path)

    def ask(prompt: str) -> str:
        raise error

    context.ask = ask

    record = json.loads(
        capture.command_probe(context, "backlightControl", "backlight", "21", "home").read_text(encoding="utf-8")
    )

    assert record["steps"][-1] == {"step": "declined"}
    assert all(set(request["params"]) == {"AccessToken"} for request in tv.requests)


def test_probe_reports_a_failed_restore(tmp_path: Path) -> None:
    """A restore that fails says what to set by hand, and fails the run."""
    tv = FakeTv()
    context = make_context(tv, tmp_path, answers=iter(["y"]))
    context.ip_control = capture.IpControl(failing_tv(tv, 4, TimeoutError()), TOKEN)

    with pytest.raises(capture.CaptureError, match="by hand"):
        capture.command_probe(context, "backlightControl", "backlight", "21", "home")

    record = json.loads((context.out / "home-probe-backlightControl.json").read_text(encoding="utf-8"))
    assert record["restored"] is False
    assert record["steps"][-1] == {"error": "TimeoutError", "step": "restore failed"}
    assert any("by hand" in line for line in context.said)  # type: ignore[attr-defined]


def test_private_files_are_never_wider_than_0600(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The temporary file is 0600 before it gets its name, and is renamed whole."""
    modes: list[int] = []
    real_replace = os.replace

    def replace(source: Any, target: Any) -> None:
        modes.append(stat.S_IMODE(os.stat(source).st_mode))
        if Path(target).name == "token":
            assert Path(source).read_text(encoding="utf-8") == TOKEN + "\n"
        real_replace(source, target)

    monkeypatch.setattr(os, "replace", replace)
    token_file = tmp_path / "secret" / "token"
    context = make_context(
        FakeTv(), tmp_path, token=None, allow_pairing=True, ip_allow_pairing=True, token_file=token_file
    )

    # The most permissive umask, so only the mode the file is created with counts.
    previous = os.umask(0)
    try:
        capture.command_pair(context)
        capture.save_state(tmp_path / "state.json", {"fingerprints": {}})
    finally:
        os.umask(previous)

    assert modes == [0o600, 0o600]
    assert sorted(path.name for path in token_file.parent.iterdir()) == ["token"]


def test_pair_never_overwrites_a_token_file(tmp_path: Path) -> None:
    """An existing token file, perhaps the one the integration in use holds, is kept."""
    tv = FakeTv()
    token_file = tmp_path / "token"
    token_file.write_text("kept\n", encoding="utf-8")
    context = make_context(tv, tmp_path, token=None, allow_pairing=True, ip_allow_pairing=True, token_file=token_file)

    with pytest.raises(capture.CaptureError, match="never overwrites"):
        capture.command_pair(context)

    assert token_file.read_text(encoding="utf-8") == "kept\n"
    assert tv.methods == []


def test_pair_needs_a_recorded_certificate(tmp_path: Path) -> None:
    """Pairing runs only over a certificate `certs` recorded."""
    state = tmp_path / "state.json"
    arguments = namespace("pair", state_file=state, allow_pairing=True, token_file=tmp_path / "token")

    with pytest.raises(capture.CaptureError, match="certs"):
        capture.build_context(arguments, {})

    capture.save_state(state, {"fingerprints": {f"{HOST}:1516": "aa"}})
    assert capture.build_context(arguments, {}).allow_pairing is True


def test_https_post_without_a_recorded_certificate_sends_nothing(connections: type[FakeConnection]) -> None:
    """With no fingerprint to compare, nothing goes out."""
    with pytest.raises(capture.CaptureError, match="no certificate recorded"):
        capture.https_post(HOST, 1516, None)(b"{}")

    assert connections.sent == []


@pytest.mark.parametrize(
    "error",
    [
        ConnectionResetError(f"reset by {HOST}"),
        http.client.BadStatusLine(f"from {HOST}"),
        EOFError(),
        KeyboardInterrupt(),
    ],
)
def test_main_reports_other_failures_without_their_message(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], error: BaseException
) -> None:
    """Any failure ends in one line naming its kind, and nothing it carried."""

    def fail(arguments: argparse.Namespace, environ: dict[str, str]) -> capture.Context:
        raise error

    assert capture.main(["certs"], {}, fail) == 2

    err = capsys.readouterr().err
    assert err == f"capture: stopped by {type(error).__name__}\n"
    assert HOST not in err


def test_capture_files_are_written_atomically(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A write that fails part-way leaves the previous file whole and no temporary file."""
    path = tmp_path / "out.json"
    capture.write_json(path, {"a": 1}, capture.Sanitizer())

    def broken(descriptor: int) -> None:
        raise OSError("disk full")

    monkeypatch.setattr(os, "fsync", broken)

    with pytest.raises(OSError, match="disk full"):
        capture.write_json(path, {"a": 2}, capture.Sanitizer())

    assert json.loads(path.read_text(encoding="utf-8")) == {"a": 1}
    assert [p.name for p in tmp_path.iterdir()] == ["out.json"]


@pytest.mark.parametrize("host", ["tv", "TV", "samsung"])
def test_a_host_that_is_a_word_is_matched_only_as_a_whole_name(tmp_path: Path, host: str) -> None:
    """A short host name neither refuses every file nor is replaced inside longer words."""
    sanitizer = capture.Sanitizer(hosts=[host])
    record = {
        "header": f"Host: {host}:8001",
        "model": "SamsungTV Samsung-QN55",
        "name": TV_NAME,
        "quoted": f"http%3A%2F%2F{host}%3A8001",
        "type": "Samsung SmartTV",
        "uri": f"http://{host.upper()}:8001/api/v2/",
    }

    clean = json.loads(capture.write_json(tmp_path / "out.json", record, sanitizer).read_text(encoding="utf-8"))

    assert clean == {
        "header": "Host: tv.example:8001",
        "model": "SamsungTV Samsung-QN55",
        "name": "Smart TV",
        "quoted": "http%3A%2F%2Ftv.example%3A8001",
        # A word that is the whole host is replaced: it cannot be told apart
        # from the host itself, and replacing it is the safe mistake.
        "type": "tv.example SmartTV" if host == "samsung" else "Samsung SmartTV",
        "uri": "http://tv.example:8001/api/v2/",
    }


def test_leftovers_still_finds_a_short_host_outside_the_fake_values() -> None:
    """Only the fake values are passed over: the host anywhere else is a survivor."""
    sanitizer = capture.Sanitizer(hosts=["tv"])

    assert sanitizer.leftovers('{"a": "tv.example", "b": "Smart TV", "c": "SmartTV"}') == []
    assert sanitizer.leftovers('{"a": "http://TV:8001/"}') == ["TV"]


@pytest.mark.parametrize(
    "record",
    [
        {"t": 123456789012},
        {"build": "202312011200"},
        {"text": "built 202312011200 here"},
        {"machineType": "x"},
        {"machine_name": "y"},
    ],
)
def test_twelve_decimal_digits_and_machine_keys_are_not_macs(tmp_path: Path, record: dict[str, Any]) -> None:
    """Twelve decimal digits are a number or a time, and `machine` does not name a MAC address."""
    sanitizer = capture.Sanitizer()

    text = capture.write_json(tmp_path / "out.json", record, sanitizer).read_text(encoding="utf-8")

    assert json.loads(text) == record


@pytest.mark.parametrize("key", ["mac", "wifiMac", "bt_mac", "macAddress", "MAC_ADDR", "BSSID"])
def test_a_decimal_mac_under_a_mac_key_is_still_replaced(tmp_path: Path, key: str) -> None:
    """Under a key naming a MAC address, even twelve decimal digits are replaced."""
    sanitizer = capture.Sanitizer()

    clean = json.loads(capture.write_json(tmp_path / "out.json", {key: "123456789012"}, sanitizer).read_text())

    assert clean == {key: "00:00:5E:00:53:01"}


# A MAC address with an all-decimal vendor prefix, written bare: no letter a-f.
DECIMAL_MAC = "001632" + "112233"


@pytest.mark.parametrize(
    "record",
    [
        {"macs": [DECIMAL_MAC]},
        {"macList": [DECIMAL_MAC, BARE_MAC]},
        {"wifiMac2": DECIMAL_MAC},
        {"macId": DECIMAL_MAC},
        {"hwAddr": DECIMAL_MAC},
        {"mac_list": DECIMAL_MAC},
        {"p2pMac": DECIMAL_MAC},
    ],
)
def test_a_decimal_mac_under_any_key_naming_macs_is_replaced(tmp_path: Path, record: dict[str, Any]) -> None:
    """Under a key with `mac` as one of its words, or `hwaddr`, twelve decimal digits are replaced, in lists too."""
    text = capture.write_json(tmp_path / "out.json", record, capture.Sanitizer()).read_text(encoding="utf-8")

    assert DECIMAL_MAC not in text
    assert capture.FAKE_MAC_PREFIX in text


def test_a_machine_key_keeps_its_value(tmp_path: Path) -> None:
    """`machine` is not the word `mac`: a value that is not a MAC address is kept under it."""
    record = {"machineType": "TV", "machine": "x", "macro": ["y"]}

    text = capture.write_json(tmp_path / "out.json", record, capture.Sanitizer()).read_text(encoding="utf-8")

    assert json.loads(text) == record


@pytest.mark.parametrize("first", [True, False])
def test_a_decimal_mac_seen_in_the_capture_is_replaced_in_free_text(tmp_path: Path, first: bool) -> None:
    """Twelve decimal digits in text are replaced when they are a MAC address seen anywhere in the capture."""
    sanitizer = capture.Sanitizer()
    note = {"note": f"mac {DECIMAL_MAC} seen", "other": "built 202312011200"}
    record = {"wifiMac": DECIMAL_MAC, **note} if first else {**note, "wifiMac": DECIMAL_MAC}

    clean = json.loads(capture.write_json(tmp_path / "out.json", record, sanitizer).read_text(encoding="utf-8"))

    assert clean == {
        "note": "mac 00:00:5E:00:53:01 seen",
        "other": "built 202312011200",
        "wifiMac": "00:00:5E:00:53:01",
    }
    later = json.loads(capture.write_json(tmp_path / "later.json", note, sanitizer).read_text(encoding="utf-8"))
    assert later["note"] == "mac 00:00:5E:00:53:01 seen"


def test_leftovers_finds_a_decimal_mac_already_seen() -> None:
    """The survivor check refuses a seen all-decimal MAC address, and only a seen one."""
    sanitizer = capture.Sanitizer()
    sanitizer.clean({"wifiMac": DECIMAL_MAC})

    assert sanitizer.leftovers(f'{{"x": "{DECIMAL_MAC}", "y": "202312011200"}}') == [DECIMAL_MAC]
