"""P2P Connection Hub."""

import asyncio
import contextlib

from homeassistant.exceptions import HomeAssistantError

# Seconds allowed for connect + send + receive of one request.
REQUEST_TIMEOUT = 5
# '$' + serial (4 bytes) + packet + packet counter + length.
RESPONSE_HEADER_SIZE = 8
# Every response frame ends with this byte, after the payload.
RESPONSE_TRAILER = ord("!")
# Highest byte index read by P2PStatusResponse.
STATUS_MIN_SIZE = 35
# Eco mode factor range, in percent. The firmware rejects values above 100.
ECO_MODE_FACTOR_MIN = 0
ECO_MODE_FACTOR_MAX = 100
# Network configuration field sizes, as stored by the device firmware.
# The firmware keeps the SSID and the pre-shared key in two 32 byte EEPROM
# fields and writes `length` bytes into them, so each value has to fit in 31
# bytes plus a terminator.
NETWORK_FIELD_SIZE = 32
NETWORK_VALUE_MAX_SIZE = NETWORK_FIELD_SIZE - 1
# Get Network Configuration payload: result, SSID length, 32 byte SSID.
NETWORK_CONFIG_PAYLOAD_SIZE = 2 + NETWORK_FIELD_SIZE
# Set Network Configuration payload: SSID length + SSID, key length + key.
SET_NETWORK_CONFIG_PAYLOAD_SIZE = 2 * (1 + NETWORK_FIELD_SIZE)


class P2PZone:
    """Defines an irrigation zone."""

    index: int
    on: bool
    auto_mode: bool
    eco_mode: bool
    sleep_mode: bool
    manual_mode_active: bool
    eco_mode_active: bool

    def __init__(self, index) -> None:
        """Initialize the Zone ready for use."""
        self.index = index


class P2PRequest:
    """Defines a request packet."""

    serial_number: int
    header: int
    packet: int
    length: int
    packet_counter: int
    data: bytearray

    def __init__(
        self, serial_number: int, packet: int, length: int, data: bytearray
    ) -> None:
        """Initialize the Request for use."""
        self.header = ord("$")
        self.serial_number = serial_number
        self.packet = packet
        self.packet_counter = 0
        self.length = length
        self.data = bytearray(self.length)
        if self.length > 0:
            self.data = data[0 : self.length]
        else:
            self.data = bytearray()

    def toBytes(self) -> bytearray:
        """Converts a request to a byte array ready for sending."""
        output: bytearray = bytearray()
        output = output + self.header.to_bytes(1, "little")
        output = output + self.serial_number.to_bytes(4, "little")
        output = output + self.packet.to_bytes(1, "little")
        output = output + self.packet_counter.to_bytes(1, "little")
        output = output + self.length.to_bytes(1, "little")
        if self.length > 0:
            output = output + self.data[0 : self.length]
        return output + b"!"


class P2PZoneManualModeRequest(P2PRequest):
    """Defines a zone manual mode request."""

    def __init__(self, serial_number: int, zone: int, state: bool) -> None:
        """Initialize the Request for use."""
        temp: bytearray = bytearray()
        temp = temp + state.to_bytes(1, "little")
        temp = temp + zone.to_bytes(1, "little")
        super().__init__(serial_number, 7, 2, temp)


class P2PAutoModeRequest(P2PRequest):
    """Defines a device auto mode request."""

    def __init__(self, serial_number: int, state: bool) -> None:
        """Initialize the Request for use."""
        temp: bytearray = bytearray()
        temp = temp + state.to_bytes(1, "little")
        super().__init__(serial_number, 5, 1, temp)


class P2PZoneAutoModeRequest(P2PRequest):
    """Defines a zone auto mode request."""

    def __init__(self, serial_number: int, zone: int, state: bool) -> None:
        """Initialize the Request for use."""
        temp: bytearray = bytearray()
        temp = temp + zone.to_bytes(1, "little")
        temp = temp + state.to_bytes(1, "little")
        super().__init__(serial_number, 6, 2, temp)


class P2PEcoModeRequest(P2PRequest):
    """Defines a device eco mode request."""

    def __init__(self, serial_number: int, state: bool) -> None:
        """Initialize the Request for use."""
        temp: bytearray = bytearray()
        temp = temp + state.to_bytes(1, "little")
        super().__init__(serial_number, 8, 1, temp)


