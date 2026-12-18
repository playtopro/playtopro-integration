"""Tests for the P2PDevice protocol client, using a fake device on localhost."""

import asyncio
from collections.abc import AsyncGenerator, Callable

import pytest

from homeassistant.components.playtopro import P2PDevice as p2p
from homeassistant.components.playtopro.P2PDevice import (
    InvalidEcoModeFactorError,
    InvalidNetworkConfigError,
    P2PDevice,
    P2PError,
    P2PRequest,
    P2PRequestError,
)

# HA's test suite blocks real sockets; these tests talk to a fake device on
# localhost, so opt back in.
pytestmark = pytest.mark.usefixtures("socket_enabled")

SERIAL = 0x12345678
KEY = 0x9ABCDEF0

# Packet ids that tell the fake device how to misbehave.
PACKET_NO_REPLY = 50
PACKET_HANG = 51
PACKET_WRONG_PACKET = 52

# SSID the fake device reports for a Get Network Configuration request.
FAKE_SSID = "HomeNet"

# Requests the fake device received, newest last, so tests can assert bytes.
RECEIVED: list[bytes] = []


def _packet(packet: int, payload: bytes, header: bytes = b"$") -> bytes:
    """Build a response the way the device does: header, serial, ids, payload."""
    return (
        header
        + SERIAL.to_bytes(4, "little")
        + bytes([packet, 0, len(payload)])
        + payload
    )


def _network_config_frame(ssid: str) -> bytes:
    """Build a Get Network Configuration reply the way the device does.

    Payload is a result flag, the SSID length and a null padded 32 byte SSID
    field, and the device appends a trailing '!' the client does not read.
    """
    encoded = ssid.encode()
    payload = bytes([1, len(encoded)]) + encoded.ljust(32, b"\x00")
    return _packet(15, payload) + b"!"


def _status_payload() -> bytes:
    """Status payload: running, auto on, zones 1 and 3 on, dated 2026-11-23."""
    body = bytearray(27)
    body[0] = 1  # system_run
    body[1] = 1  # system_auto
    body[2] = 0b101  # zones on
    body[4] = 0xFF  # auto mode zones
    body[5] = 1  # eco mode
    body[7] = 80  # eco mode factor
    body[9:11] = (2026).to_bytes(2, "little")
    body[11], body[12], body[13] = 11, 23, 1  # month, day, day of week
    body[14], body[15], body[16] = 11, 38, 25  # hh:mm:ss
    body[26] = 0b10  # sleep mode zones
    return bytes(body)


