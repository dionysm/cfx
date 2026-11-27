"""Climate entity: target temperature and compressor state."""

from __future__ import annotations

from typing import Any

from homeassistant.components.climate import (
    ClimateEntity,
    ClimateEntityFeature,
    HVACAction,
    HVACMode,
)
from homeassistant.const import ATTR_TEMPERATURE, UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import CfxConfigEntry
from .const import MAX_TEMP_C, MIN_TEMP_C
from .entity import CfxEntity


async def async_setup_entry(
    hass: HomeAssistant, entry: CfxConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    async_add_entities([CfxClimate(entry.runtime_data)])


class CfxClimate(CfxEntity, ClimateEntity):
    _attr_name = None
    _attr_native_temperature_unit = UnitOfTemperature.CELSIUS
    _attr_hvac_modes = [HVACMode.OFF, HVACMode.COOL]
    _attr_supported_features = (
        ClimateEntityFeature.TARGET_TEMPERATURE
        | ClimateEntityFeature.TURN_ON
        | ClimateEntityFeature.TURN_OFF
    )
    _attr_min_temp = MIN_TEMP_C
    _attr_max_temp = MAX_TEMP_C
    _attr_target_temperature_step = 1

    def __init__(self, coordinator) -> None:
        super().__init__(coordinator, "climate")

    @property
    def native_current_temperature(self) -> float:
        return self.coordinator.data.current_c

    @property
    def native_target_temperature(self) -> float:
        return self.coordinator.data.target_c

    @property
    def hvac_mode(self) -> HVACMode:
        return HVACMode.COOL if self.coordinator.data.power_on else HVACMode.OFF

    @property
    def hvac_action(self) -> HVACAction:
        if not self.coordinator.data.power_on:
            return HVACAction.OFF
        if self.coordinator.data.compressor_on:
            return HVACAction.COOLING
        return HVACAction.IDLE

    async def async_set_hvac_mode(self, hvac_mode: HVACMode) -> None:
        await self.coordinator.async_set_power(hvac_mode != HVACMode.OFF)

    async def async_turn_on(self) -> None:
        await self.coordinator.async_set_power(True)

    async def async_turn_off(self) -> None:
        await self.coordinator.async_set_power(False)

    async def async_set_temperature(self, **kwargs: Any) -> None:
        if (temp := kwargs.get(ATTR_TEMPERATURE)) is not None:
            await self.coordinator.async_set_temperature(temp)
