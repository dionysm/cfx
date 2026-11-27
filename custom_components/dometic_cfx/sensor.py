"""Temperature and connection sensors."""

from __future__ import annotations

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.const import EntityCategory, UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import CfxConfigEntry
from .coordinator import STATUSES
from .entity import CfxEntity


async def async_setup_entry(
    hass: HomeAssistant, entry: CfxConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    async_add_entities(
        [CfxTemperature(entry.runtime_data), CfxConnection(entry.runtime_data)]
    )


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


class CfxConnection(CfxEntity, SensorEntity):
    """Why the cooler is or is not reachable; stays available when it is not."""

    _attr_translation_key = "connection"
    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = STATUSES
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_icon = "mdi:lan-connect"

    def __init__(self, coordinator) -> None:
        super().__init__(coordinator, "connection")

    @property
    def available(self) -> bool:
        return True

    @property
    def native_value(self) -> str:
        return self.coordinator.status

    @property
    def extra_state_attributes(self) -> dict[str, object]:
        coordinator = self.coordinator
        return {
            "letzter_erfolg": coordinator.last_success,
            "fehlversuche": coordinator.failures,
            "naechster_versuch_s": int(coordinator.update_interval.total_seconds()),
            "fehler": coordinator.last_error,
        }
