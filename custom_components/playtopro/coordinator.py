"""DataUpdateCoordinator for P2PDevice."""

from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST, CONF_PORT
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .const import (
    CONF_FIRMWARE,
    CONF_PRIVATE_KEY,
    CONF_SERIAL_NUMBER,
    DOMAIN,
    LOGGER,
    SCAN_INTERVAL,
)
from .P2PDevice import P2PConfirmationResponse, P2PDevice, P2PError, P2PStatusResponse


class P2PDataUpdateCoordinator(DataUpdateCoordinator):
    """Class to manage fetching P2P data from single endpoint."""

    device: P2PDevice
    status_response: P2PStatusResponse | None

    def __init__(
        self,
        hass: HomeAssistant,
        *,
        entry: ConfigEntry,
    ) -> None:
        """Initialize global P2P data updater."""

        # self.unsub: CALLBACK_TYPE | None = None

        super().__init__(
            hass,
            LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=SCAN_INTERVAL,
        )

        self.status_response = None

    async def _async_setup(self):
        """Setup the coordinator."""
        self.device = P2PDevice(
            ipv4=self.config_entry.data[CONF_HOST],
            port=self.config_entry.data[CONF_PORT],
            private_key=self.config_entry.data[
                CONF_PRIVATE_KEY
            ],  # , session=async_get_clientsession(hass)
            keep_alive=True,
        )

    async def async_shutdown(self) -> None:
        """Close the kept device connection when the entry unloads."""
        await super().async_shutdown()
        if (device := getattr(self, "device", None)) is not None:
            await device.async_close()

    async def _async_update_data(self) -> dict[str, Any]:
        """Fetch data from P2PDevice ."""
        try:
            self.status_response: P2PStatusResponse = (
                await self.device.async_get_status()
            )

            data: dict[str, Any] = {}
            data["status"] = self.status_response
        except P2PError as e:
            raise UpdateFailed(f"Unable to update data: {e.error}") from e
        else:
            self._async_update_firmware(self.status_response.firmware)
            return data

    def _async_update_firmware(self, firmware: int | None) -> None:
        """Keep the stored firmware version current.

        Zeroconf also updates it, but only when mDNS reaches Home Assistant,
        so take it from the status reply as well.
        """
        entry = self.config_entry
        if firmware is None or int(entry.data[CONF_FIRMWARE]) == firmware:
            return

        LOGGER.info(
            "Device %s firmware changed from %s to %s",
            entry.data[CONF_SERIAL_NUMBER],
            entry.data[CONF_FIRMWARE],
            firmware,
        )
        self.hass.config_entries.async_update_entry(
            entry, data={**entry.data, CONF_FIRMWARE: firmware}
        )

        device_registry = dr.async_get(self.hass)
        for device in dr.async_entries_for_config_entry(
            device_registry, entry.entry_id
        ):
            device_registry.async_update_device(device.id, sw_version=str(firmware))

    async def async_set_zone_manual_mode(self, zone: int, state: bool) -> bool:
        """Set zone manual mode."""
        try:
            response: P2PConfirmationResponse = (
                await self.device.async_set_zone_manual_mode(zone, state)
            )

            # Check the result and update the stored status for the device
            if response.result:
                if self.status_response is not None:
                    self.status_response.zones[zone].manual_mode_active = state
                    self.async_set_updated_data({"status": self.status_response})

                # Don't refresh immediately: the device takes 1-4 seconds to
                # apply the change, so an immediate status read returns the
                # old state and the switch flips back. The regular poll
                # reconciles with the device instead.
                return True
            return False

        except P2PError as error:
            raise HomeAssistantError(f"Unable to set zone manual mode: {error.error}") from error
        else:
            return response.result

    async def async_set_auto_mode(self, state: bool) -> bool:
        """Set device auto mode."""
        try:
            response: P2PConfirmationResponse = await self.device.async_set_auto_mode(
                state
            )

            # Check the result and update the stored status for the device
            if response.result:
                if self.status_response is not None:
                    self.status_response.system_auto = state
                    self.async_set_updated_data({"status": self.status_response})
                return True
            return False

        except P2PError as error:
            raise HomeAssistantError(f"Unable to set auto mode: {error.error}") from error
        else:
            return response.result

    async def async_set_zone_auto_mode(self, zone: int, state: bool) -> bool:
        """Set zone auto mode."""
        try:
            response: P2PConfirmationResponse = (
                await self.device.async_set_zone_auto_mode(zone, state)
            )

            # Check the result and update the stored status for the device
            if response.result:
                if self.status_response is not None:
                    self.status_response.zones[zone].auto_mode = state
                    self.async_set_updated_data({"status": self.status_response})
                return True
            return False

        except P2PError as error:
            raise HomeAssistantError(f"Unable to set zone auto mode: {error.error}") from error
        else:
            return response.result

    async def async_set_eco_mode(self, state: bool) -> bool:
        """Set device eco mode."""
        try:
            response: P2PConfirmationResponse = await self.device.async_set_eco_mode(
                state
            )

            # Check the result and update the stored status for the device
            if response.result:
                if self.status_response is not None:
                    self.status_response.eco_mode = state
                    self.async_set_updated_data({"status": self.status_response})
                return True
            return False

        except P2PError as error:
            raise HomeAssistantError(f"Unable to set eco mode: {error.error}") from error
        else:
            return response.result

    async def async_set_eco_mode_factor(self, factor: int) -> bool:
        """Set the eco mode factor, the percentage of run time used in eco mode."""
        try:
            response: P2PConfirmationResponse = (
                await self.device.async_set_eco_mode_factor(factor)
            )
        except P2PError as error:
            raise HomeAssistantError(
                f"Unable to set eco mode factor: {error.error}"
            ) from error

        if not response.result:
            raise HomeAssistantError("The device rejected the eco mode factor")

        if self.status_response is not None:
            self.status_response.eco_mode_factor = factor
            self.async_set_updated_data({"status": self.status_response})
        return True

    async def async_set_zone_eco_mode(self, zone: int, state: bool) -> bool:
        """Set zone eco mode."""
        try:
            response: P2PConfirmationResponse = (
                await self.device.async_set_zone_eco_mode(zone, state)
            )

            # Check the result and update the stored status for the device
            if response.result:
                if self.status_response is not None:
                    self.status_response.zones[zone].eco_mode = state
                    self.async_set_updated_data({"status": self.status_response})
                return True
            return False

        except P2PError as error:
            raise HomeAssistantError(f"Unable to set zone eco mode: {error.error}") from error
        else:
            return response.result

    async def async_set_zone_sleep_mode(self, zone: int, state: bool) -> bool:
        """Set zone sleep mode."""
        try:
            response: P2PConfirmationResponse = (
                await self.device.async_set_zone_sleep_mode(zone, state)
            )

            # Check the result and update the stored status for the device
            if response.result:
                if self.status_response is not None:
                    self.status_response.zones[zone].sleep_mode = state
                    self.async_set_updated_data({"status": self.status_response})
                return True
            return False

        except P2PError as error:
            raise HomeAssistantError(f"Unable to set zone sleep mode: {error.error}") from error
        else:
            return response.result
