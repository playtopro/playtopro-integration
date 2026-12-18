"""Tests for playtopro entry setup."""

from homeassistant.components.playtopro import _async_remove_eco_mode_factor_sensor
from homeassistant.components.playtopro.const import DOMAIN
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er

from .conftest import SERIAL

from pytest_homeassistant.common import MockConfigEntry


async def test_eco_mode_factor_sensor_removed(
    hass: HomeAssistant, mock_config_entry: MockConfigEntry
) -> None:
    """The old read-only sensor goes; the number with the same id stays."""
    mock_config_entry.add_to_hass(hass)
    registry = er.async_get(hass)
    unique_id = f"{SERIAL}_eco_mode_factor"
    sensor = registry.async_get_or_create(
        Platform.SENSOR, DOMAIN, unique_id, config_entry=mock_config_entry
    )
    number = registry.async_get_or_create(
        Platform.NUMBER, DOMAIN, unique_id, config_entry=mock_config_entry
    )

    _async_remove_eco_mode_factor_sensor(hass, mock_config_entry)

    assert registry.async_get(sensor.entity_id) is None
    assert registry.async_get(number.entity_id) is not None


async def test_eco_mode_factor_sensor_already_gone(
    hass: HomeAssistant, mock_config_entry: MockConfigEntry
) -> None:
    """Nothing to remove is not an error."""
    mock_config_entry.add_to_hass(hass)

    _async_remove_eco_mode_factor_sensor(hass, mock_config_entry)