class P2PZoneEcoModeRequest(P2PRequest):
    """Defines a zone eco mode request."""

    def __init__(self, serial_number: int, zone: int, state: bool) -> None:
        """Initialize the Request for use."""
        temp: bytearray = bytearray()
        temp = temp + zone.to_bytes(1, "little")
        temp = temp + state.to_bytes(1, "little")
        super().__init__(serial_number, 9, 2, temp)


class P2PEcoModeFactorRequest(P2PRequest):
    """Defines a device eco mode factor request.

    The factor is the percentage of each scheduled run time a zone waters
    for while eco mode is on (100 waters for the full time).
    """

    def __init__(self, serial_number: int, factor: int) -> None:
        """Initialize the Request for use."""
        if not ECO_MODE_FACTOR_MIN <= factor <= ECO_MODE_FACTOR_MAX:
            raise InvalidEcoModeFactorError(
                f"Eco mode factor must be between {ECO_MODE_FACTOR_MIN} and "
                f"{ECO_MODE_FACTOR_MAX}, got {factor}"
            )
        super().__init__(serial_number, 10, 1, bytearray([factor]))


class P2PZoneSleepModeRequest(P2PRequest):
    """Defines a zone sleep mode request."""

    def __init__(self, serial_number: int, zone: int, state: bool) -> None:
        """Initialize the Request for use."""
        temp: bytearray = bytearray()
        temp = temp + zone.to_bytes(1, "little")
        temp = temp + state.to_bytes(1, "little")
        super().__init__(serial_number, 14, 2, temp)


class P2PGetNetworkConfigRequest(P2PRequest):
    """Defines a get network configuration request."""

    def __init__(self, serial_number: int) -> None:
        """Initialize the Request for use."""
        super().__init__(serial_number, 15, 0, bytearray())


class P2PSetNetworkConfigRequest(P2PRequest):
    """Defines a set network configuration request.

    The payload is the SSID length followed by a fixed 32 byte SSID field,
    then the pre-shared key length followed by a fixed 32 byte key field.
    Both fields are null padded, which is what the firmware writes to EEPROM.
    """

    def __init__(self, serial_number: int, ssid: str, password: str) -> None:
        """Initialize the Request for use."""
        ssid_bytes = _encode_network_value(ssid, "SSID")
        password_bytes = _encode_network_value(password, "network key")

        if not ssid_bytes:
            raise InvalidNetworkConfigError("SSID must not be empty")

        temp: bytearray = bytearray()
        temp.append(len(ssid_bytes))
        temp = temp + ssid_bytes.ljust(NETWORK_FIELD_SIZE, b"\x00")
        temp.append(len(password_bytes))
        temp = temp + password_bytes.ljust(NETWORK_FIELD_SIZE, b"\x00")

        super().__init__(serial_number, 16, SET_NETWORK_CONFIG_PAYLOAD_SIZE, temp)


def _encode_network_value(value: str, field: str) -> bytes:
    """Encode an SSID or network key to the bytes the device stores.

    Lengths are counted in bytes, not characters, because the firmware copies
    raw bytes into a fixed size field.
    """
    encoded = value.encode("utf-8")
    if len(encoded) > NETWORK_VALUE_MAX_SIZE:
        raise InvalidNetworkConfigError(
            f"{field} is too long, the device accepts up to "
            f"{NETWORK_VALUE_MAX_SIZE} bytes"
        )
    return encoded


class P2PResponse:
    """Defines a response packet."""

    data: bytearray
    header: int
    serial_number: int
    packet: int
    packet_counter: int
    length: int

    def __init__(self, input: bytearray) -> None:
        """Initialize the Response for use."""
        self.data = input
        self.header = self.data[0]
        self.serial_number = int.from_bytes(self.data[1:5], "little")
        self.packet = int.from_bytes([self.data[5]], "little")
        self.packet_counter = int.from_bytes([self.data[6]], "little")
        self.length = int.from_bytes([self.data[7]], "little")


class P2PFirmwareResponse(P2PResponse):
    """Firmware response packet."""

    firmware: int
    mode: int
    private_key: int

    def __init__(self, response: P2PResponse) -> None:
        """Takes a Response and parses out the current firmware."""

        super().__init__(response.data)
        if self.packet == 0:
            if self.length == 7:
                self.firmware = int.from_bytes(self.data[8:10], "little")
                self.mode = int.from_bytes([self.data[10]], "little")
                self.private_key = int.from_bytes(self.data[11:15], "little")
            else:
                raise P2PError(
                    f"Unable to get firmware response, unexpected response size: {self.length}"
                )

        else:
            raise P2PError(
                "Unable to get firmware response, unexpected response packet"
            )


