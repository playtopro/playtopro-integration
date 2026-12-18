"""Tests for the playtopro actions."""

from unittest.mock import AsyncMock, MagicMock

import pytest

from homeassistant.components.playtopro.const import DOMAIN
from homeassistant.components.playtopro.P2PDevice import (
    InvalidNetworkConfigError,
    P2PRequestError,
)
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.setup import async_setup_component

from pytest_homeassistant.common import MockConfigEntry


@pytest.fixture
async def loaded_entry(
    hass: HomeAssistant, mock_config_entry: MockConfigEntry
) -> MockConfigEntry:
    """Register the actions and attach a loaded entry with a mocked device."""
    assert await async_setup_component(hass, DOMAIN, {})

    mock_config_entry.add_to_hass(hass)
    mock_config_entry.mock_state(hass, ConfigEntryState.LOADED)
    device = MagicMock()
    device.async_set_network_config = AsyncMock(return_value=MagicMock(result=True))
    mock_config_entry.runtime_data = MagicMock(device=device)
    return mock_config_entry


async def _set_wifi(hass: HomeAssistant, entry_id: str, **data) -> None:
    await hass.services.async_call(
        DOMAIN,
        "set_wifi",
        {"config_entry_id": entry_id, **data},
        blocking=True,
    )


async def test_set_wifi(hass: HomeAssistant, loaded_entry: MockConfigEntry) -> None:
    """The action sends the details to the device."""
    await _set_wifi(hass, loaded_entry.entry_id, ssid="NewNet", password="s3cret")

    loaded_entry.runtime_data.device.async_set_network_config.assert_awaited_once_with(
        "NewNet", "s3cret"
    )


async def test_set_wifi_open_network(
    hass: HomeAssistant, loaded_entry: MockConfigEntry
) -> None:
    """An omitted key is sent as an empty string."""
    await _set_wifi(hass, loaded_entry.entry_id, ssid="OpenNet")

    loaded_entry.runtime_data.device.async_set_network_config.assert_awaited_once_with(
        "OpenNet", ""
    )


async def test_set_wifi_unknown_entry(
    hass: HomeAssistant, loaded_entry: MockConfigEntry
) -> None:
    """An entry id that is not a playtopro entry is rejected."""
    with pytest.raises(ServiceValidationError) as err:
        await _set_wifi(hass, "not-an-entry", ssid="NewNet")
    assert err.value.translation_key == "invalid_config_entry"


async def test_set_wifi_entry_not_loaded(
    hass: HomeAssistant, loaded_entry: MockConfigEntry
) -> None:
    """A device that is not loaded is rejected before contacting it."""
    loaded_entry.mock_state(hass, ConfigEntryState.SETUP_RETRY)

    with pytest.raises(ServiceValidationError) as err:
        await _set_wifi(hass, loaded_entry.entry_id, ssid="NewNet")
    assert err.value.translation_key == "entry_not_loaded"
    loaded_entry.runtime_data.device.async_set_network_config.assert_not_awaited()


@pytest.mark.parametrize(
    ("side_effect", "result", "error", "translation_key"),
    [
        (InvalidNetworkConfigError("too long"), None, ServiceValidationError, "invalid_network_config"),
        (P2PRequestError("no route"), None, HomeAssistantError, "cannot_connect"),
        (None, False, HomeAssistantError, "network_config_rejected"),
    ],
)
async def test_set_wifi_errors(
    hass: HomeAssistant,
    loaded_entry: MockConfigEntry,
    side_effect: Exception | None,
    result: bool | None,
    error: type[Exception],
    translation_key: str,
) -> None:
    """Device problems raise translated errors."""
    device = loaded_entry.runtime_data.device
    if side_effect:
        device.async_set_network_config.side_effect = side_effect
    else:
        device.async_set_network_config.return_value = MagicMock(result=result)

    with pytest.raises(error) as err:
        await _set_wifi(hass, loaded_entry.entry_id, ssid="NewNet", password="s3cret")
    assert err.value.translation_key == translation_key
