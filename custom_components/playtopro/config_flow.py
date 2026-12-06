"""Config flow for the playtopro integration."""

from __future__ import annotations

import logging
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.const import CONF_HOST, CONF_PASSWORD, CONF_PORT
from homeassistant.core import callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.selector import (
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)
from homeassistant.helpers.service_info.zeroconf import ZeroconfServiceInfo

from .const import (
    CONF_FIRMWARE,
    CONF_PRIVATE_KEY,
    CONF_SERIAL_NUMBER,
    CONF_SSID,
    DOMAIN,
)
from .P2PDevice import (
    NETWORK_VALUE_MAX_SIZE,
    InvalidNetworkConfigError,
    P2PConfirmationResponse,
    P2PDevice,
    P2PError,
    P2PNetworkConfigResponse,
    P2PRequestError,
)
from .P2PFlowBase import P2PFlowBase

_LOGGER = logging.getLogger(__name__)

DEFAULT_PORT = 1233

OPTIONS_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_HOST): str,
        vol.Required(CONF_PORT, default=DEFAULT_PORT): int,
        vol.Required(CONF_SERIAL_NUMBER): int,
    }
)


# Lengths are checked against the device's field sizes when the request is
# built, so a multi-byte SSID that fits in 31 characters but not 31 bytes is
# caught too.
WIFI_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_SSID): TextSelector(
            TextSelectorConfig(type=TextSelectorType.TEXT)
        ),
        vol.Optional(CONF_PASSWORD, default=""): TextSelector(
            TextSelectorConfig(type=TextSelectorType.PASSWORD)
        ),
    }
)


def _entry_title(serial_number: int | str) -> str:
    """Return the name used for a device's entry and its discovery card."""
    return f"Lichen {serial_number}"


# ---------------------------------------------------------------------------
# CONFIG FLOW
# ---------------------------------------------------------------------------


class P2PConfigFlow(ConfigFlow, P2PFlowBase, domain=DOMAIN):
    """Handle a config flow for Lichen PlayToPro."""

    VERSION = 1

    def __init__(self) -> None:
        """Initialize the config flow."""
        super().__init__()
        # Required so HA doesn't complain about dynamic attributes
        self._discovered_info: dict[str, Any] | None = None

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        """Get the options flow for this handler."""
        return P2POptionsFlowHandler(config_entry)

    # -----------------------------------------------------------------------
    # ZEROCONF DISCOVERY
    # -----------------------------------------------------------------------
    async def async_step_zeroconf(
        self, discovery_info: ZeroconfServiceInfo
    ) -> ConfigFlowResult:
        """Handle zeroconf discovery of a Lichen PlayToPro device."""
        _LOGGER.debug("Zeroconf discovery received: %s", discovery_info)

        # 1) Load discovered information
        host: str = discovery_info.host
        port: int = int(discovery_info.port)
        serial_number: str = discovery_info.properties.get("serial")
        firmware: int = int(discovery_info.properties.get("firmware"))

        # 2) Bind this discovery to a stable unique_id
        await self.async_set_unique_id(serial_number)

        # 3) If this serial number is already configured, apply any changed
        #    host/port/firmware to that entry and abort. Only the entry with
        #    this unique_id is touched, and HA only updates and reloads it when
        #    the data actually changes.
        self._abort_if_unique_id_configured(
            updates={
                CONF_HOST: host,
                CONF_PORT: port,
                CONF_FIRMWARE: firmware,
            }
        )

        # 4) New device → ask user to confirm. Name the discovery card after the
        #    device so several discovered devices can be told apart.
        self.context["title_placeholders"] = {"name": _entry_title(serial_number)}
        self._discovered_info = {
            CONF_HOST: host,
            CONF_PORT: port,
            CONF_SERIAL_NUMBER: serial_number,
            CONF_FIRMWARE: firmware,
        }

        return await self.async_step_confirm()

    # -----------------------------------------------------------------------
    # CONFIRMATION STEP (shared by Zeroconf)
    # -----------------------------------------------------------------------
    async def async_step_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle the confirmation step for a Lichen PlayToPro device."""
        errors: dict[str, str] = {}

        if user_input is not None:
            host: str = user_input[CONF_HOST]
            port: int = int(user_input[CONF_PORT])
            serial_number: int = int(user_input[CONF_SERIAL_NUMBER])

            if await self._async_validate_input(
                errors, host, port, serial_number, self._async_current_entries()
            ):
                # Bind this config to a stable unique_id
                await self.async_set_unique_id(str(serial_number))

                self._abort_if_unique_id_configured()

                data: dict[str, Any] | None = await self._async_validate_device(
                    errors, host, port, serial_number
                )

                if data is not None:
                    return self.async_create_entry(
                        title=_entry_title(serial_number),
                        data=data,
                    )

        return self.async_show_form(
            step_id="confirm",
            data_schema=vol.Schema(
                {
                    vol.Required(
                        CONF_HOST, default=self._discovered_info[CONF_HOST]
                    ): str,
                    vol.Required(
                        CONF_PORT, default=int(self._discovered_info[CONF_PORT])
                    ): int,
                    vol.Required(
                        CONF_SERIAL_NUMBER,
                        default=int(self._discovered_info[CONF_SERIAL_NUMBER]),
                    ): int,
                }
            ),
            errors=errors,
        )

    # -----------------------------------------------------------------------
    # MANUAL SETUP
    # -----------------------------------------------------------------------
    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle the user step for a Lichen PlayToPro device."""
        errors: dict[str, str] = {}

        if user_input is not None:
            host: str = user_input[CONF_HOST]
            port: int = int(user_input[CONF_PORT])
            serial_number: int = int(user_input[CONF_SERIAL_NUMBER])

            if await self._async_validate_input(
                errors, host, port, serial_number, self._async_current_entries()
            ):
                # Bind this config to a stable unique_id. Don't abort if a
                # discovery flow for the same device is pending; HA removes
                # that flow once this entry is created.
                await self.async_set_unique_id(
                    str(serial_number), raise_on_progress=False
                )

                data: dict[str, Any] | None = await self._async_validate_device(
                    errors, host, int(port), int(serial_number)
                )

                if data is not None:
                    return self.async_create_entry(
                        title=_entry_title(serial_number),
                        data=data,
                    )

            return self.async_show_form(
                step_id="user",
                data_schema=vol.Schema(
                    {
                        vol.Required(CONF_HOST, default=host): str,
                        vol.Required(CONF_PORT, default=port): int,
                        vol.Required(CONF_SERIAL_NUMBER, default=serial_number): int,
                    }
                ),
                errors=errors,
            )

        return self.async_show_form(step_id="user", data_schema=OPTIONS_SCHEMA)


