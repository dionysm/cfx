"""Temperature sensor."""

from __future__ import annotations

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.const import UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import CfxConfigEntry
from .entity import CfxEntity


async def async_setup_entry(
    hass: HomeAssistant, entry: CfxConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    async_add_entities([CfxTemperature(entry.runtime_data)])


class CfxTemperature(CfxEntity, SensorEntity):
    _attr_name = "Temperatur"
    _attr_device_class = SensorDeviceClass.TEMPERATURE
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_native_unit_of_measurement = UnitOfTemperature.CELSIUS

    def __init__(self, coordinator) -> None:
        super().__init__(coordinator, "temperature")

    @property
    def native_value(self) -> float:
        return self.coordinator.data.current_c

    @property
    def extra_state_attributes(self) -> dict[str, str]:
        """Raw frame, handy for decoding the still unknown bytes."""
        return {"raw": self.coordinator.data.raw.hex(" ")}
