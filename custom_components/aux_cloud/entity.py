"""Shared AUX entity behavior and dynamic platform setup."""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import callback
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers.device_registry import (
    CONNECTION_NETWORK_MAC,
    DeviceInfo,
    format_mac,
)
from homeassistant.helpers.entity import Entity, EntityDescription
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .api import AuxApiError
from .api.models import AuxDevice
from .const import DOMAIN, MANUFACTURER
from .coordinator import AuxCloudCoordinator
from .devices import CommandRefusedError, get_device_profile
from .identifiers import collision_safe_entity_unique_id, device_identifier


def supported_entity_descriptions[DescriptionT: EntityDescription](
    device: AuxDevice, descriptions: Iterable[DescriptionT]
) -> list[DescriptionT]:
    """Return entity descriptions backed by the device product profile."""
    profile = get_device_profile(device)
    supported_params = {*profile.params, *profile.special_params}
    return [
        description
        for description in descriptions
        if description.key in supported_params
        and profile.supports_param(device, description.key)
    ]


class BaseEntity(CoordinatorEntity["AuxCloudCoordinator"]):
    """Base class for all AUX Cloud entities."""

    def __init__(
        self,
        coordinator: AuxCloudCoordinator,
        device_id: str,
        entity_description: EntityDescription,
    ) -> None:
        """Initialize the entity."""
        super().__init__(coordinator)
        self._device_id = device_id
        self._device = self.coordinator.get_device_by_endpoint_id(device_id) or {}
        self._attr_has_entity_name = True
        self.entity_description = entity_description
        entity_domain = self.__class__.__module__.rsplit(".", maxsplit=1)[-1]
        self._attr_unique_id = collision_safe_entity_unique_id(
            coordinator.hass,
            entity_domain,
            device_id,
            entity_description.key,
            coordinator._reserved_entity_unique_ids,
            config_entry_id=coordinator.config_entry.entry_id,
            identity_salt=(
                coordinator.config_entry.unique_id or coordinator.config_entry.entry_id
            ),
        )

    @property
    def device_info(self) -> DeviceInfo:
        """Return the device info."""
        mac = format_mac(str(self._device.get("mac", "")))
        return DeviceInfo(
            identifiers={device_identifier(self._device_id)},
            name=str(self._device.get("friendlyName", "AUX")),
            manufacturer=MANUFACTURER,
            model=get_device_profile(self._device).model_name,
            **(
                {"connections": {(CONNECTION_NETWORK_MAC, mac)}}
                if re.fullmatch(r"(?:[0-9a-f]{2}:){5}[0-9a-f]{2}", mac)
                else {}
            ),
        )

    @property
    def available(self) -> bool:
        """Return whether the cloud device has a usable live snapshot."""
        return (
            super().available
            and bool(self._device.get("endpointId"))
            and self._device.get("state", 1) != 0
            and bool(self._device.get("params"))
        )

    @callback
    def _handle_coordinator_update(self) -> None:
        """Refresh the cached device after coordinator publication."""
        self._device = self.coordinator.get_device_by_endpoint_id(self._device_id) or {}
        self.async_write_ha_state()

    def _get_device_params(self) -> dict[str, Any]:
        """Return parameters from the coordinator snapshot."""
        return self._device.get("params", {})

    def _read_param(self, param: str) -> Any:
        """Return one control value in the form the device profile defines."""
        return get_device_profile(self._device).read_param(
            self._get_device_params(), param
        )

    async def _set_device_params(self, params: dict[str, Any]) -> None:
        """Delegate an optimistic transaction to the coordinator."""
        try:
            await self.coordinator.async_set_device_params(self._device_id, params)
        except CommandRefusedError as err:
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key=err.translation_key,
            ) from err
        except AuxApiError as err:
            raise HomeAssistantError(
                str(err),
                translation_domain=DOMAIN,
                translation_key=err.translation_key,
                translation_placeholders={"error": str(err)},
            ) from err


def capabilities_known(device: AuxDevice) -> bool:
    """Return whether the optional controls of a device can be decided yet."""
    return get_device_profile(device).capabilities_known(device)


def setup_dynamic_entities(
    entry: ConfigEntry,
    coordinator: AuxCloudCoordinator,
    async_add_entities: AddConfigEntryEntitiesCallback,
    entity_factory: Callable[[AuxDevice], Iterable[Entity]],
    *,
    device_ready: Callable[[AuxDevice], bool] | None = None,
) -> None:
    """Add entities after coordinator data publication without duplicates.

    Devices that are not ready yet are retried on later publications.
    """
    known_endpoint_ids: set[str] = set()

    @callback
    def sync_devices() -> None:
        current_ids = set(coordinator.data or {})
        known_endpoint_ids.intersection_update(current_ids)
        entities: list[Entity] = []
        for endpoint_id in current_ids - known_endpoint_ids:
            device = coordinator.data[endpoint_id]
            if device_ready is not None and not device_ready(device):
                continue
            entities.extend(entity_factory(device))
            known_endpoint_ids.add(endpoint_id)
        if entities:
            async_add_entities(entities)

    sync_devices()
    entry.async_on_unload(coordinator.async_add_listener(sync_devices))
