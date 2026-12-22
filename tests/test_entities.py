"""Test AUX Cloud entity behavior and dynamic platform setup."""

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from homeassistant.components.climate import ClimateEntityDescription, HVACMode
from homeassistant.components.climate.const import PRESET_ECO, PRESET_NONE, HVACAction
from homeassistant.components.switch import SwitchEntityDescription
from homeassistant.components.water_heater import (
    STATE_HEAT_PUMP,
    STATE_OFF,
    STATE_PERFORMANCE,
)
from homeassistant.const import ATTR_TEMPERATURE
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.device_registry import CONNECTION_NETWORK_MAC
from homeassistant.util.unit_system import METRIC_SYSTEM, US_CUSTOMARY_SYSTEM

import custom_components.aux_cloud.climate as climate_platform
import custom_components.aux_cloud.switch as switch_platform
import custom_components.aux_cloud.water_heater as water_heater_platform
from custom_components.aux_cloud.api import AuxApiError
from custom_components.aux_cloud.climate import (
    AC_DESCRIPTION,
    AuxACClimateEntity,
    AuxHeatPumpClimateEntity,
)
from custom_components.aux_cloud.coordinator import AuxCloudCoordinator
from custom_components.aux_cloud.devices import (
    AC_FAN_SPEED,
    AC_INDOOR_FUNC4,
    AC_MODE_COOLING,
    AC_MODE_HEATING,
    AC_POWER,
    AC_POWER_OFF,
    AC_SUPPORT_FUNC,
    AC_SWING_HORIZONTAL,
    AC_SWING_VERTICAL,
    AC_TEMPERATURE_AMBIENT,
    AC_TEMPERATURE_TARGET,
    AUX_MODE,
    HP_HEATER_POWER,
    HP_HEATER_TEMPERATURE_TARGET,
    HP_HOT_WATER_TANK_TEMPERATURE,
    HP_HOT_WATER_TEMPERATURE_TARGET,
    HP_MODE_HEATING,
    HP_QUIET_MODE,
    HP_WATER_FAST_HOTWATER,
    HP_WATER_POWER,
)
from custom_components.aux_cloud.number import POWER_LIMIT_DESCRIPTION, AuxNumberEntity
from custom_components.aux_cloud.select import SELECTS, AuxSelectEntity
from custom_components.aux_cloud.switch import (
    AuxAntiFreezeSwitchEntity,
    AuxSwitchEntity,
)
from custom_components.aux_cloud.water_heater import (
    WATER_HEATER_DESCRIPTION,
    AuxWaterHeaterEntity,
)
from tests.ha_helpers import MockConfigEntry

AC_PRODUCT_ID = "000000000000000000000000c0620000"
HP_PRODUCT_ID = "000000000000000000000000c3aa0000"


def _coordinator(hass, device):
    api = MagicMock()
    api.normalize_device_params = MagicMock()
    api.set_device_params = AsyncMock(side_effect=lambda _device, params: params)
    api.close_websocket = AsyncMock()
    entry = MockConfigEntry(
        domain="aux_cloud",
        data={"email": "user@example.com", "password": "secret", "region": "eu"},
    )
    entry.add_to_hass(hass)
    coordinator = AuxCloudCoordinator(
        hass,
        api,
        config_entry=entry,
    )
    coordinator._state.reconcile(
        [device],
        complete=True,
        scan_revision=coordinator._state.revision,
    )
    coordinator._publish_devices()
    return coordinator


def _ac_device(endpoint_id="00001234"):
    return {
        "endpointId": endpoint_id,
        "friendlyName": "Bedroom",
        "productId": AC_PRODUCT_ID,
        "state": 1,
        "params": {
            AC_POWER: 1,
            AUX_MODE: 0,
            AC_FAN_SPEED: 0,
            AC_SWING_HORIZONTAL: 1,
            AC_SWING_VERTICAL: 0,
            AC_TEMPERATURE_AMBIENT: 215,
            AC_TEMPERATURE_TARGET: 230,
        },
    }