class P2PConfirmationResponse(P2PResponse):
    """Confirmation response packet."""

    result: bool

    def __init__(self, response: P2PResponse, packet: int) -> None:
        """Takes a Response and parses out the confirmation."""

        super().__init__(response.data)
        if self.packet == packet:
            if self.length == 1:
                self.result = int.from_bytes([self.data[8]], "little") > 0
            else:
                raise P2PError(
                    "Unable to get confirmation response, unexpected response size"
                )

        else:
            raise P2PError(
                "Unable to get confirmation response, unexpected response packet"
            )


class P2PNetworkConfigResponse(P2PResponse):
    """Network configuration response packet."""

    result: bool
    ssid: str

    def __init__(self, response: P2PResponse) -> None:
        """Takes a Response and parses out the configured SSID."""

        super().__init__(response.data)

        if self.packet != 15:
            raise P2PError(
                "Unable to get network configuration, unexpected response packet"
            )

        if self.length != NETWORK_CONFIG_PAYLOAD_SIZE:
            raise P2PError(
                "Unable to get network configuration, unexpected response size: "
                f"{self.length}"
            )

        self.result = int.from_bytes([self.data[8]], "little") > 0
        ssid_length = int.from_bytes([self.data[9]], "little")

        if ssid_length > NETWORK_FIELD_SIZE:
            raise P2PError(
                f"Unable to get network configuration, bad SSID length: {ssid_length}"
            )

        # The field is null padded; only `ssid_length` bytes are meaningful.
        self.ssid = self.data[10 : 10 + ssid_length].decode("utf-8", errors="replace")


class P2PStatusResponse(P2PResponse):
    """Status response packet."""

    zones: list[P2PZone]
    system_run: bool
    system_auto: bool
    eco_mode: bool
    eco_mode_zones: int
    eco_mode_factor: int
    firmware: int | None

    def __init__(self, response: P2PResponse) -> None:
        """Takes a Response and parses out the current status."""

        super().__init__(response.data)

        if self.packet == 1:
            if len(self.data) < STATUS_MIN_SIZE:
                raise P2PError(
                    f"Unable to get status, response too short: {len(self.data)} bytes"
                )
            self.system_run = bool.from_bytes([self.data[8]], "little")
            self.system_auto = bool.from_bytes([self.data[9]], "little")
            self.actual_output = int.from_bytes([self.data[10]], "little")
            self.manual_mode_zones_active = int.from_bytes([self.data[11]], "little")
            self.auto_mode_zones = int.from_bytes([self.data[12]], "little")
            self.eco_mode = bool.from_bytes([self.data[13]], "little")
            self.eco_mode_zones = int.from_bytes([self.data[14]], "little")
            self.eco_mode_factor = int.from_bytes([self.data[15]], "little")
            self.eco_mode_zones_active = int.from_bytes([self.data[16]], "little")
            self.year = int.from_bytes(self.data[17:19], "little")
            self.month = int.from_bytes([self.data[19]], "little")
            self.day = int.from_bytes([self.data[20]], "little")
            self.day_of_week = int.from_bytes([self.data[21]], "little")
            self.hour = int.from_bytes([self.data[22]], "little")
            self.minute = int.from_bytes([self.data[23]], "little")
            self.second = int.from_bytes([self.data[24]], "little")
            self.sleep_mode = int.from_bytes([self.data[25]], "little")
            self.sleep_until_year = int.from_bytes(self.data[26:28], "little")
            self.sleep_until_month = int.from_bytes([self.data[28]], "little")
            self.sleep_until_day = int.from_bytes([self.data[29]], "little")
            self.sleep_until_day_of_week = int.from_bytes([self.data[30]], "little")
            # Firmware version, little endian, at bytes 39-40 of the frame.
            self.firmware = (
                int.from_bytes(self.data[39:41], "little")
                if len(self.data) >= 41
                else None
            )
            self.sleep_until_hour = int.from_bytes([self.data[31]], "little")
            self.sleep_until_minute = int.from_bytes([self.data[32]], "little")
            self.sleep_until_second = int.from_bytes([self.data[33]], "little")
            self.sleep_mode_zones = int.from_bytes([self.data[34]], "little")
            self.zones = []

            for x in range(8):
                zone = P2PZone(x)
                zone.on = ((self.actual_output >> x) & 0x01) > 0
                zone.manual_mode_active = (
                    (self.manual_mode_zones_active >> x) & 0x01
                ) > 0
                zone.auto_mode = ((self.auto_mode_zones >> x) & 0x01) > 0
                zone.eco_mode = ((self.eco_mode_zones >> x) & 0x01) > 0
                zone.eco_mode_active = ((self.eco_mode_zones_active >> x) & 0x01) > 0
                zone.sleep_mode = ((self.sleep_mode_zones >> x) & 0x01) > 0
                self.zones.append(zone)

        else:
            raise P2PError("Unable to get status, unexpected response")


