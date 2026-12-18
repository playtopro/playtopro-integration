"""Tests for the playtopro coordinator."""

from unittest.mock import AsyncMock, MagicMock

import pytest

from homeassistant.components.playtopro.const import CONF_FIRMWARE, DOMAIN
from homeassistant.components.playtopro.coordinator import P2PDataUpdateCoordinator
from homeassistant.components.playtopro.P2PDevice import P2PRequestError
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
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


def _coordinator_with_device(
    hass: HomeAssistant, entry: MockConfigEntry, result: bool = True
) -> P2PDataUpdateCoordinator:
    """A coordinator with a mocked device and a known status."""
    entry.add_to_hass(hass)
    coordinator = P2PDataUpdateCoordinator(hass, entry=entry)
    coordinator.device = MagicMock()
    coordinator.device.async_set_eco_mode_factor = AsyncMock(
        return_value=MagicMock(result=result)
    )
    coordinator.status_response = MagicMock(eco_mode_factor=100)
    return coordinator


async def test_set_eco_mode_factor_updates_status(
    hass: HomeAssistant, mock_config_entry: MockConfigEntry
) -> None:
    """A confirmed factor is sent and shown straight away."""
    coordinator = _coordinator_with_device(hass, mock_config_entry)

    assert await coordinator.async_set_eco_mode_factor(60) is True

    coordinator.device.async_set_eco_mode_factor.assert_awaited_once_with(60)
    assert coordinator.status_response.eco_mode_factor == 60
    assert coordinator.data["status"].eco_mode_factor == 60


async def test_set_eco_mode_factor_rejected(
    hass: HomeAssistant, mock_config_entry: MockConfigEntry
) -> None:
    """A refusal from the device raises and leaves the status alone."""
    coordinator = _coordinator_with_device(hass, mock_config_entry, result=False)

    with pytest.raises(HomeAssistantError):
        await coordinator.async_set_eco_mode_factor(60)

    assert coordinator.status_response.eco_mode_factor == 100


async def test_set_eco_mode_factor_device_error(
    hass: HomeAssistant, mock_config_entry: MockConfigEntry
) -> None:
    """A communication failure is raised as a Home Assistant error."""
    coordinator = _coordinator_with_device(hass, mock_config_entry)
    coordinator.device.async_set_eco_mode_factor.side_effect = P2PRequestError(
        "Timed out waiting for device"
    )

    with pytest.raises(HomeAssistantError):
        await coordinator.async_set_eco_mode_factor(60)