@pytest.mark.parametrize(
    ("units", "current", "target"),
    [(METRIC_SYSTEM, 20, 25), (US_CUSTOMARY_SYSTEM, 68, 77)],
)
def test_temperature_state_attributes(hass, units, current, target):
    """Home Assistant publishes native Celsius readings in the configured units."""
    hass.config.units = units
    ac = _ac_device()
    ac["params"].update({AC_TEMPERATURE_AMBIENT: 200, AC_TEMPERATURE_TARGET: 250})
    hp = {
        "endpointId": "hp1",
        "productId": HP_PRODUCT_ID,
        "params": {
            HP_HEATER_TEMPERATURE_TARGET: 250,
            HP_HOT_WATER_TANK_TEMPERATURE: 20,
            HP_HOT_WATER_TEMPERATURE_TARGET: 250,
        },
    }
    coordinator = _coordinator(hass, hp)
    entities = (
        (
            AuxACClimateEntity(
                _coordinator(hass, ac),
                ac["endpointId"],
                ClimateEntityDescription(key="ac"),
            ),
            current,
        ),
        (
            AuxHeatPumpClimateEntity(
                coordinator,
                "hp1",
                ClimateEntityDescription(key="heat_pump_central_heating"),
            ),
            None,
        ),
        (AuxWaterHeaterEntity(coordinator, "hp1", WATER_HEATER_DESCRIPTION), current),
    )
    for entity, expected_current in entities:
        entity.hass = hass
        attributes = entity.state_attributes
        assert attributes["current_temperature"] == expected_current
        assert attributes[ATTR_TEMPERATURE] == target


@pytest.mark.parametrize("mac", ["AABBCCDDEEFF", None, "invalid"])
def test_device_info_connections(hass, mac):
    """Only a valid MAC adds a normalized device-registry connection."""
    device = _ac_device()
    if mac is not None:
        device["mac"] = mac
    entity = AuxACClimateEntity(
        _coordinator(hass, device),
        device["endpointId"],
        ClimateEntityDescription(key="ac"),
    )
    info = entity.device_info
    fields = info.as_dict() if hasattr(info, "as_dict") else info
    if mac == "AABBCCDDEEFF":
        assert fields["connections"] == {(CONNECTION_NETWORK_MAC, "aa:bb:cc:dd:ee:ff")}
    else:
        assert "connections" not in fields


async def test_heat_pump_partial_state_and_commands(hass):
    """Test heat-pump omissions stay unknown and every supported command is bounded."""
    device = {
        "endpointId": "hp1",
        "friendlyName": "Heat Pump",
        "productId": HP_PRODUCT_ID,
        "state": 1,
        "params": {},
    }
    coordinator = _coordinator(hass, device)
    entity = AuxHeatPumpClimateEntity(
        coordinator,
        "hp1",
        ClimateEntityDescription(
            key="heat_pump_central_heating", translation_key="aux_heater"
        ),
    )
    params = entity._device["params"]

    assert entity.preset_mode is None
    assert entity.native_target_temperature is None
    assert entity.hvac_mode is None
    assert entity.hvac_action is None

    params[HP_HEATER_POWER] = 0
    assert entity.hvac_mode == HVACMode.OFF
    assert entity.hvac_action == HVACAction.OFF
    params.update({HP_HEATER_POWER: 1, AUX_MODE: HP_MODE_HEATING, "ecomode": 0})
    assert entity.hvac_mode == HVACMode.HEAT
    assert entity.preset_mode == PRESET_NONE
    params["ecomode"] = 1
    assert entity.preset_mode == PRESET_ECO
    params[AUX_MODE] = 99
    assert entity.hvac_mode is None

    await entity.async_set_hvac_mode(HVACMode.HEAT)
    await entity.async_set_hvac_mode(HVACMode.OFF)
    await entity.async_set_preset_mode(PRESET_ECO)
    await entity.async_set_temperature(temperature=80)
    assert coordinator.api.set_device_params.await_args.args[1] == {
        HP_HEATER_TEMPERATURE_TARGET: 640
    }


async def test_ac_partial_state_and_commands(hass):
    """Test partial AC state stays unknown while supported controls remain usable."""
    device = _ac_device()
    coordinator = _coordinator(hass, device)
    entity = AuxACClimateEntity(
        coordinator,
        "00001234",
        ClimateEntityDescription(key="ac", translation_key="aux_ac"),
    )
    params = entity._device["params"]

    params.pop(AC_POWER)
    params.pop(AC_FAN_SPEED)
    params.pop(AC_SWING_HORIZONTAL)
    params.pop(AC_SWING_VERTICAL)
    assert entity.hvac_mode is None
    assert entity.hvac_action is None
    assert entity.fan_mode is None
    assert entity.swing_mode is None

    params[AC_POWER] = 0
    assert entity.hvac_mode == HVACMode.OFF
    params.update({AC_POWER: 1, AUX_MODE: 99, AC_FAN_SPEED: 99})
    assert entity.hvac_mode is None
    assert entity.fan_mode is None
    params.update({AC_SWING_HORIZONTAL: 1, AC_SWING_VERTICAL: 1})
    assert entity.swing_mode == "both"
    params[AC_SWING_HORIZONTAL] = 0
    assert entity.swing_mode == "vertical"

    await entity.async_set_hvac_mode(HVACMode.OFF)
    await entity.async_set_hvac_mode(HVACMode.HEAT)
    await entity.async_set_fan_mode("high")
    await entity.async_set_swing_mode("both")
    await entity.async_turn_off()
    assert coordinator.api.set_device_params.await_args.args[1] == AC_POWER_OFF


