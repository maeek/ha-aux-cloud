"""Binary sensor platform for AUX Cloud."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
    BinarySensorEntityDescription,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .api.models import AuxDevice
from .coordinator import AuxCloudConfigEntry
from .devices import (
    DM_ERROR_CODE,
    DM_ERROR_FLOOD_PROTECTION,
    DM_ERROR_REFRIGERANT_PROTECTION,
    DM_FILTER,
    DM_FILTER_NEEDS_CLEANING,
    dehumidifier_protection_active,
    get_device_profile,
)
from .entity import BaseEntity, setup_dynamic_entities

PARALLEL_UPDATES = 0


def _filter_needs_cleaning(device: AuxDevice) -> bool | None:
    value = device.get("params", {}).get(DM_FILTER)
    return bool(value & DM_FILTER_NEEDS_CLEANING) if isinstance(value, int) else None


@dataclass(frozen=True, kw_only=True)
class AuxBinarySensorEntityDescription(BinarySensorEntityDescription):
    """Describe an AUX binary sensor and the parameter it reads."""

    param: str
    value_fn: Callable[[AuxDevice], bool | None]


BINARY_SENSORS = (
    AuxBinarySensorEntityDescription(
        key="filter_needs_cleaning",
        translation_key="filter_needs_cleaning",
        device_class=BinarySensorDeviceClass.PROBLEM,
        param=DM_FILTER,
        value_fn=_filter_needs_cleaning,
    ),
    AuxBinarySensorEntityDescription(
        key="flood_protection",
        translation_key="flood_protection",
        device_class=BinarySensorDeviceClass.PROBLEM,
        param=DM_ERROR_CODE,
        value_fn=lambda device: dehumidifier_protection_active(
            device.get("params", {}), DM_ERROR_FLOOD_PROTECTION
        ),
    ),
    AuxBinarySensorEntityDescription(
        key="refrigerant_protection",
        translation_key="refrigerant_protection",
        device_class=BinarySensorDeviceClass.PROBLEM,
        param=DM_ERROR_CODE,
        value_fn=lambda device: dehumidifier_protection_active(
            device.get("params", {}), DM_ERROR_REFRIGERANT_PROTECTION
        ),
    ),
)


async def async_setup_entry(
    _hass: HomeAssistant,
    entry: AuxCloudConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up AUX Cloud binary sensors."""
    coordinator = entry.runtime_data

    def entities_for_device(device: AuxDevice) -> list[AuxBinarySensor]:
        profile = get_device_profile(device)
        supported = {*profile.params, *profile.special_params}
        return [
            AuxBinarySensor(coordinator, device["endpointId"], description)
            for description in BINARY_SENSORS
            if description.param in supported
        ]

    setup_dynamic_entities(entry, coordinator, async_add_entities, entities_for_device)


class AuxBinarySensor(BaseEntity, BinarySensorEntity):
    """AUX Cloud binary sensor."""

    entity_description: AuxBinarySensorEntityDescription

    @property
    def is_on(self) -> bool | None:
        """Return whether the condition is active."""
        return self.entity_description.value_fn(self._device)
