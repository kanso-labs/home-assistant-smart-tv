"""Certificate pinning, against a real TLS server on the loopback address.

The check happens inside aiohttp's connector, which a fake session replaces, so
this is the one module that opens sockets.
"""

import asyncio
import json
import ssl
from collections.abc import AsyncGenerator
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path

import aiohttp
import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID

from custom_components.smart_tv.samsung.errors import TvCertificateError
from custom_components.smart_tv.samsung.ip_control import IpControlClient, read_fingerprint
from custom_components.smart_tv.samsung.models import PowerState
from custom_components.smart_tv.samsung.transport import create_session

pytestmark = pytest.mark.usefixtures("socket_enabled")

LOOPBACK = "127.0.0.1"
TOKEN = "FAKE-TV-ACCESS"


@dataclass
class TlsServer:
    """A server with a certificate of its own, and all it was ever sent."""

    port: int
    fingerprint: bytes
    received: bytearray = field(default_factory=bytearray)
    # Connections made so far, open now, and the most that were open at once.
    made: int = 0
    open: int = 0
    most: int = 0
    idle: asyncio.Event = field(default_factory=asyncio.Event)


def make_certificate(directory: Path) -> tuple[Path, bytes]:
    """A new self-signed certificate with its key, and its SHA-256."""
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "Fake IP Control")])
    now = datetime.now(UTC)
    certificate = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(days=1))
        .not_valid_after(now + timedelta(days=1))
        .sign(key, hashes.SHA256())
    )
    path = directory / "server.pem"
    path.write_bytes(
        key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
        + certificate.public_bytes(serialization.Encoding.PEM)
    )
    return path, certificate.fingerprint(hashes.SHA256())


@pytest.fixture
async def server(tmp_path: Path) -> AsyncGenerator[TlsServer]:
    """A TV's IP Control port, as far as reads go.

    Like the Q70C's, it keeps a connection open after its answer.
    """
    pem, fingerprint = make_certificate(tmp_path)
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(pem)
    tls = TlsServer(0, fingerprint)

    async def serve(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        tls.made += 1
        tls.open += 1
        tls.idle.clear()
        tls.most = max(tls.most, tls.open)
        head = b""
        try:
            while line := await reader.readline():
                tls.received += line
                head += line
                if line == b"\r\n":
                    body = await reader.readexactly(length_of(head))
                    tls.received += body
                    head = b""
                    answer = json.dumps({"id": json.loads(body)["id"], "result": {"power": "powerOn"}}).encode()
                    writer.write(b"HTTP/1.1 200 OK\r\nContent-Length: %d\r\n\r\n%s" % (len(answer), answer))
                    await writer.drain()
        except ConnectionError, ssl.SSLError:
            # The client hung up, as it should. What counts is noted below.
            pass
        finally:
            tls.open -= 1
            if not tls.open:
                tls.idle.set()
            writer.close()

    listener = await asyncio.start_server(serve, LOOPBACK, 0, ssl=context)
    tls.port = listener.sockets[0].getsockname()[1]
    yield tls
    listener.close()
    await listener.wait_closed()


def length_of(head: bytes) -> int:
    """The Content-Length in a request's head."""
    for line in head.split(b"\r\n"):
        name, _, value = line.partition(b":")
        if name.lower() == b"content-length":
            return int(value)
    return 0


@pytest.fixture
async def session() -> AsyncGenerator[aiohttp.ClientSession]:
    """The session that the integration uses, without its verification."""
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.check_hostname = False
    context.verify_mode = ssl.CERT_NONE
    async with create_session(context) as session:
        yield session


async def test_one_connection_at_a_time(server: TlsServer, session: aiohttp.ClientSession) -> None:
    """Every request has a connection of its own, which is closed before the next one is made."""
    client = IpControlClient(session, LOOPBACK, fingerprint=server.fingerprint, token=TOKEN, port=server.port)
    await asyncio.gather(client.read_power(), *(client.set_volume(level) for level in range(4)))
    await client.close()
    assert (server.made, server.most) == (5, 1)
    async with asyncio.timeout(1):
        await server.idle.wait()


async def test_known_certificate(server: TlsServer, session: aiohttp.ClientSession) -> None:
    """The certificate is read without sending a byte, and then trusted with the token."""
    fingerprint = await read_fingerprint(session, LOOPBACK, server.port)
    assert fingerprint == server.fingerprint
    assert not server.received

    client = IpControlClient(session, LOOPBACK, fingerprint=fingerprint, token=TOKEN, port=server.port)
    assert await client.read_power() is PowerState.ON
    await client.close()
    assert TOKEN.encode() in server.received


async def test_wrong_certificate_never_gets_the_token(server: TlsServer, session: aiohttp.ClientSession) -> None:
    """With another certificate the request stops before a byte of it is written."""
    client = IpControlClient(session, LOOPBACK, fingerprint=bytes(range(32)), token=TOKEN, port=server.port)
    with pytest.raises(TvCertificateError) as caught:
        await client.read_power()
    await client.close()
    assert caught.value.fingerprint == server.fingerprint
    # Long enough for anything that was written to have arrived.
    await asyncio.sleep(0.05)
    assert not server.received
