"""Select platform for AUX Cloud integration."""

from collections.abc import Callable, Collection, Mapping
from dataclasses import dataclass

from homeassistant.components.select import SelectEntity, SelectEntityDescription
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .api.models import AuxDevice
from .const import DOMAIN
from .coordinator import AuxCloudConfigEntry, AuxCloudCoordinator
from .devices import (
    DM_FAN_HIGH,
    DM_FAN_LOW,
    DM_FAN_MEDIUM,
    DM_FAN_SPEED,
    HP_HEATER_AUTO_WATER_TEMP,
    HP_QUIET_MODE,
    dehumidifier_fan_speeds,
)
from .entity import (
    BaseEntity,
    capabilities_known,
    setup_dynamic_entities,
    supported_entity_descriptions,
)

PARALLEL_UPDATES = 0


@dataclass(frozen=True, kw_only=True)
class AuxSelectEntityDescription(SelectEntityDescription):
    """Describe the cloud value for each select option."""

    value_by_option: Mapping[str, int]
    supported_values_fn: Callable[[AuxDevice], Collection[int]] | None = None


def _select_description(
    *,
    key: str,
    translation_key: str,
    options: tuple[tuple[str, int], ...],
    supported_values_fn: Callable[[AuxDevice], Collection[int]] | None = None,
) -> AuxSelectEntityDescription:
    """Build a typed select description from one compact option table."""
    return AuxSelectEntityDescription(
        key=key,
        translation_key=translation_key,
        value_by_option=dict(options),
        supported_values_fn=supported_values_fn,
    )


SELECTS = (
    _select_description(
        key=HP_QUIET_MODE,
        translation_key="aux_select_qtmode",
        options=(
            ("off", 0),
            ("quiet_1", 1),
            ("quiet_2", 2),
        ),
    ),
    _select_description(
        key=HP_HEATER_AUTO_WATER_TEMP,
        translation_key="aux_select_auto_water_temp",
        options=(
            ("off", 0),
            *((f"level_{level}", level) for level in range(1, 9)),
            ("user_defined", 9),
        ),
    ),
    _select_description(
        key=DM_FAN_SPEED,
        translation_key="aux_select_dehumidifier_fan_speed",
        options=(
            ("low", DM_FAN_LOW),
            ("medium", DM_FAN_MEDIUM),
            ("high", DM_FAN_HIGH),
        ),
        supported_values_fn=dehumidifier_fan_speeds,
    ),
)


async def async_setup_entry(
    _hass: HomeAssistant,
    entry: AuxCloudConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the AUX select platform."""
    coordinator = entry.runtime_data

    def entities_for_device(device: AuxDevice) -> list[AuxSelectEntity]:
        return [
            AuxSelectEntity(
                coordinator,
                device["endpointId"],
                description,
            )
            for description in supported_entity_descriptions(device, SELECTS)
        ]

    setup_dynamic_entities(
        entry,
        coordinator,
        async_add_entities,
        entities_for_device,
        device_ready=capabilities_known,
    )


class AuxSelectEntity(BaseEntity, SelectEntity):
    """AUX Cloud select entity."""

    def __init__(
        self,
        coordinator: AuxCloudCoordinator,
        device_id: str,
        entity_description: AuxSelectEntityDescription,
    ) -> None:
        super().__init__(coordinator, device_id, entity_description)
        supported_values_fn = entity_description.supported_values_fn
        supported = (
            supported_values_fn(self._device)
            if supported_values_fn is not None
            else entity_description.value_by_option.values()
        )
        self._option_by_value = {
            value: option
            for option, value in entity_description.value_by_option.items()
            if value in supported
        }
        self._attr_options = list(self._option_by_value.values())

    entity_description: AuxSelectEntityDescription

    @property
    def current_option(self) -> str | None:
        value = self._read_param(self.entity_description.key)
        return self._option_by_value.get(value) if isinstance(value, int) else None

    async def async_select_option(self, option: str) -> None:
        if option not in self._attr_options:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="invalid_option",
                translation_placeholders={"option": option},
            )

        new_option = self.entity_description.value_by_option[option]
        await self._set_device_params({self.entity_description.key: new_option})
