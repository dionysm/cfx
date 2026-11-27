"""Compressor running sensor."""

from __future__ import annotations

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import CfxConfigEntry
from .entity import CfxEntity


async def async_setup_entry(
    hass: HomeAssistant, entry: CfxConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    async_add_entities([CfxCompressor(entry.runtime_data)])


class CfxCompressor(CfxEntity, BinarySensorEntity):
    _attr_name = "Kompressor"
    _attr_device_class = BinarySensorDeviceClass.RUNNING

    def __init__(self, coordinator) -> None:
        super().__init__(coordinator, "compressor")

    @property
    def is_on(self) -> bool:
        return self.coordinator.data.compressor_on
