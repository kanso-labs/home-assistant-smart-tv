"""The IP Control client, against the fake TV, on time that stands still."""

import asyncio
import json
import logging
from collections.abc import AsyncGenerator, Awaitable, Callable
from typing import Any

import aiohttp
import pytest

from custom_components.smart_tv.samsung.errors import (
    CommandError,
    CommandRefusedError,
    InvalidParamsError,
    MethodNotAvailableError,
    NoFreeTokenError,
    NotSupportedError,
    SmartTvError,
    TokenRejectedError,
    TvCertificateError,
    TvConnectionError,
    TvPausedError,
    TvRefusedError,
    TvResponseError,
    TvTimeoutError,
)
from custom_components.smart_tv.samsung.ip_control import IpControlClient, PowerOnAnswer, Priority, read_fingerprint
from custom_components.smart_tv.samsung.models import PowerState
from tests.fakes.clock import Clock
from tests.fakes.fake_tv import FAILED, FINGERPRINT, HOST, SERIAL, TOKEN, FakeTv, Reply, refused, unreachable

SILENT = Reply(delay=1000)


@pytest.fixture
async def session(tv: FakeTv) -> AsyncGenerator[aiohttp.ClientSession]:
    """A session with the fake TV at its other end."""
    async with tv.session() as session:
        yield session


@pytest.fixture
async def client(session: aiohttp.ClientSession, clock: Clock) -> AsyncGenerator[IpControlClient]:
    """A paired client."""
    client = IpControlClient(session, HOST, fingerprint=FINGERPRINT, token=TOKEN)
    yield client
    await client.close()


def methods(tv: FakeTv) -> list[str]:
    """The methods that reached the TV, in order."""
    return [method for method, _ in tv.calls]


# What is sent.


async def test_request_on_the_wire(tv: FakeTv, clock: Clock, client: IpControlClient) -> None:
    """A read is one pinned POST with both JSON headers, the token and a number of its own."""
    assert await clock.run(client.read_power()) is PowerState.ON
    await clock.run(client.read_power())

    first, second = tv.requests
    assert (first.method, str(first.url)) == ("POST", f"https://{HOST}:1516/")
    assert first.headers == {"Accept": "application/json", "Connection": "close", "Content-Type": "application/json"}
    assert first.options["ssl"].fingerprint == FINGERPRINT
    assert first.options["timeout"] == aiohttp.ClientTimeout(total=5, connect=3)
    assert json.loads(first.body or b"") == {
        "id": 1,
        "jsonrpc": "2.0",
        "method": "powerControl",
        "params": {"AccessToken": TOKEN},
    }
    assert json.loads(second.body or b"")["id"] == 2


@pytest.mark.parametrize(
    ("act", "call"),
    [
        (lambda c: c.power_on(), ("powerControl", {"power": "powerOn"})),
        (lambda c: c.power_off(), ("powerControl", {"power": "powerOff"})),
        (lambda c: c.set_volume(25), ("directVolumeControl", {"volume": 25})),
        (lambda c: c.step_volume(up=True), ("volumeUpDnControl", {"control": "volumeUp"})),
        (lambda c: c.step_volume(up=False), ("volumeUpDnControl", {"control": "volumeDn"})),
        (lambda c: c.set_mute(muted=True), ("muteControl", {"mute": "muteOn"})),
        (lambda c: c.set_mute(muted=False), ("muteControl", {"mute": "muteOff"})),
        (lambda c: c.select_input("HDMI2"), ("inputSourceControl", {"inputSource": "HDMI2"})),
        (lambda c: c.send_key("enter"), ("remoteKeyControl", {"remoteKey": "enter"})),
    ],
)
async def test_commands(
    tv: FakeTv,
    clock: Clock,
    client: IpControlClient,
    act: Callable[[IpControlClient], Any],
    call: tuple[str, dict[str, Any]],
) -> None:
    """Every command is one call, with the TV's own words for it."""
    await clock.run(act(client))
    assert tv.calls == [call]


