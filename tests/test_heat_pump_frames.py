"""Heat pump energy, efficiency and framed-control tests (issues #103 and #104)."""

from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

import custom_components.aux_cloud.climate as climate_platform
import custom_components.aux_cloud.select as select_platform
import custom_components.aux_cloud.sensor as sensor_platform
import custom_components.aux_cloud.switch as switch_platform
from custom_components.aux_cloud.api.models import DeviceUpdate
from custom_components.aux_cloud.devices import (
    AUX_ECOMODE,
    HP_ECO_FRAME,
    HP_ENERGY_HEATING,
    HP_ENERGY_TOTAL,
    HP_ERROR_CODE,
    HP_HEATER_POWER,
    HP_KEY_STATES,
    HP_MUTE_FRAME,
    HP_PERFORMANCE,
    HP_QUIET_MODE,
    HP_SUB_MACHINE,
    get_product_profile,
    heat_pump_energy,
    heat_pump_error_code,
    heat_pump_performance,
)

from .api_helpers import planned
from .test_entities import HP_PRODUCT_ID, _ac_device, _coordinator

# Frames bundled with AC Freedom's heat pump page: eco off, quiet mode off/on.
ECO_FRAME = "0002010101000200010000010001"
MUTE_FRAME = "00020101000200"


def _heat_pump(**params):
    return {
        "endpointId": "hp1",
        "friendlyName": "Heat pump",
        "productId": HP_PRODUCT_ID,
        "state": 1,
        "params": {HP_HEATER_POWER: 1, **params},
    }


async def _setup(platform, hass, coordinator):
    entry = SimpleNamespace(runtime_data=coordinator, async_on_unload=MagicMock())
    add_entities = MagicMock()
    await platform.async_setup_entry(hass, entry, add_entities)
    return entry, add_entities


def _added(add_entities):
    return {
        entity.entity_description.key: entity
        for call in add_entities.call_args_list
        for entity in call.args[0]
    }


def _unload(entry):
    for call in entry.async_on_unload.call_args_list:
        call.args[0]()


@pytest.mark.parametrize(
    ("params", "expected"),
    [
        ({HP_ENERGY_TOTAL: "d2040000"}, 1234),
        ({HP_ENERGY_TOTAL: 77}, 77),
        ({f"{HP_ENERGY_TOTAL}_num": 88}, 88),
        ({HP_ENERGY_TOTAL: "d2040000", f"{HP_ENERGY_TOTAL}_num": 1}, 1234),
        ({HP_ENERGY_TOTAL: ""}, None),
        ({HP_ENERGY_TOTAL: "d204"}, None),
        ({HP_ENERGY_TOTAL: True}, None),
        ({}, None),
    ],
)
def test_energy_counter_decoding(params, expected):
    """Counters are little-endian uint32 values, or numbers the cloud decoded."""
    assert heat_pump_energy(params, HP_ENERGY_TOTAL) == expected


def test_performance_and_error_decoding():
    """Output, input and COP are hundredths; the fault code is two characters."""
    params = {HP_PERFORMANCE: "840320038f0190018701f401"}
    assert [heat_pump_performance(params, index) for index in range(7)] == [
        9.0,
        8.0,
        3.99,
        4.0,
        3.91,
        5.0,
        None,
    ]
    assert heat_pump_performance({}, 0) is None
    assert heat_pump_error_code({HP_ERROR_CODE: "014535"}) == "E5"
    assert heat_pump_error_code({HP_ERROR_CODE: "003030"}) == "00"
    assert heat_pump_error_code({HP_ERROR_CODE: "00ff01"}) is None
    assert heat_pump_error_code({HP_ERROR_CODE: ""}) is None


def test_statistics_query_names_the_main_machine():
    """AC Freedom sends empty values and the machine number with this query."""
    profile = get_product_profile(HP_PRODUCT_ID)
    params = [HP_ENERGY_TOTAL, HP_SUB_MACHINE, "ver"]
    assert profile.prepare_query(_heat_pump(), params) == (
        params,
        [
            [{"idx": 1, "val": ""}],
            [{"idx": 1, "val": 1}],
            [{"idx": 1, "val": ""}],
        ],
    )
    assert profile.prepare_query(_heat_pump(), ["ver", "mute"]) == (
        ["ver", "mute"],
        None,
    )