# ---------------------------------------------------------------------------
# OPTIONS FLOW
# ---------------------------------------------------------------------------


class P2POptionsFlowHandler(OptionsFlow, P2PFlowBase):
    """Handle PlayToPro options."""

    def __init__(self, config_entry: ConfigEntry) -> None:
        """Initialize the options flow."""
        self.entry = config_entry

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Let the user choose what to configure."""
        return self.async_show_menu(
            step_id="init",
            menu_options=["connection", "wifi"],
        )

    # -----------------------------------------------------------------------
    # CONNECTION DETAILS
    # -----------------------------------------------------------------------
    async def async_step_connection(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle the connection details step for a Lichen PlayToPro device."""
        errors: dict[str, str] = {}

        if user_input is not None:
            host: str = user_input[CONF_HOST]
            port: int = int(user_input[CONF_PORT])
            serial_number: int = int(self.entry.data[CONF_SERIAL_NUMBER])

            data: dict[str, Any] | None = await self._async_validate_device(
                errors, host, port, serial_number
            )

            if data is not None:
                # Update
                self.hass.config_entries.async_update_entry(
                    entry=self.entry,
                    data=data,
                )

                # Reload
                await self.hass.config_entries.async_reload(self.entry.entry_id)

                # Return
                return self.async_create_entry(title="", data={})

        # On an error, keep what the user entered rather than the stored values.
        current = user_input or self.entry.data

        return self.async_show_form(
            step_id="connection",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_HOST, default=current[CONF_HOST]): str,
                    vol.Required(CONF_PORT, default=current[CONF_PORT]): int,
                }
            ),
            errors=errors,
        )

    # -----------------------------------------------------------------------
    # WIFI NETWORK
    # -----------------------------------------------------------------------
    def _device(self) -> P2PDevice:
        """Return a device client built from the stored connection details."""
        return P2PDevice(
            ipv4=self.entry.data[CONF_HOST],
            port=int(self.entry.data[CONF_PORT]),
            private_key=int(self.entry.data[CONF_PRIVATE_KEY]),
        )

    async def async_step_wifi(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Set the WiFi network the device joins.

        The SSID is read back from the device so it can be shown as the
        default. The network key is never read back and never stored by Home
        Assistant: the device keeps it and only accepts writes.
        """
        errors: dict[str, str] = {}

        if user_input is not None:
            ssid: str = user_input[CONF_SSID]
            password: str = user_input.get(CONF_PASSWORD, "")

            device = self._device()

            try:
                response: P2PConfirmationResponse = (
                    await device.async_set_network_config(ssid, password)
                )
            except InvalidNetworkConfigError as err:
                _LOGGER.debug("Rejected network configuration: %s", err.error)
                errors["base"] = "invalid_network_config"
            except P2PRequestError as err:
                _LOGGER.debug("Setting network configuration failed: %s", err.error)
                errors["base"] = "cannot_connect"
            except P2PError as err:
                _LOGGER.warning(
                    "Setting network configuration failed: %s", err.error
                )
                errors["base"] = "unknown"
            else:
                if response.result:
                    return self.async_create_entry(title="", data={})
                errors["base"] = "network_config_rejected"

            # Keep what the user typed, minus the key, so a typo is easy to fix.
            return self.async_show_form(
                step_id="wifi",
                data_schema=self.add_suggested_values_to_schema(
                    WIFI_SCHEMA, {CONF_SSID: ssid}
                ),
                errors=errors,
                description_placeholders={"max_length": str(NETWORK_VALUE_MAX_SIZE)},
            )

        # Read the SSID the device currently holds so it can prefill the form.
        current_ssid = ""
        try:
            network_config: P2PNetworkConfigResponse = (
                await self._device().async_get_network_config()
            )
        except P2PError as err:
            # Not fatal: the user can still type the SSID.
            _LOGGER.debug("Unable to read network configuration: %s", err.error)
        else:
            current_ssid = network_config.ssid

        return self.async_show_form(
            step_id="wifi",
            data_schema=self.add_suggested_values_to_schema(
                WIFI_SCHEMA, {CONF_SSID: current_ssid}
            ),
            errors=errors,
            description_placeholders={"max_length": str(NETWORK_VALUE_MAX_SIZE)},
        )


class CannotConnect(HomeAssistantError):
    """Error to indicate we cannot connect."""
