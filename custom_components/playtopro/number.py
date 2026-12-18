"""P2P Number entities."""

from homeassistant.components.number import NumberEntity, NumberMode
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import PERCENTAGE, EntityCategory
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import CONF_SERIAL_NUMBER
from .coordinator import P2PDataUpdateCoordinator
from .entity import P2PEntity
from .P2PDevice import ECO_MODE_FACTOR_MAX, ECO_MODE_FACTOR_MIN, P2PStatusResponse


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up P2P numbers based on a config entry."""
    coordinator = entry.runtime_data

    async_add_entities([P2PEcoModeFactor(coordinator)])


class P2PEcoModeFactor(P2PEntity, NumberEntity):
    """Percentage of each scheduled run time a zone waters for in eco mode."""

    _attr_icon = "mdi:water-percent"
    _attr_has_entity_name = True
    _attr_entity_category = EntityCategory.CONFIG
    _attr_native_min_value = ECO_MODE_FACTOR_MIN
    _attr_native_max_value = ECO_MODE_FACTOR_MAX
    _attr_native_step = 1
    _attr_native_unit_of_measurement = PERCENTAGE
    _attr_mode = NumberMode.SLIDER

    def __init__(self, coordinator: P2PDataUpdateCoordinator) -> None:
        """Initialize the number."""
        super().__init__(coordinator)
        if self.coordinator.config_entry is not None:
            serial_number: str = self.coordinator.config_entry.data[CONF_SERIAL_NUMBER]
            # Same unique id the read-only sensor used, on the number platform.
            self._attr_unique_id = f"{serial_number}_eco_mode_factor"
            self._attr_name = "Eco Mode Factor"
        self._update_from_status()

    def _update_from_status(self) -> None:
        if self.coordinator.data is not None and self.coordinator.data["status"]:
            status_response: P2PStatusResponse = self.coordinator.data["status"]
            self._attr_native_value = status_response.eco_mode_factor

    @callback
    def _handle_coordinator_update(self) -> None:
        self._update_from_status()
        self.async_write_ha_state()

    async def async_set_native_value(self, value: float) -> None:
        """Send the new eco mode factor to the device."""
        await self.coordinator.async_set_eco_mode_factor(int(round(value)))