def test_ac_configured_hvac_mode_attribute(hass):
    """Test the configured mode stays visible while the AC is off."""
    device = _ac_device()
    coordinator = _coordinator(hass, device)
    entity = AuxACClimateEntity(
        coordinator,
        "00001234",
        ClimateEntityDescription(key="ac", translation_key="aux_ac"),
    )
    params = entity._device["params"]

    params.update({AC_POWER: 0, AUX_MODE: AC_MODE_HEATING})
    assert entity.hvac_mode == HVACMode.OFF
    assert entity.extra_state_attributes == {"configured_hvac_mode": HVACMode.HEAT}

    params[AUX_MODE] = AC_MODE_COOLING
    assert entity.extra_state_attributes == {"configured_hvac_mode": HVACMode.COOL}

    params[AUX_MODE] = 99
    assert entity.extra_state_attributes == {"configured_hvac_mode": None}
    params.pop(AUX_MODE)
    assert entity.extra_state_attributes == {"configured_hvac_mode": None}


def test_partial_scalar_entities_are_unknown(hass):
    """Partial data stays unknown and failed coordinator updates are unavailable."""
    device = _ac_device("device1")
    coordinator = _coordinator(hass, device)
    climate = AuxACClimateEntity(
        coordinator,
        "device1",
        ClimateEntityDescription(key="ac", translation_key="aux_ac"),
    )
    switch = AuxSwitchEntity(
        coordinator, "device1", SwitchEntityDescription(key=AC_POWER)
    )
    number = AuxNumberEntity(coordinator, "device1", POWER_LIMIT_DESCRIPTION)
    switch._device["params"].pop(AC_POWER)
    assert switch.is_on is None
    assert number.native_value is None
    coordinator.last_update_success = False
    assert not climate.available

    hp_device = {
        "endpointId": "hp1",
        "productId": HP_PRODUCT_ID,
        "state": 1,
        "params": {},
    }
    hp_coordinator = _coordinator(hass, hp_device)
    select = AuxSelectEntity(
        hp_coordinator,
        "hp1",
        next(
            description for description in SELECTS if description.key == HP_QUIET_MODE
        ),
    )
    water = AuxWaterHeaterEntity(hp_coordinator, "hp1", WATER_HEATER_DESCRIPTION)
    assert select.current_option is None
    assert water.native_current_temperature is None
    assert water.native_target_temperature is None
    assert water.current_operation is None
    water._device["params"][HP_WATER_POWER] = 1
    assert water.current_operation is None
    water._device["params"].update({HP_WATER_POWER: 2, HP_WATER_FAST_HOTWATER: 0})
    assert water.current_operation is None


async def test_water_heater_state_and_commands(hass):
    """Test water-heater temperatures, operations, and invalid actions."""
    device = {
        "endpointId": "hp1",
        "friendlyName": "Heat Pump",
        "productId": HP_PRODUCT_ID,
        "state": 1,
        "params": {
            HP_HOT_WATER_TANK_TEMPERATURE: 45,
            HP_HOT_WATER_TEMPERATURE_TARGET: 500,
            HP_WATER_POWER: 1,
            HP_WATER_FAST_HOTWATER: 0,
        },
    }
    coordinator = _coordinator(hass, device)
    entity = AuxWaterHeaterEntity(
        coordinator,
        "hp1",
        WATER_HEATER_DESCRIPTION,
    )
    entity.async_write_ha_state = MagicMock()

    assert entity.native_current_temperature == 45
    assert entity.native_target_temperature == 50
    assert entity.current_operation == STATE_HEAT_PUMP
    assert entity.operation_list == [STATE_OFF, STATE_HEAT_PUMP, STATE_PERFORMANCE]

    await entity.async_set_operation_mode(STATE_PERFORMANCE)
    entity._handle_coordinator_update()
    assert entity.current_operation == STATE_PERFORMANCE
    await entity.async_set_operation_mode(STATE_OFF)
    entity._handle_coordinator_update()
    assert entity.current_operation == STATE_OFF
    await entity.async_set_temperature(temperature=52)
    entity._handle_coordinator_update()
    assert entity.native_target_temperature == 52

    with pytest.raises(HomeAssistantError):
        await entity.async_set_operation_mode("invalid")


