"""Humidifier platform for AUX Cloud dehumidifiers."""

from typing import Any

from homeassistant.components.humidifier import (
    HumidifierDeviceClass,
    HumidifierEntity,
    HumidifierEntityDescription,
)
from homeassistant.components.humidifier.const import HumidifierEntityFeature
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .api.models import AuxDevice
from .const import DOMAIN
from .coordinator import AuxCloudConfigEntry
from .devices import (
    DM_HUMIDITY_AMBIENT,
    DM_HUMIDITY_MAX,
    DM_HUMIDITY_MIN,
    DM_HUMIDITY_STEP,
    DM_HUMIDITY_TARGET,
    DM_MODE,
    DM_MODE_CONTINUOUS,
    DM_MODE_DRYING,
    DM_MODE_ECO,
    DM_MODE_MANUAL,
    DM_MODE_QUIET,
    DM_MODE_SMART,
    DM_POWER,
    DeviceType,
    dehumidifier_mode_command,
    dehumidifier_modes,
    get_device_profile,
)
from .entity import BaseEntity, setup_dynamic_entities

PARALLEL_UPDATES = 0

DEHUMIDIFIER_DESCRIPTION = HumidifierEntityDescription(
    key="dehumidifier",
    translation_key="aux_dehumidifier",
    device_class=HumidifierDeviceClass.DEHUMIDIFIER,
)

MODE_BY_VALUE = {
    DM_MODE_SMART: "smart",
    DM_MODE_CONTINUOUS: "continuous",
    DM_MODE_ECO: "eco",
    DM_MODE_MANUAL: "manual",
    DM_MODE_QUIET: "quiet",
    DM_MODE_DRYING: "drying",
}
VALUE_BY_MODE = {mode: value for value, mode in MODE_BY_VALUE.items()}


async def async_setup_entry(
    _hass: HomeAssistant,
    entry: AuxCloudConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the AUX humidifier platform."""
    coordinator = entry.runtime_data

    def entities_for_device(device: AuxDevice) -> list[AuxDehumidifierEntity]:
        if get_device_profile(device).device_type is not DeviceType.DEHUMIDIFIER:
            return []
        return [
            AuxDehumidifierEntity(
                coordinator, device["endpointId"], DEHUMIDIFIER_DESCRIPTION
            )
        ]

    setup_dynamic_entities(entry, coordinator, async_add_entities, entities_for_device)


class AuxDehumidifierEntity(BaseEntity, HumidifierEntity):
    """AUX Cloud dehumidifier."""

    _attr_min_humidity = DM_HUMIDITY_MIN
    _attr_max_humidity = DM_HUMIDITY_MAX
    _attr_target_humidity_step = DM_HUMIDITY_STEP
    _attr_supported_features = HumidifierEntityFeature.MODES

    @property
    def available_modes(self) -> list[str]:
        """Return the modes this unit supports."""
        return [MODE_BY_VALUE[mode] for mode in dehumidifier_modes(self._device)]

    @property
    def is_on(self) -> bool | None:
        """Return whether the dehumidifier is running."""
        value = self._get_device_params().get(DM_POWER)
        return value == 1 if value is not None else None

    @property
    def mode(self) -> str | None:
        """Return the current mode."""
        value = self._get_device_params().get(DM_MODE)
        return MODE_BY_VALUE.get(value) if isinstance(value, int) else None

    @property
    def target_humidity(self) -> float | None:
        """Return the target relative humidity."""
        value = self._get_device_params().get(DM_HUMIDITY_TARGET)
        return value if isinstance(value, int) else None

    @property
    def current_humidity(self) -> float | None:
        """Return the room relative humidity."""
        value = self._get_device_params().get(DM_HUMIDITY_AMBIENT)
        return value if isinstance(value, int) else None

    async def async_turn_on(self, **_kwargs: Any) -> None:
        """Turn the dehumidifier on."""
        await self._set_device_params({DM_POWER: 1})

    async def async_turn_off(self, **_kwargs: Any) -> None:
        """Turn the dehumidifier off."""
        await self._set_device_params({DM_POWER: 0})

    async def async_set_humidity(self, humidity: int) -> None:
        """Set the target humidity, rounded to the unit's step."""
        step = DM_HUMIDITY_STEP
        target = min(
            max(round(humidity / step) * step, DM_HUMIDITY_MIN), DM_HUMIDITY_MAX
        )
        await self._set_device_params({DM_HUMIDITY_TARGET: target})

    async def async_set_mode(self, mode: str) -> None:
        """Set the dehumidifier mode."""
        value = VALUE_BY_MODE.get(mode)
        if value is None or value not in dehumidifier_modes(self._device):
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="invalid_option",
                translation_placeholders={"option": mode},
            )
        await self._set_device_params(dehumidifier_mode_command(self._device, value))