async def _handle(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
    # Large enough for the longest request, Set Network Configuration at 75 bytes.
    request = await reader.read(512)
    RECEIVED.append(bytes(request))
    packet = request[5]
    if packet == 0:
        writer.write(
            _packet(0, (300).to_bytes(2, "little") + b"\x01" + KEY.to_bytes(4, "little"))
        )
    elif packet == 1:
        writer.write(_packet(1, _status_payload()))
    elif packet == 8:
        writer.write(_packet(8, b"\x01"))
    elif packet == 10:
        writer.write(_packet(10, b"\x01"))
    elif packet == 15:
        writer.write(_network_config_frame(FAKE_SSID))
    elif packet == 16:
        # The device accepts the details unless the SSID field is empty.
        writer.write(_packet(16, bytes([request[8] > 0])))
    elif packet == PACKET_HANG:
        await asyncio.sleep(30)
    elif packet == PACKET_WRONG_PACKET:
        writer.write(_packet(99, b"\x01"))
    # PACKET_NO_REPLY and anything else: close without answering.
    await writer.drain()
    writer.close()


@pytest.fixture
async def device() -> AsyncGenerator[Callable[[int], P2PDevice]]:
    """Start a fake device and return a factory for clients pointed at it."""
    RECEIVED.clear()
    server = await asyncio.start_server(_handle, "127.0.0.1", 0)
    port = server.sockets[0].getsockname()[1]
    yield lambda key=SERIAL: P2PDevice("127.0.0.1", port, key)
    server.close()
    await server.wait_closed()


async def test_firmware_parses_multibyte_fields(device) -> None:
    """Serial and private key are 4 bytes, firmware is 2 bytes."""
    firmware = await device().async_get_firmware()
    assert firmware.serial_number == SERIAL
    assert firmware.firmware == 300
    assert firmware.mode == 1
    assert firmware.private_key == KEY


async def test_status_parses_fields_and_zones(device) -> None:
    """Status fields, the 2-byte year and per-zone bits are decoded."""
    status = await device(KEY).async_get_status()
    assert status.system_run is True
    assert status.system_auto is True
    assert status.eco_mode is True
    assert status.eco_mode_factor == 80
    assert (status.year, status.month, status.day) == (2026, 11, 23)
    assert status.day_of_week == 1
    assert (status.hour, status.minute, status.second) == (11, 38, 25)
    assert [zone.on for zone in status.zones] == [
        True, False, True, False, False, False, False, False
    ]
    assert all(zone.auto_mode for zone in status.zones)
    assert [zone.sleep_mode for zone in status.zones][:3] == [False, True, False]


async def test_command_confirmation(device) -> None:
    """A command returns the device's confirmation."""
    response = await device(KEY).async_set_eco_mode(True)
    assert response.result is True


@pytest.mark.parametrize("factor", [0, 55, 100])
async def test_set_eco_mode_factor_sends_expected_bytes(device, factor: int) -> None:
    """Packet 10 carries the factor as a single byte."""
    response = await device(KEY).async_set_eco_mode_factor(factor)
    assert response.result is True

    request = RECEIVED[-1]
    assert request[5] == 10
    assert request[7] == 1
    assert request[8] == factor
    assert request == request[:9] + b"!"


@pytest.mark.parametrize("factor", [-1, 101, 255])
async def test_set_eco_mode_factor_rejects_out_of_range(device, factor: int) -> None:
    """Values the firmware would refuse are rejected before sending."""
    with pytest.raises(InvalidEcoModeFactorError):
        await device(KEY).async_set_eco_mode_factor(factor)
    assert RECEIVED == []


async def test_concurrent_requests_are_serialised(device) -> None:
    """Several requests at once on one client all succeed."""
    client = device(KEY)
    results = await asyncio.gather(*(client.async_get_status() for _ in range(5)))
    assert len(results) == 5


async def test_no_reply_raises_request_error(device) -> None:
    """A device that closes without answering points at the private key."""
    with pytest.raises(P2PRequestError, match="check private key") as err:
        await device().async_get_response(
            P2PRequest(SERIAL, PACKET_NO_REPLY, 0, bytearray())
        )
    assert str(err.value) == err.value.error


async def test_hanging_device_times_out(
    device, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A device that never answers fails after the timeout instead of hanging."""
    monkeypatch.setattr(p2p, "REQUEST_TIMEOUT", 0.2)
    with pytest.raises(P2PRequestError, match="Timed out"):
        await device().async_get_response(
            P2PRequest(SERIAL, PACKET_HANG, 0, bytearray())
        )


async def test_packet_mismatch(device) -> None:
    """A reply for a different packet id is rejected."""
    with pytest.raises(P2PRequestError, match="Packet mismatch"):
        await device().async_get_response(
            P2PRequest(SERIAL, PACKET_WRONG_PACKET, 0, bytearray())
        )


async def test_short_status_rejected() -> None:
    """A status reply too short to parse raises instead of reading garbage."""
    response = p2p.P2PResponse(bytearray(_packet(1, b"\x00" * 5)))
    with pytest.raises(P2PError, match="too short"):
        p2p.P2PStatusResponse(response)


async def test_connection_refused() -> None:
    """Nothing listening gives a request error, wrapped for status requests."""
    server = await asyncio.start_server(_handle, "127.0.0.1", 0)
    port = server.sockets[0].getsockname()[1]
    server.close()
    await server.wait_closed()

    with pytest.raises(P2PRequestError, match="Unable to get status"):
        await P2PDevice("127.0.0.1", port, KEY).async_get_status()


async def test_get_network_config_parses_ssid(device) -> None:
    """The configured SSID is read back without its null padding."""
    response = await device(KEY).async_get_network_config()
    assert response.result is True
    assert response.ssid == FAKE_SSID


async def test_get_network_config_empty_ssid(device) -> None:
    """An unconfigured device reports an empty SSID rather than padding."""
    response = p2p.P2PNetworkConfigResponse(
        p2p.P2PResponse(bytearray(_packet(15, bytes([1, 0]) + b"\x00" * 32)))
    )
    assert response.ssid == ""


async def test_get_network_config_decodes_utf8(device) -> None:
    """A multi-byte SSID is decoded by byte length, not character count."""
    frame = _network_config_frame("caf\u00e9")
    response = p2p.P2PNetworkConfigResponse(
        p2p.P2PResponse(bytearray(frame[: 8 + frame[7]]))
    )
    assert response.ssid == "caf\u00e9"


async def test_get_network_config_wrong_size_rejected() -> None:
    """A reply that is not the expected size raises instead of reading garbage."""
    with pytest.raises(P2PError, match="unexpected response size"):
        p2p.P2PNetworkConfigResponse(p2p.P2PResponse(bytearray(_packet(15, b"\x01"))))


async def test_set_network_config_sends_expected_bytes(device) -> None:
    """The request carries both fields null padded to 32 bytes, as stored."""
    response = await device(KEY).async_set_network_config("HomeNet", "s3cret")
    assert response.result is True

    request = RECEIVED[-1]
    assert request[5] == 16
    # 1 byte length + 32 byte field, twice.
    assert request[7] == 66
    assert len(request) == 8 + 66 + 1
    assert request.endswith(b"!")

    assert request[8] == len("HomeNet")
    assert request[9:41] == b"HomeNet".ljust(32, b"\x00")
    assert request[41] == len("s3cret")
    assert request[42:74] == b"s3cret".ljust(32, b"\x00")


async def test_set_network_config_open_network(device) -> None:
    """An empty network key is sent as a zero length field."""
    await device(KEY).async_set_network_config("OpenNet", "")

    request = RECEIVED[-1]
    assert request[8] == len("OpenNet")
    assert request[41] == 0
    assert request[42:74] == b"\x00" * 32


async def test_set_network_config_accepts_longest_values(device) -> None:
    """31 bytes is the longest value the device can store."""
    await device(KEY).async_set_network_config("A" * 31, "B" * 31)

    request = RECEIVED[-1]
    assert request[8] == 31
    assert request[41] == 31


@pytest.mark.parametrize(
    ("ssid", "password"),
    [
        ("A" * 32, "key"),
        ("ssid", "B" * 32),
        ("\u00e9" * 16, "key"),
    ],
)
async def test_set_network_config_rejects_oversized_values(
    device, ssid: str, password: str
) -> None:
    """Values too long for the device's fields are refused before sending."""
    with pytest.raises(InvalidNetworkConfigError, match="too long"):
        await device(KEY).async_set_network_config(ssid, password)
    assert not RECEIVED


async def test_set_network_config_rejects_empty_ssid(device) -> None:
    """An empty SSID is refused before sending."""
    with pytest.raises(InvalidNetworkConfigError, match="must not be empty"):
        await device(KEY).async_set_network_config("", "key")
    assert not RECEIVED


async def test_set_network_config_device_refusal(device) -> None:
    """A device that refuses the details reports a false result."""
    response = await device(KEY).async_set_network_config("HomeNet", "s3cret")
    assert response.result is True

    # The fake device refuses when the SSID length byte is zero, which the
    # client will not send, so drive the packet directly.
    raw = await device(KEY).async_get_response(
        P2PRequest(KEY, 16, 66, bytearray(66))
    )
    assert p2p.P2PConfirmationResponse(raw, 16).result is False


# ---------------------------------------------------------------------------
# Kept connection (keep_alive=True)
# ---------------------------------------------------------------------------


class _KeepAliveDevice:
    """Fake device that serves several requests per connection, as the firmware does.

    Every response ends with the trailing '!' the firmware sends.
    """

    def __init__(self) -> None:
        self.connections = 0
        self.requests = 0
        # Close the connection after this many replies on it (None = never).
        self.close_after: int | None = None
        # Close a fresh connection without replying (a refused private key).
        self.refuse = False

    async def handle(
        self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        self.connections += 1
        served = 0
        try:
            while True:
                header = await reader.readexactly(8)
                await reader.readexactly(header[7] + 1)  # payload + '!'
                if self.refuse:
                    # Like the firmware: read the request, then close on a bad key.
                    break
                self.requests += 1
                writer.write(_packet(1, _status_payload()) + b"!")
                await writer.drain()
                served += 1
                if self.close_after is not None and served >= self.close_after:
                    break
        except asyncio.IncompleteReadError:
            pass
        finally:
            writer.close()


@pytest.fixture
async def keep_alive_device() -> AsyncGenerator[tuple[_KeepAliveDevice, P2PDevice]]:
    """Start a keep-alive fake device and a keep_alive client pointed at it."""
    fake = _KeepAliveDevice()
    server = await asyncio.start_server(fake.handle, "127.0.0.1", 0)
    port = server.sockets[0].getsockname()[1]
    client = P2PDevice("127.0.0.1", port, KEY, keep_alive=True)
    yield fake, client
    await client.async_close()
    server.close()
    await server.wait_closed()


async def test_keep_alive_reuses_connection(keep_alive_device) -> None:
    """Several requests share one connection, and the trailer is consumed."""
    fake, client = keep_alive_device
    for _ in range(3):
        status = await client.async_get_status()
        assert status.packet == 1

    assert fake.requests == 3
    assert fake.connections == 1


async def test_keep_alive_reconnects_after_device_closes(keep_alive_device) -> None:
    """A connection the device closed (idle timeout, reboot) is replaced transparently."""
    fake, client = keep_alive_device
    fake.close_after = 1

    await client.async_get_status()
    await asyncio.sleep(0.05)  # let the close reach the client
    await client.async_get_status()

    assert fake.requests == 2
    assert fake.connections == 2


async def test_keep_alive_refused_key_on_fresh_connection(keep_alive_device) -> None:
    """Only a fresh connection closing without a reply is reported as a key problem."""
    fake, client = keep_alive_device
    fake.refuse = True

    with pytest.raises(P2PRequestError, match="check private key"):
        await client.async_get_status()


async def test_keep_alive_close(keep_alive_device) -> None:
    """async_close drops the connection; the next request opens a new one."""
    fake, client = keep_alive_device
    await client.async_get_status()
    await client.async_close()
    await client.async_get_status()

    assert fake.connections == 2


async def test_without_keep_alive_each_request_connects(device) -> None:
    """The default (config and options flows) still connects per request."""
    client = device(KEY)
    await client.async_get_status()
    await client.async_get_status()
    assert client._writer is None


async def test_status_parses_firmware() -> None:
    """Firmware 28+ status replies carry the firmware version at bytes 39-40."""
    payload = bytearray(_status_payload()) + bytes(9)  # full 36 byte payload
    payload[31:33] = (29).to_bytes(2, "little")  # frame bytes 39-40
    status = p2p.P2PStatusResponse(p2p.P2PResponse(bytearray(_packet(1, bytes(payload)))))
    assert status.firmware == 29


async def test_status_without_firmware_bytes() -> None:
    """A shorter status reply has no firmware version rather than garbage."""
    status = p2p.P2PStatusResponse(p2p.P2PResponse(bytearray(_packet(1, _status_payload()))))
    assert status.firmware is None