async def test_climate_and_switch_platform_factories(hass):
    """Test platform factories use published runtime data and static descriptions."""
    coordinator = _coordinator(hass, _ac_device("device1"))
    entry = SimpleNamespace(runtime_data=coordinator, async_on_unload=MagicMock())
    climates = MagicMock()
    switches = MagicMock()

    await climate_platform.async_setup_entry(hass, entry, climates)
    climate_unload = entry.async_on_unload.call_args.args[0]
    await switch_platform.async_setup_entry(hass, entry, switches)
    switch_unloads = [call.args[0] for call in entry.async_on_unload.call_args_list[1:]]

    assert isinstance(climates.call_args.args[0][0], AuxACClimateEntity)
    assert all(
        isinstance(entity, AuxSwitchEntity) for entity in switches.call_args.args[0]
    )
    power_switch = next(
        entity
        for entity in switches.call_args.args[0]
        if entity.entity_description.key == AC_POWER
    )
    power_switch.async_write_ha_state = MagicMock()
    assert power_switch.is_on
    await power_switch.async_turn_off()
    power_switch._handle_coordinator_update()
    assert not power_switch.is_on
    await power_switch.async_turn_on()

    climate_unload()
    for unload in switch_unloads:
        unload()

    heat_pump = {
        "endpointId": "hp1",
        "friendlyName": "Heat Pump",
        "productId": HP_PRODUCT_ID,
        "state": 1,
        "params": {HP_WATER_POWER: 1},
    }
    hp_coordinator = _coordinator(hass, heat_pump)
    hp_entry = SimpleNamespace(runtime_data=hp_coordinator, async_on_unload=MagicMock())
    water_heaters = MagicMock()
    await water_heater_platform.async_setup_entry(hass, hp_entry, water_heaters)
    assert isinstance(water_heaters.call_args.args[0][0], AuxWaterHeaterEntity)
    hp_entry.async_on_unload.call_args.args[0]()


def _anti_freeze_ac(frame="10", *, mode=AC_MODE_HEATING, support="0000000004"):
    device = _ac_device()
    device["params"].update(
        {AUX_MODE: mode, AC_SUPPORT_FUNC: support, AC_INDOOR_FUNC4: frame}
    )
    return device


def _sent_commands(coordinator):
    return [call.args[1] for call in coordinator.api.set_device_params.call_args_list]


async def _setup_switches(hass, coordinator):
    entry = SimpleNamespace(runtime_data=coordinator, async_on_unload=MagicMock())
    switches = MagicMock()
    await switch_platform.async_setup_entry(hass, entry, switches)
    entities = [entity for call in switches.call_args_list for entity in call.args[0]]
    for call in entry.async_on_unload.call_args_list:
        call.args[0]()
    return entities


async def test_anti_freeze_switch_follows_the_support_bitmap(hass):
    """Only units advertising 8°C heating get the switch, once support is known."""
    supported = await _setup_switches(hass, _coordinator(hass, _anti_freeze_ac()))
    assert [
        entity for entity in supported if isinstance(entity, AuxAntiFreezeSwitchEntity)
    ]

    unsupported = await _setup_switches(
        hass, _coordinator(hass, _anti_freeze_ac(support="0000000000"))
    )
    assert not any(isinstance(e, AuxAntiFreezeSwitchEntity) for e in unsupported)

    pending = _ac_device()
    coordinator = _coordinator(hass, pending)
    entry = SimpleNamespace(runtime_data=coordinator, async_on_unload=MagicMock())
    switches = MagicMock()
    await switch_platform.async_setup_entry(hass, entry, switches)
    assert not any(
        isinstance(entity, AuxAntiFreezeSwitchEntity)
        for call in switches.call_args_list
        for entity in call.args[0]
    )
    coordinator._state.reconcile(
        [_anti_freeze_ac()], complete=True, scan_revision=coordinator._state.revision
    )
    coordinator._publish_devices()
    assert isinstance(switches.call_args.args[0][0], AuxAntiFreezeSwitchEntity)
    for call in entry.async_on_unload.call_args_list:
        call.args[0]()


async def test_anti_freeze_switch_commands_match_ac_freedom(hass):
    """Starting 8°C heating writes the frame alone, then resets fan and sleep."""
    coordinator = _coordinator(hass, _anti_freeze_ac())
    switch = AuxAntiFreezeSwitchEntity(
        coordinator, "00001234", switch_platform.ANTI_FREEZE_DESCRIPTION
    )
    switch.async_write_ha_state = MagicMock()
    assert switch.is_on is False

    await switch.async_turn_on()
    assert _sent_commands(coordinator) == [
        {AC_INDOOR_FUNC4: "20"},
        {AC_FAN_SPEED: 0, "ac_slp": 0, "sleepdiy": 1},
    ]
    switch._handle_coordinator_update()
    assert switch.is_on is True

    coordinator.api.set_device_params.reset_mock()
    await switch.async_turn_off()
    assert _sent_commands(coordinator) == [{AC_INDOOR_FUNC4: "10"}]