async def test_read_states(tv: FakeTv, clock: Clock, client: IpControlClient) -> None:
    """The states come back typed; what is odd is not known."""
    states = await clock.run(client.read_states())
    assert (states.volume, states.muted, states.input_source) == (10, False, "HDMI1")
    assert (states.picture_mode, states.picture_size) == ("FilmmakerMode", "16:9")
    assert (states.sound_mode, states.sound_output) == ("Standard", "internal")
    assert states.raw == tv.states

    tv.states = {"volume": "7", "mute": "muteOn"}
    states = await clock.run(client.read_states())
    assert (states.volume, states.muted, states.input_source) == (7, True, None)

    for odd in (True, None, "loud", 101, -1):
        tv.states = {"volume": odd, "mute": odd}
        states = await clock.run(client.read_states())
        assert (states.volume, states.muted) == (None, None)


async def test_read_device_information(clock: Clock, client: IpControlClient) -> None:
    """The firmware and the serial number, which is not printed with the rest."""
    information = await clock.run(client.read_device_information())
    assert information.model_id == "23_FAKE_QTV"
    assert information.firmware == "T-FAKE-0001.0"
    assert information.serial_number == SERIAL
    assert SERIAL not in repr(information)


# The queue.


async def test_one_at_a_time(tv: FakeTv, clock: Clock, client: IpControlClient) -> None:
    """Requests made together are sent one after another: the fake TV fails on an overlap."""

    async def together() -> None:
        await asyncio.gather(
            client.read_power(), client.read_states(), client.set_volume(3), client.read_device_information()
        )

    await clock.run(together())
    assert methods(tv) == ["powerControl", "getTVStates", "directVolumeControl", "getDeviceInformation"]
    assert clock.elapsed == pytest.approx(0.4, abs=0.01)


async def test_command_overtakes_background_reads(tv: FakeTv, clock: Clock, client: IpControlClient) -> None:
    """A command goes before the reads that were queued earlier, but not into the one on its way."""

    async def together() -> None:
        await asyncio.gather(
            client.read_power(Priority.BACKGROUND),
            client.read_states(Priority.BACKGROUND),
            client.read_device_information(Priority.BACKGROUND),
            later(client.send_key("enter")),
            later(client.send_key("exit")),
        )

    async def later(command: Awaitable[None]) -> None:
        await asyncio.sleep(0.05)
        await command

    await clock.run(together())
    assert tv.calls == [
        ("powerControl", {}),
        ("remoteKeyControl", {"remoteKey": "enter"}),
        ("remoteKeyControl", {"remoteKey": "exit"}),
        ("getTVStates", {}),
        ("getDeviceInformation", {}),
    ]


async def test_queued_reads_are_merged(tv: FakeTv, clock: Clock, client: IpControlClient) -> None:
    """The same read, asked for by several while it is queued, is sent once."""

    async def together() -> tuple[Any, ...]:
        return await asyncio.gather(
            client.read_power(), client.read_states(), client.read_states(Priority.BACKGROUND), client.read_states()
        )

    _, *states = await clock.run(together())
    assert states[0] == states[1] == states[2]
    assert methods(tv) == ["powerControl", "getTVStates"]


async def test_merged_read_takes_the_higher_priority(tv: FakeTv, clock: Clock, client: IpControlClient) -> None:
    """A background read that a user's read joins goes out as the user's."""

    async def together() -> None:
        await asyncio.gather(
            client.read_power(),
            client.read_device_information(Priority.BACKGROUND),
            client.read_states(Priority.BACKGROUND),
            client.read_states(),
        )

    await clock.run(together())
    assert methods(tv) == ["powerControl", "getTVStates", "getDeviceInformation"]


async def test_read_on_its_way_is_not_shared(tv: FakeTv, clock: Clock, client: IpControlClient) -> None:
    """A read that was already sent does not answer one asked for afterwards."""
    first = asyncio.create_task(client.read_states())
    await clock.settle()
    await clock.run(client.read_states())
    await first
    assert methods(tv) == ["getTVStates", "getTVStates"]