@pytest.mark.parametrize(
    ("params", "values", "command"),
    [
        (
            {HP_ECO_FRAME: ECO_FRAME},
            {AUX_ECOMODE: 1},
            {HP_ECO_FRAME: "0102010101000200010000010001"},
        ),
        (
            {HP_MUTE_FRAME: MUTE_FRAME},
            {HP_QUIET_MODE: 1},
            {HP_MUTE_FRAME: "01010101000200"},
        ),
        (
            {HP_MUTE_FRAME: "01020101000200"},
            {HP_QUIET_MODE: 0},
            {HP_MUTE_FRAME: "00020101000200"},
        ),
        # Units that report plain values, or nothing yet, are written as before.
        ({AUX_ECOMODE: 0}, {AUX_ECOMODE: 1}, {AUX_ECOMODE: 1}),
        (
            {AUX_ECOMODE: 0, HP_ECO_FRAME: ECO_FRAME},
            {AUX_ECOMODE: 1},
            {AUX_ECOMODE: 1},
        ),
        # A plain value left over from an earlier command does not hide the frame.
        (
            {AUX_ECOMODE: 1, HP_ECO_FRAME: ECO_FRAME, HP_KEY_STATES: "000044"},
            {AUX_ECOMODE: 1},
            {HP_ECO_FRAME: "0102010101000200010000010001"},
        ),
        ({}, {HP_QUIET_MODE: 2}, {HP_QUIET_MODE: 2}),
        ({HP_ECO_FRAME: 1}, {AUX_ECOMODE: 0}, {AUX_ECOMODE: 0}),
        (
            {HP_ECO_FRAME: ECO_FRAME},
            {HP_HEATER_POWER: 0},
            {HP_HEATER_POWER: 0},
        ),
    ],
)
def test_framed_controls_keep_their_timers(params, values, command):
    """Only the flag and level change; units without a frame are unaffected."""
    profile = get_product_profile(HP_PRODUCT_ID)
    assert planned(profile, _heat_pump(**params), values) == [command]
    assert profile.invalid_command_parameter(command) is None


async def test_eco_and_quiet_mode_work_on_framed_units(hass):
    """The existing eco switch and quiet select read and write the frames."""
    coordinator = _coordinator(
        hass, _heat_pump(**{HP_ECO_FRAME: ECO_FRAME, HP_MUTE_FRAME: MUTE_FRAME})
    )
    switch_entry, switches = await _setup(switch_platform, hass, coordinator)
    select_entry, selects = await _setup(select_platform, hass, coordinator)
    eco = _added(switches)[AUX_ECOMODE]
    quiet = _added(selects)[HP_QUIET_MODE]
    eco.async_write_ha_state = quiet.async_write_ha_state = MagicMock()

    assert eco.is_on is False
    assert quiet.current_option == "off"
    await eco.async_turn_on()
    await quiet.async_select_option("quiet_2")
    assert [
        call.args[1] for call in coordinator.api.set_device_params.await_args_list
    ] == [
        {HP_ECO_FRAME: "0102010101000200010000010001"},
        {HP_MUTE_FRAME: "01020101000200"},
    ]
    eco._handle_coordinator_update()
    quiet._handle_coordinator_update()
    assert eco.is_on is True
    assert quiet.current_option == "quiet_2"
    _unload(switch_entry)
    _unload(select_entry)


def test_frame_wins_over_a_leftover_plain_value():
    """Reading follows the same rule as writing."""
    profile = get_product_profile(HP_PRODUCT_ID)
    params = {AUX_ECOMODE: 1, HP_ECO_FRAME: ECO_FRAME}
    assert profile.read_param(params, AUX_ECOMODE) == 1
    assert profile.read_param({**params, HP_KEY_STATES: "00"}, AUX_ECOMODE) == 0


async def test_eco_preset_follows_the_frame(hass):
    """The climate preset shows and sets eco on framed units."""
    coordinator = _coordinator(hass, _heat_pump(**{HP_ECO_FRAME: ECO_FRAME}))
    entry, climates = await _setup(climate_platform, hass, coordinator)
    climate = climates.call_args.args[0][0]
    climate.async_write_ha_state = MagicMock()
    assert climate.preset_mode == "none"
    await climate.async_set_preset_mode("eco")
    climate._handle_coordinator_update()
    assert climate.preset_mode == "eco"
    _unload(entry)


async def test_heat_pump_sensors_follow_reported_values(hass):
    """Sensors appear once a unit reports them, including after a later push."""
    coordinator = _coordinator(
        hass,
        _heat_pump(
            **{
                HP_ENERGY_TOTAL: "d2040000",
                HP_PERFORMANCE: "840320038f0190018701f401",
            }
        ),
    )
    entry, add_entities = await _setup(sensor_platform, hass, coordinator)
    added = _added(add_entities)
    assert added[HP_ENERGY_TOTAL].native_value == 1234
    assert added["hp_thermal_output"].native_value == 9.0
    assert added["hp_power_input"].native_value == 3.99
    assert added["hp_cop"].native_value == 3.91
    assert not added["hp_cop_average"].entity_registry_enabled_default
    assert HP_ENERGY_HEATING not in added

    coordinator._handle_websocket_updates(
        (DeviceUpdate("hp1", {HP_ENERGY_HEATING: "0a000000"}),)
    )
    assert _added(add_entities)[HP_ENERGY_HEATING].native_value == 10
    count = len(add_entities.call_args_list)
    coordinator._handle_websocket_updates(
        (DeviceUpdate("hp1", {HP_ENERGY_HEATING: "0b000000"}),)
    )
    assert len(add_entities.call_args_list) == count
    _unload(entry)


async def test_other_products_get_no_heat_pump_sensors(hass):
    """The same parameter names on an air conditioner add nothing."""
    device = _ac_device()
    device["params"][HP_ENERGY_TOTAL] = 5
    entry, add_entities = await _setup(
        sensor_platform, hass, _coordinator(hass, device)
    )
    assert HP_ENERGY_TOTAL not in _added(add_entities)
    _unload(entry)
