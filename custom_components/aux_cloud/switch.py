"""Switch platform for AUX Cloud."""

from typing import Any

from homeassistant.components.switch import SwitchEntity, SwitchEntityDescription
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .api.models import AuxDevice
from .const import DOMAIN
from .coordinator import AuxCloudConfigEntry
from .devices import (
    AC_AUXILIARY_HEAT,
    AC_CHILD_LOCK,
    AC_CLEAN,
    AC_COMFORTABLE_WIND,
    AC_HEALTH,
    AC_MILDEW_PROOF,
    AC_POWER,
    AC_POWER_LIMIT_SWITCH,
    AC_SCREEN_DISPLAY,
    AC_SLEEP,
    AC_SUPPORT_FUNC,
    AUX_ECOMODE,
    DM_HEALTH,
    DM_WATER_PUMP,
    HP_HEATER_POWER,
    HP_WATER_FAST_HOTWATER,
    HP_WATER_POWER,
    anti_freeze_state,
    encode_anti_freeze_command,
    get_device_profile,
    is_anti_freeze_active,
    supports_anti_freeze,
)
from .entity import (
    BaseEntity,
    capabilities_known,
    setup_dynamic_entities,
    supported_entity_descriptions,
)

PARALLEL_UPDATES = 0

SWITCHES = (
    SwitchEntityDescription(
        key=AUX_ECOMODE,
        translation_key="aux_ecomode",
    ),
    SwitchEntityDescription(
        key=AC_POWER,
        translation_key="aux_ac_power",
    ),
    SwitchEntityDescription(
        key=HP_HEATER_POWER,
        translation_key="aux_hp_power",
    ),
    SwitchEntityDescription(
        key=HP_WATER_POWER,
        translation_key="aux_water_power",
    ),
    SwitchEntityDescription(
        key=HP_WATER_FAST_HOTWATER,
        translation_key="aux_fast_hotwater",
    ),
    SwitchEntityDescription(
        key=AC_AUXILIARY_HEAT,
        translation_key="aux_aux_heat",
    ),
    SwitchEntityDescription(
        key=AC_CLEAN,
        translation_key="aux_self_cleaning",
    ),
    SwitchEntityDescription(
        key=AC_CHILD_LOCK,
        translation_key="aux_child_lock",
    ),
    SwitchEntityDescription(
        key=AC_COMFORTABLE_WIND,
        translation_key="aux_comfortable_wind",
    ),
    SwitchEntityDescription(
        key=AC_HEALTH,
        translation_key="aux_health_mode",
    ),
    SwitchEntityDescription(
        key=AC_MILDEW_PROOF,
        translation_key="aux_mildew_proof",
    ),
    SwitchEntityDescription(
        key=AC_SLEEP,
        translation_key="aux_sleep_mode",
    ),
    SwitchEntityDescription(
        key=AC_SCREEN_DISPLAY,
        translation_key="aux_screen_display",
    ),
    SwitchEntityDescription(
        key=AC_POWER_LIMIT_SWITCH,
        translation_key="aux_power_limit",
    ),
    SwitchEntityDescription(
        key=DM_WATER_PUMP,
        translation_key="aux_water_pump",
    ),
    SwitchEntityDescription(
        key=DM_HEALTH,
        translation_key="aux_health_mode",
    ),
)
ANTI_FREEZE_DESCRIPTION = SwitchEntityDescription(
    key="ac_8_deg",
    translation_key="aux_anti_freeze_heating",
)


async def async_setup_entry(
    _hass: HomeAssistant,
    entry: AuxCloudConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the AUX switch platform."""
    coordinator = entry.runtime_data

    def entities_for_device(device: AuxDevice) -> list[AuxSwitchEntity]:
        return [
            AuxSwitchEntity(
                coordinator,
                device["endpointId"],
                description,
            )
            for description in supported_entity_descriptions(device, SWITCHES)
        ]

    setup_dynamic_entities(
        entry,
        coordinator,
        async_add_entities,
        entities_for_device,
        device_ready=capabilities_known,
    )

    def anti_freeze_entities(device: AuxDevice) -> list[AuxAntiFreezeSwitchEntity]:
        if not supports_anti_freeze(device.get("params", {})):
            return []
        return [
            AuxAntiFreezeSwitchEntity(
                coordinator, device["endpointId"], ANTI_FREEZE_DESCRIPTION
            )
        ]

    def anti_freeze_support_known(device: AuxDevice) -> bool:
        # Support is read from the unit, so wait until it has answered once.
        return not get_device_profile(
            device
        ).function_frames or AC_SUPPORT_FUNC in device.get("params", {})

    setup_dynamic_entities(
        entry,
        coordinator,
        async_add_entities,
        anti_freeze_entities,
        device_ready=anti_freeze_support_known,
    )


class AuxSwitchEntity(BaseEntity, SwitchEntity):
    """AUX Cloud switch entity."""

    @property
    def is_on(self) -> bool | None:
        """Return the state of the switch."""
        value = self._read_param(self.entity_description.key)
        return value == 1 if value is not None else None

    async def async_turn_on(self, **_kwargs: Any) -> None:
        """Turn the switch on."""
        await self._send_command(True)

    async def async_turn_off(self, **_kwargs: Any) -> None:
        """Turn the switch off."""
        await self._send_command(False)

    async def _send_command(self, state: bool) -> None:
        """Send the command to the device."""
        await self._set_device_params({self.entity_description.key: int(state)})


class AuxAntiFreezeSwitchEntity(BaseEntity, SwitchEntity):
    """8°C anti-freeze heating, stored in the indoor-function frame."""

    @property
    def is_on(self) -> bool | None:
        """Return whether 8°C heating is running."""
        params = self._get_device_params()
        if anti_freeze_state(params) is None:
            return None
        return is_anti_freeze_active(params)

    async def async_turn_on(self, **_kwargs: Any) -> None:
        """Start 8°C heating; the unit must already be heating."""
        await self._set_device_params(self._frame_command(True))

    async def async_turn_off(self, **_kwargs: Any) -> None:
        """Stop 8°C heating."""
        await self._set_device_params(self._frame_command(False))

    def _frame_command(self, enabled: bool) -> dict[str, str]:
        """Build the frame write, or fail before the unit has reported its frame."""
        command = encode_anti_freeze_command(self._get_device_params(), enabled)
        if command is None:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="anti_freeze_state_unknown",
            )
        return command