async def test_write_separates_reads(tv: FakeTv, clock: Clock, client: IpControlClient) -> None:
    """A read from before a write never answers one from after it, and writes are never merged."""

    async def together() -> tuple[Any, ...]:
        return await asyncio.gather(
            client.read_power(),
            client.read_states(),
            client.set_volume(20),
            client.set_volume(20),
            client.read_states(),
        )

    results = await clock.run(together())
    assert methods(tv) == ["powerControl", "getTVStates", "directVolumeControl", "directVolumeControl", "getTVStates"]
    assert (results[1].volume, results[4].volume) == (10, 20)


async def test_cancelled_caller(tv: FakeTv, clock: Clock, client: IpControlClient) -> None:
    """A queued request that nobody waits for any more is not sent; a shared one still is."""
    sent = asyncio.create_task(client.read_power())
    command = asyncio.create_task(client.set_volume(99))
    alone = asyncio.create_task(client.read_device_information())
    impatient = asyncio.create_task(client.read_states())
    patient = asyncio.create_task(client.read_states())
    await clock.settle()
    for task in (sent, command, alone, impatient):
        task.cancel()
    await clock.run(patient_result(patient))
    assert methods(tv) == ["powerControl", "getTVStates"]


async def patient_result(task: asyncio.Task[Any]) -> Any:
    """Wait for a task that is already running."""
    return await task


async def test_failure_with_nobody_waiting(tv: FakeTv, clock: Clock, client: IpControlClient) -> None:
    """A request that fails after its caller left stops nothing."""
    tv.script["powerControl"] = [FAILED]
    abandoned = asyncio.create_task(client.read_power())
    await clock.settle()
    abandoned.cancel()
    await clock.advance(1)
    assert await clock.run(client.read_power()) is PowerState.ON


async def test_close(tv: FakeTv, clock: Clock, client: IpControlClient) -> None:
    """Closing ends the request on its way and the queued ones, and refuses new ones."""
    waiting = [asyncio.create_task(client.read_power()), asyncio.create_task(client.set_volume(5))]
    await clock.settle()
    await client.close()
    results = await asyncio.gather(*waiting, return_exceptions=True)
    assert [type(result) for result in results] == [TvConnectionError, TvConnectionError]
    with pytest.raises(TvConnectionError):
        await client.read_power()
    assert methods(tv) == ["powerControl"]
    await client.close()


async def test_close_before_the_first_request_starts(tv: FakeTv, clock: Clock, client: IpControlClient) -> None:
    """A request that was queued a moment before the close is not left waiting."""

    async def close_at_once() -> None:
        await client.close()

    waiting = asyncio.create_task(client.read_power())
    closing = asyncio.create_task(close_at_once())
    with pytest.raises(TvConnectionError):
        await waiting
    await closing
    assert tv.calls == []


# The circuit breaker.


async def test_silence_pauses_background_reads(tv: FakeTv, clock: Clock, client: IpControlClient) -> None:
    """After a slow failure, background reads fail at once for ten seconds; the rest is sent."""
    tv.ip_reply = SILENT
    with pytest.raises(TvTimeoutError):
        await clock.run(client.read_power(Priority.BACKGROUND, 2))
    assert clock.elapsed == pytest.approx(2, abs=0.01)

    with pytest.raises(TvPausedError):
        await clock.run(client.read_states(Priority.BACKGROUND))
    assert clock.elapsed == pytest.approx(2, abs=0.01)
    with pytest.raises(TvTimeoutError):
        await clock.run(client.send_key("enter"))
    assert clock.elapsed == pytest.approx(7, abs=0.01)
    assert methods(tv) == ["powerControl", "remoteKeyControl"]

    tv.ip_reply = None
    await clock.advance(9.9)
    with pytest.raises(TvPausedError):
        await clock.run(client.read_states(Priority.BACKGROUND))
    await clock.advance(0.2)
    assert (await clock.run(client.read_states(Priority.BACKGROUND))).volume == 10


