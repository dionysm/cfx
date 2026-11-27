"""Battery protection level."""

from __future__ import annotations

from homeassistant.components.select import SelectEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import CfxConfigEntry
from .entity import CfxEntity
from .protocol import BATTERY_LEVELS


async def async_setup_entry(
    hass: HomeAssistant, entry: CfxConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    async_add_entities([CfxBatteryProtection(entry.runtime_data)])


class CfxBatteryProtection(CfxEntity, SelectEntity):
    _attr_name = "Batteriew\u00e4chter"
    _attr_entity_category = EntityCategory.CONFIG
    _attr_options = list(BATTERY_LEVELS)

    def __init__(self, coordinator) -> None:
        super().__init__(coordinator, "battery_protection")

    @property
    def current_option(self) -> str | None:
        level = self.coordinator.data.battery_protection
        if level < len(BATTERY_LEVELS):
            return BATTERY_LEVELS[level]
        return None

    async def async_select_option(self, option: str) -> None:
        await self.coordinator.async_set_battery_protection(
            BATTERY_LEVELS.index(option)
        )