class P2PDevice:
    """Class to communicate with the LichenHub API."""

    ipv4: str
    port: int
    private_key: int

    def __init__(
        self,
        ipv4: str,
        port: int,
        private_key: int,
        keep_alive: bool = False,
    ) -> None:
        """Initialize the API and store the auth so we can make requests.

        With keep_alive the TCP connection is kept open between requests. The
        device serves several requests per connection and closes it after
        about 6 s idle, so it suits a client that polls more often than that.
        """
        self.ipv4 = ipv4
        self.port = port
        self.private_key = private_key
        self.keep_alive = keep_alive
        self._lock = asyncio.Lock()
        self._reader: asyncio.StreamReader | None = None
        self._writer: asyncio.StreamWriter | None = None

    async def async_close(self) -> None:
        """Close the kept connection, if there is one."""
        async with self._lock:
            writer = self._writer
            self._drop_connection()
            if writer is not None:
                with contextlib.suppress(OSError):
                    await writer.wait_closed()

    def _drop_connection(self) -> None:
        """Forget the current connection and close it without waiting."""
        if self._writer is not None:
            self._writer.close()
        self._reader = None
        self._writer = None

    async def async_get_firmware(self) -> P2PFirmwareResponse:
        """Get the current status of the lichen play."""
        request: P2PRequest = P2PRequest(self.private_key, 0, 0, bytearray())

        response: P2PResponse = await self.async_get_response(request)

        return P2PFirmwareResponse(response)

    async def async_get_status(self) -> P2PStatusResponse:
        """Get the current status of the lichen play."""

        request: P2PRequest = P2PRequest(self.private_key, 1, 0, bytearray())
        try:
            response: P2PResponse = await self.async_get_response(request)
        except P2PRequestError as e:
            raise P2PRequestError(f"Unable to get status, {e.error}") from e
        return P2PStatusResponse(response)

    async def async_set_zone_manual_mode(
        self, zone: int, state: bool
    ) -> P2PConfirmationResponse:
        """Set manual mode for the given zone."""
        request: P2PZoneManualModeRequest = P2PZoneManualModeRequest(
            self.private_key, zone, state
        )

        response: P2PResponse = await self.async_get_response(request)

        return P2PConfirmationResponse(response, request.packet)

    async def async_set_auto_mode(self, state: bool) -> P2PConfirmationResponse:
        """Set device auto mode for the given."""
        request: P2PAutoModeRequest = P2PAutoModeRequest(self.private_key, state)

        response: P2PResponse = await self.async_get_response(request)

        return P2PConfirmationResponse(response, request.packet)

    async def async_set_zone_auto_mode(
        self, zone: int, state: bool
    ) -> P2PConfirmationResponse:
        """Set auto mode for the given zone."""
        request: P2PZoneAutoModeRequest = P2PZoneAutoModeRequest(
            self.private_key, zone, state
        )

        response: P2PResponse = await self.async_get_response(request)

        return P2PConfirmationResponse(response, request.packet)

    async def async_set_eco_mode(self, state: bool) -> P2PConfirmationResponse:
        """Set device eco mode for the given."""
        request: P2PEcoModeRequest = P2PEcoModeRequest(self.private_key, state)

        response: P2PResponse = await self.async_get_response(request)

        return P2PConfirmationResponse(response, request.packet)

    async def async_set_zone_eco_mode(
        self, zone: int, state: bool
    ) -> P2PConfirmationResponse:
        """Set eco mode for the given zone."""
        request: P2PZoneEcoModeRequest = P2PZoneEcoModeRequest(
            self.private_key, zone, state
        )

        response: P2PResponse = await self.async_get_response(request)

        return P2PConfirmationResponse(response, request.packet)

    async def async_set_eco_mode_factor(self, factor: int) -> P2PConfirmationResponse:
        """Set the eco mode factor, the percentage of run time used in eco mode."""
        request: P2PEcoModeFactorRequest = P2PEcoModeFactorRequest(
            self.private_key, factor
        )

        response: P2PResponse = await self.async_get_response(request)

        return P2PConfirmationResponse(response, request.packet)

    async def async_set_zone_sleep_mode(
        self, zone: int, state: bool
    ) -> P2PConfirmationResponse:
        """Set sleep mode for the given zone."""
        request: P2PZoneSleepModeRequest = P2PZoneSleepModeRequest(
            self.private_key, zone, state
        )

        response: P2PResponse = await self.async_get_response(request)

        return P2PConfirmationResponse(response, request.packet)

    async def async_get_network_config(self) -> P2PNetworkConfigResponse:
        """Get the WiFi network the device is configured to join."""
        request: P2PGetNetworkConfigRequest = P2PGetNetworkConfigRequest(
            self.private_key
        )

        response: P2PResponse = await self.async_get_response(request)

        return P2PNetworkConfigResponse(response)

    async def async_set_network_config(
        self, ssid: str, password: str
    ) -> P2PConfirmationResponse:
        """Set the WiFi network the device joins.

        The device stores the details and then re-applies its station
        configuration, so it drops off the current network for a few seconds
        and will not come back if the details are wrong.
        """
        request: P2PSetNetworkConfigRequest = P2PSetNetworkConfigRequest(
            self.private_key, ssid, password
        )

        response: P2PResponse = await self.async_get_response(request)

        return P2PConfirmationResponse(response, request.packet)

    async def async_get_response(self, request: P2PRequest) -> P2PResponse:
        """Send a request to the device and return its response.

        Uses non-blocking asyncio streams so the Home Assistant event loop is
        never blocked, applies an overall timeout, and serialises requests so
        a poll and a command never talk to the device at the same time.
        """
        async with self._lock:
            try:
                async with asyncio.timeout(REQUEST_TIMEOUT):
                    data = await self._async_exchange(request)
            except TimeoutError as err:
                # The stream may be part way through a frame, so never reuse it.
                self._drop_connection()
                raise P2PRequestError("Timed out waiting for device") from err
            except BaseException:
                self._drop_connection()
                raise
            finally:
                if not self.keep_alive:
                    self._drop_connection()

        response = P2PResponse(data)
        if response.header != ord("$"):
            raise P2PRequestError("Unexpected header")
        if response.packet != request.packet:
            raise P2PRequestError("Packet mismatch")
        return response

    async def _async_exchange(self, request: P2PRequest) -> bytearray:
        """Send the request and read one full response.

        A kept connection may have been closed by the device (idle timeout,
        reboot, network change), so a failure on it is retried once on a fresh
        connection. Only a fresh connection closing without a reply means the
        private key was refused.
        """
        if self._writer is not None:
            try:
                return await self._async_send_receive(request)
            except (asyncio.IncompleteReadError, OSError):
                self._drop_connection()

        try:
            self._reader, self._writer = await asyncio.open_connection(
                self.ipv4, self.port
            )
        except OSError as err:
            raise P2PRequestError("Connection failed") from err

        try:
            return await self._async_send_receive(request)
        except asyncio.IncompleteReadError as err:
            # The device closes the connection without replying when the
            # private key is wrong.
            raise P2PRequestError("No response, check private key") from err
        except OSError as err:
            raise P2PRequestError("Failed to send request") from err

    async def _async_send_receive(self, request: P2PRequest) -> bytearray:
        """Write one request on the open connection and read its response."""
        assert self._reader is not None and self._writer is not None
        self._writer.write(request.toBytes())
        await self._writer.drain()

        # Header is 8 bytes: '$', serial (4), packet, counter, length.
        # Then read exactly `length` payload bytes.
        header = await self._reader.readexactly(RESPONSE_HEADER_SIZE)
        payload = await self._reader.readexactly(header[7])

        # On a kept connection the trailing '!' must be consumed too, or it
        # would be read as the start of the next response.
        if self.keep_alive:
            trailer = await self._reader.readexactly(1)
            if trailer[0] != RESPONSE_TRAILER:
                raise P2PRequestError("Unexpected trailer")

        return bytearray(header + payload)


class ConnectionFailed(HomeAssistantError):
    """Raised when an update has failed."""


class P2PError(HomeAssistantError):
    """Base class for P2P exceptions."""

    def __init__(self, error: str) -> None:
        """Initialize error."""
        super().__init__(error)
        self.error = error


class P2PRequestError(P2PError):
    """Error Requesting packet."""


class DeviceNotFoundError(P2PError):
    """No device found."""


class InvalidPrivateKeyError(P2PError):
    """Invalid private key."""


class InvalidNetworkConfigError(P2PError):
    """Invalid SSID or network key."""


class InvalidEcoModeFactorError(P2PError):
    """Eco mode factor outside the range the device accepts."""