@pytest.mark.parametrize("answer", [None, FAILED])
async def test_any_answer_ends_the_pause(
    tv: FakeTv, clock: Clock, client: IpControlClient, answer: dict[str, Any] | None
) -> None:
    """The TV answering a command, even with an error, lets the background reads go on."""
    tv.script["remoteKeyControl"] = [SILENT] if answer is None else [SILENT, answer]
    for error in (TvTimeoutError, CommandRefusedError if answer else None):
        try:
            await clock.run(client.send_key("enter"))
        except SmartTvError as err:
            assert type(err) is error
    assert (await clock.run(client.read_states(Priority.BACKGROUND))).volume == 10


async def test_silence_after_power_on_pauses_nothing(tv: FakeTv, clock: Clock, client: IpControlClient) -> None:
    """For 90 s after a `powerOn`, a silent TV is a starting one, and is asked again at once."""
    tv.ip_reply = SILENT
    assert await clock.run(client.power_on()) is PowerOnAnswer.UNANSWERED
    while clock.elapsed < 85:
        with pytest.raises(TvTimeoutError):
            await clock.run(client.read_power(Priority.BACKGROUND))
    with pytest.raises(TvTimeoutError):
        await clock.run(client.read_power(Priority.BACKGROUND))
    assert clock.elapsed == pytest.approx(90, abs=0.1)
    with pytest.raises(TvPausedError):
        await clock.run(client.read_power(Priority.BACKGROUND))


async def test_refused_connection_pauses_nothing(tv: FakeTv, clock: Clock, client: IpControlClient) -> None:
    """A port that refuses costs no time, so the next read is tried as well."""
    tv.ip_reply = Reply(error=refused())
    for _ in range(2):
        with pytest.raises(TvRefusedError):
            await clock.run(client.read_power(Priority.BACKGROUND))
    assert len(tv.requests) == 2


# Errors.


@pytest.mark.parametrize("flat", [False, True], ids=["json-rpc", "flat"])
@pytest.mark.parametrize(
    ("code", "expected"),
    [
        (-32010, TokenRejectedError),
        (-32700, TokenRejectedError),
        (-32011, NoFreeTokenError),
        (-32001, NotSupportedError),
        (-32000, CommandRefusedError),
        (-32002, CommandRefusedError),
        (-32003, CommandRefusedError),
        (-32601, MethodNotAvailableError),
        (-32602, InvalidParamsError),
        (-32050, CommandError),
        ("-32002", CommandRefusedError),
    ],
)
async def test_error_codes(
    tv: FakeTv, clock: Clock, client: IpControlClient, code: int | str, expected: type[CommandError], flat: bool
) -> None:
    """Every code has its type, in both shapes the TVs use."""
    error = {"code": code, "message": "words from the TV"}
    tv.ip_reply = Reply.json(error if flat else {"error": error, "id": None, "jsonrpc": "2.0"})
    with pytest.raises(CommandError) as caught:
        await clock.run(client.set_volume(5))
    assert type(caught.value) is expected
    assert (caught.value.method, caught.value.code) == ("directVolumeControl", int(code))
    assert "words from the TV" not in str(caught.value)


@pytest.mark.parametrize("code", [-32010, -32700])
async def test_rejected_token_is_not_sent_again(tv: FakeTv, clock: Clock, client: IpControlClient, code: int) -> None:
    """Once the TV rejects the token, every request fails without being sent."""
    tv.script["powerControl"] = [{"code": code}]
    for _ in range(2):
        with pytest.raises(TokenRejectedError) as caught:
            await clock.run(client.read_power())
        assert caught.value.code == code
    assert len(tv.calls) == 1