@pytest.mark.parametrize(
    ("params", "error"),
    [
        ({AUX_MODE: AC_MODE_COOLING}, "anti_freeze_requires_heat"),
        ({AC_POWER: 0}, "anti_freeze_requires_heat"),
        ({"pwrlimitswitch": 1}, "anti_freeze_power_limit"),
        ({AC_INDOOR_FUNC4: None}, "anti_freeze_state_unknown"),
    ],
)
async def test_anti_freeze_switch_refuses_unsupported_states(hass, params, error):
    """The switch reports why the unit cannot enter 8°C heating."""
    device = _anti_freeze_ac()
    device["params"].update(params)
    coordinator = _coordinator(hass, device)
    switch = AuxAntiFreezeSwitchEntity(
        coordinator, "00001234", switch_platform.ANTI_FREEZE_DESCRIPTION
    )
    with pytest.raises(HomeAssistantError) as err:
        await switch.async_turn_on()
    assert err.value.translation_key == error
    coordinator.api.set_device_params.assert_not_called()


async def test_climate_leaves_anti_freeze_before_changing_mode(hass):
    """Mode and power changes exit 8°C heating and restore 25°C, like the app."""
    coordinator = _coordinator(hass, _anti_freeze_ac("20"))
    climate = AuxACClimateEntity(coordinator, "00001234", AC_DESCRIPTION)
    climate.async_write_ha_state = MagicMock()

    await climate.async_set_hvac_mode(HVACMode.COOL)
    assert _sent_commands(coordinator) == [
        {AC_INDOOR_FUNC4: "10"},
        {AC_TEMPERATURE_TARGET: 250, AC_POWER: 1, AUX_MODE: AC_MODE_COOLING},
    ]

    coordinator = _coordinator(hass, _anti_freeze_ac("20"))
    climate = AuxACClimateEntity(coordinator, "00001234", AC_DESCRIPTION)
    await climate.async_turn_off()
    assert _sent_commands(coordinator) == [
        {AC_INDOOR_FUNC4: "10"},
        {AC_TEMPERATURE_TARGET: 250, AC_POWER: 0},
    ]


async def test_climate_refuses_locked_controls_during_anti_freeze(hass):
    """Target temperature and fan speed stay locked while 8°C heating runs."""
    coordinator = _coordinator(hass, _anti_freeze_ac("20"))
    climate = AuxACClimateEntity(coordinator, "00001234", AC_DESCRIPTION)
    for call in (
        climate.async_set_temperature(**{ATTR_TEMPERATURE: 22}),
        climate.async_set_fan_mode("high"),
    ):
        with pytest.raises(HomeAssistantError) as err:
            await call
        assert err.value.translation_key == "anti_freeze_active"
    coordinator.api.set_device_params.assert_not_called()
    await climate.async_set_hvac_mode(HVACMode.HEAT)
    assert _sent_commands(coordinator) == [{AC_POWER: 1, AUX_MODE: AC_MODE_HEATING}]


async def test_power_off_survives_a_rejected_anti_freeze_frame(hass):
    """Leaving 8°C heating is best effort; turning the unit off is not."""
    coordinator = _coordinator(hass, _anti_freeze_ac("20"))

    async def send(_device, params):
        if AC_INDOOR_FUNC4 in params:
            raise AuxApiError("rejected")
        return params

    coordinator.api.set_device_params.side_effect = send
    climate = AuxACClimateEntity(coordinator, "00001234", AC_DESCRIPTION)
    await climate.async_turn_off()
    params = coordinator.get_device_by_endpoint_id("00001234")["params"]
    assert params[AC_POWER] == 0
    assert params[AC_INDOOR_FUNC4] == "20"

    # Starting 8°C heating still stops when the frame is rejected.
    coordinator = _coordinator(hass, _anti_freeze_ac("10"))
    coordinator.api.set_device_params.side_effect = send
    switch = AuxAntiFreezeSwitchEntity(
        coordinator, "00001234", switch_platform.ANTI_FREEZE_DESCRIPTION
    )
    with pytest.raises(HomeAssistantError):
        await switch.async_turn_on()
    assert _sent_commands(coordinator) == [{AC_INDOOR_FUNC4: "20"}]
