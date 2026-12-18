"""Tests for the playtopro coordinator."""

import pytest

from homeassistant.components.playtopro.const import CONF_FIRMWARE, DOMAIN
from homeassistant.components.playtopro.coordinator import P2PDataUpdateCoordinator
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr

from .conftest import FIRMWARE, SERIAL

from pytest_homeassistant.common import MockConfigEntry


@pytest.fixture
def device_entry(
    hass: HomeAssistant, mock_config_entry: MockConfigEntry
) -> dr.DeviceEntry:
    """Register the entry and its device, as the entities do."""
    mock_config_entry.add_to_hass(hass)
    return dr.async_get(hass).async_get_or_create(
        config_entry_id=mock_config_entry.entry_id,
        identifiers={(DOMAIN, SERIAL)},
        sw_version=str(FIRMWARE),
    )


async def test_firmware_refreshed_from_status(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    device_entry: dr.DeviceEntry,
) -> None:
    """A new firmware version in the status reply updates the entry and device."""
    coordinator = P2PDataUpdateCoordinator(hass, entry=mock_config_entry)

    coordinator._async_update_firmware(FIRMWARE + 1)

    assert mock_config_entry.data[CONF_FIRMWARE] == FIRMWARE + 1
    assert dr.async_get(hass).async_get(device_entry.id).sw_version == str(FIRMWARE + 1)


@pytest.mark.parametrize("firmware", [FIRMWARE, None])
async def test_firmware_unchanged_or_unknown(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    device_entry: dr.DeviceEntry,
    firmware: int | None,
) -> None:
    """The same version, or none in the reply, changes nothing."""
    coordinator = P2PDataUpdateCoordinator(hass, entry=mock_config_entry)

    coordinator._async_update_firmware(firmware)

    assert mock_config_entry.data[CONF_FIRMWARE] == FIRMWARE
    assert dr.async_get(hass).async_get(device_entry.id).sw_version == str(FIRMWARE)