async def test_invalid_params_are_logged_once(
    tv: FakeTv, clock: Clock, client: IpControlClient, caplog: pytest.LogCaptureFixture
) -> None:
    """A value the TV does not know is a warning, and only the first time."""
    tv.script["inputSourceControl"] = [{"code": -32602}, {"code": -32602}]
    for _ in range(2):
        with pytest.raises(InvalidParamsError):
            await clock.run(client.select_input("HDMI9"))
    assert [record.levelno for record in caplog.records if record.levelno >= logging.WARNING] == [logging.WARNING]


@pytest.mark.parametrize(
    "reply",
    [
        Reply(b"<html>"),
        Reply(b"Bad Request", 400),
        Reply(b" " * (64 * 1024 + 1)),
        Reply.json({"id": "2", "jsonrpc": "2.0", "result": {"power": "powerOn"}}),
        Reply.json({"jsonrpc": "2.0", "result": {"power": "powerOn"}}),
        Reply.json({"id": "1", "jsonrpc": "2.0"}),
        Reply.json({"id": "1", "jsonrpc": "2.0", "result": "ok"}),
        Reply.json({"id": "1", "jsonrpc": "2.0", "result": {"power": "powerNap"}}),
        Reply.json({"id": "1", "jsonrpc": "2.0", "result": {"power": "powerOn"}}, 500),
        Reply.json({"error": "no", "id": "1", "jsonrpc": "2.0"}),
        Reply.json({"error": {"code": "no"}, "id": "1", "jsonrpc": "2.0"}),
    ],
    ids=["html", "http", "large", "other-id", "no-id", "no-result", "text", "power", "status", "error", "code"],
)
async def test_answers_are_checked(tv: FakeTv, clock: Clock, client: IpControlClient, reply: Reply) -> None:
    """An answer that is not one to this request is an error, not a value."""
    tv.ip_reply = reply
    with pytest.raises(TvResponseError):
        await clock.run(client.read_power())


async def test_unexpected_exception_reaches_the_caller(tv: FakeTv, clock: Clock, client: IpControlClient) -> None:
    """A bug in one request does not leave anybody waiting, and does not stop the queue."""
    tv.script["powerControl"] = [Reply(error=RuntimeError("a bug"))]
    with pytest.raises(RuntimeError):
        await clock.run(client.read_power())
    assert await clock.run(client.read_power()) is PowerState.ON


async def test_token_and_the_tvs_words_stay_out_of_logs_and_errors(
    tv: FakeTv, clock: Clock, client: IpControlClient, caplog: pytest.LogCaptureFixture
) -> None:
    """The token is in no log line and no exception, not even when the TV sends it back."""
    caplog.set_level(logging.DEBUG)
    echo = f"no such token: {TOKEN}"
    tv.script["getTVStates"] = [
        {"code": -32002, "data": echo},
        Reply(echo.encode()),
        Reply(echo.encode(), 400),
        Reply(error=aiohttp.ClientPayloadError(echo)),
        Reply(error=unreachable()),
        SILENT,
        {"code": -32010, "data": echo},
    ]
    for _ in range(7):
        with pytest.raises(SmartTvError) as caught:
            await clock.run(client.read_states())
        error: BaseException | None = caught.value
        while error is not None:
            assert TOKEN not in f"{error} {error!r}"
            error = error.__cause__
    assert tv.script["getTVStates"] == []
    assert "getTVStates" in caplog.text
    assert TOKEN not in caplog.text
    assert TOKEN not in repr(client)


# Power on.


@pytest.mark.parametrize(
    ("step", "expected"),
    [
        (None, PowerOnAnswer.ACCEPTED),
        (FAILED, PowerOnAnswer.REFUSED),
        (SILENT, PowerOnAnswer.UNANSWERED),
        (Reply(error=aiohttp.ServerDisconnectedError()), PowerOnAnswer.UNANSWERED),
        (Reply(error=ConnectionResetError()), PowerOnAnswer.UNANSWERED),
    ],
)
async def test_power_on_that_may_have_worked(
    tv: FakeTv,
    clock: Clock,
    client: IpControlClient,
    step: dict[str, Any] | Reply | None,
    expected: PowerOnAnswer,
) -> None:
    """A `powerOn` that got to the TV is not a failure, whatever came back; it is sent once."""
    if step is not None:
        tv.script["powerControl"] = [step]
    assert await clock.run(client.power_on()) is expected
    assert tv.calls == [("powerControl", {"power": "powerOn"})]


