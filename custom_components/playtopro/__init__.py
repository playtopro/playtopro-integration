"""The lichen playtopro integration."""

# To validate the integration, run:
# python3 -m script.hassfest --integration-path ./components/playtopro
# You have to set your target level in your manifest.json.
# To bypass the check so your integration will load, first set:
# "quality_scale":"internal"
# Then, tell home assistant to bypass the check.
# Locate script/hassfest/quality_scale.py
# Locate INTEGRATIONS_WITHOUT_SCALE, and add the domain name - playtopro.
# To confirm, rerun the following and you should get a pass:
# python3 -m script.hassfest --integration-path ./homeassistant/components/playtopro
# NOTE you must run this from the hacore folder.
# Finally, to have your integration included, run:
# python3 -m script.hassfest
# NOTE you must run this from the hacore folder.
# To confirm that your integration in now available, check:
# from the UI, go to Configuration -> Integrations, and click the + button. You should see your integration listed.
# Devices announce via zeroconfig (mDNS). Since HA is hosted inside a docker container, you need to emulate zeroconfig from the command line.
# From the terminal inside the docker container, install run:
# sudo apt update
# sudo apt install avahi-utils
# sudo mkdir -p /run/dbus
# sudo dbus-daemon --system --fork
# sudo avahi-daemon --no-chroot
# Now from a separate terminal, run the following command to announce your device:
# avahi-publish-service "lichen" _playtopro._tcp 1233 "serial=123456" "firmware=28"

# You can do this by running:
# sudo chown -R vscode ./playtopro
# NOTE To have your translations inclided into Home Assistant
# you must run:
# python3 -m script.translations develop

from __future__ import annotations

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry, ConfigEntryState
from homeassistant.const import CONF_PASSWORD, Platform
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import config_validation as cv, entity_registry as er
from homeassistant.helpers.typing import ConfigType

from .const import (
    ATTR_CONFIG_ENTRY_ID,
    CONF_SERIAL_NUMBER,
    CONF_SSID,
    DOMAIN,
    SERVICE_SET_WIFI,
)
from .coordinator import P2PDataUpdateCoordinator
from .P2PDevice import InvalidNetworkConfigError, P2PError

# NEW: import the helper functions
from .frontend import JSModuleRegistration

PLATFORMS: list[Platform] = [Platform.NUMBER, Platform.SENSOR, Platform.SWITCH]

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

SET_WIFI_SCHEMA = vol.Schema(
    {
        vol.Required(ATTR_CONFIG_ENTRY_ID): cv.string,
        vol.Required(CONF_SSID): cv.string,
        vol.Optional(CONF_PASSWORD, default=""): cv.string,
    }
)


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Register the integration's actions."""

    async def async_set_wifi(call: ServiceCall) -> None:
        """Set the WiFi network a device joins, the same as the options flow.

        The device drops off its current network to join the new one.
        """
        entry = hass.config_entries.async_get_entry(call.data[ATTR_CONFIG_ENTRY_ID])
        if entry is None or entry.domain != DOMAIN:
            raise ServiceValidationError(
                translation_domain=DOMAIN, translation_key="invalid_config_entry"
            )
        if entry.state is not ConfigEntryState.LOADED:
            raise ServiceValidationError(
                translation_domain=DOMAIN, translation_key="entry_not_loaded"
            )

        coordinator: P2PDataUpdateCoordinator = entry.runtime_data
        try:
            response = await coordinator.device.async_set_network_config(
                call.data[CONF_SSID], call.data[CONF_PASSWORD]
            )
        except InvalidNetworkConfigError as err:
            raise ServiceValidationError(
                translation_domain=DOMAIN, translation_key="invalid_network_config"
            ) from err
        except P2PError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN, translation_key="cannot_connect"
            ) from err

        if not response.result:
            raise HomeAssistantError(
                translation_domain=DOMAIN, translation_key="network_config_rejected"
            )

    hass.services.async_register(
        DOMAIN, SERVICE_SET_WIFI, async_set_wifi, schema=SET_WIFI_SCHEMA
    )
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up lichen playtopro from a config entry."""

    # Register static path so /playtopro/playtopro-card.js is served

    hass.data.setdefault(DOMAIN, {})
    _async_remove_eco_mode_factor_sensor(hass, entry)
    entry.runtime_data = P2PDataUpdateCoordinator(hass, entry=entry)
    await entry.runtime_data.async_config_entry_first_refresh()

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    # Register custom cards
    module_register = JSModuleRegistration(hass)
    await module_register.async_register()

    return True


def _async_remove_eco_mode_factor_sensor(
    hass: HomeAssistant, entry: ConfigEntry
) -> None:
    """Remove the read-only eco mode factor sensor.

    It was replaced by a number entity with the same unique id, which shows
    the factor and also sets it.
    """
    registry = er.async_get(hass)
    if entity_id := registry.async_get_entity_id(
        Platform.SENSOR, DOMAIN, f"{entry.data[CONF_SERIAL_NUMBER]}_eco_mode_factor"
    ):
        registry.async_remove(entity_id)


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a config entry."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