@pytest.mark.parametrize(
    ("reply", "expected"),
    [
        (Reply(error=refused()), TvRefusedError),
        (Reply(error=aiohttp.ConnectionTimeoutError()), TvTimeoutError),
        (Reply.json({"code": -32000}), CommandRefusedError),
        (Reply.json({"code": -32001}), NotSupportedError),
    ],
)
async def test_power_on_that_did_not_work(
    tv: FakeTv, clock: Clock, client: IpControlClient, reply: Reply, expected: type[SmartTvError]
) -> None:
    """A `powerOn` that never left, or was refused for good, is a failure."""
    tv.ip_reply = reply
    with pytest.raises(expected):
        await clock.run(client.power_on())


# Pairing.


async def test_pairing(tv: FakeTv, clock: Clock, session: aiohttp.ClientSession) -> None:
    """Pairing sends no token and no parameters, waits half a minute, and returns the token."""
    tv.latency = 20
    client = IpControlClient(session, HOST, fingerprint=FINGERPRINT)
    assert await clock.run(client.pair()) == tv.next_token
    (request,) = tv.requests
    assert json.loads(request.body or b"") == {"id": 1, "jsonrpc": "2.0", "method": "createAccessToken"}
    assert request.options["timeout"].total == 30


@pytest.mark.parametrize(
    ("reply", "expected"),
    [
        (SILENT, TvTimeoutError),
        (Reply.json({"code": -32011}), NoFreeTokenError),
        # Without a token this is not about a token.
        (Reply.json({"code": -32700}), CommandError),
        (Reply.json({"id": "1", "result": {}}), TvResponseError),
        (Reply.json({"id": "1", "result": "ok"}), TvResponseError),
    ],
)
async def test_pairing_fails(
    tv: FakeTv, clock: Clock, session: aiohttp.ClientSession, reply: Reply, expected: type[SmartTvError]
) -> None:
    """Every way out of the prompt but one is an error."""
    tv.ip_reply = reply
    client = IpControlClient(session, HOST, fingerprint=FINGERPRINT)
    with pytest.raises(SmartTvError) as caught:
        await clock.run(client.pair())
    assert type(caught.value) is expected


async def test_pairings_are_never_merged(tv: FakeTv, clock: Clock, session: aiohttp.ClientSession) -> None:
    """Two people who ask for a prompt get two."""
    client = IpControlClient(session, HOST, fingerprint=FINGERPRINT)

    async def together() -> None:
        await asyncio.gather(client.pair(), client.pair())

    await clock.run(together())
    assert methods(tv) == ["createAccessToken", "createAccessToken"]


# The certificate. That nothing is written to a wrong one is in test_tls.py.


async def test_read_fingerprint(tv: FakeTv, clock: Clock, session: aiohttp.ClientSession) -> None:
    """The certificate is read without a call."""
    assert await clock.run(read_fingerprint(session, HOST)) == FINGERPRINT
    assert tv.calls == []


async def test_read_fingerprint_without_a_certificate(tv: FakeTv, session: aiohttp.ClientSession) -> None:
    """Getting an answer means that no certificate was checked, which is an error."""
    tv.fingerprint = bytes(32)
    with pytest.raises(TvResponseError):
        await read_fingerprint(session, HOST)


async def test_changed_certificate_stops_everything(tv: FakeTv, clock: Clock, client: IpControlClient) -> None:
    """With another certificate nothing is sent, and nothing is tried again."""
    tv.fingerprint = bytes(32)
    for _ in range(2):
        with pytest.raises(TvCertificateError) as caught:
            await clock.run(client.read_power())
        assert caught.value.fingerprint == tv.fingerprint
    assert len(tv.requests) == 1
    assert tv.calls == []
