"""AUX dehumidifier profile, decoding and entity tests."""

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from homeassistant.components.humidifier import HumidifierDeviceClass
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError

import custom_components.aux_cloud.binary_sensor as binary_sensor_platform
import custom_components.aux_cloud.climate as climate_platform
import custom_components.aux_cloud.humidifier as humidifier_platform
import custom_components.aux_cloud.select as select_platform
import custom_components.aux_cloud.sensor as sensor_platform
import custom_components.aux_cloud.switch as switch_platform
from custom_components.aux_cloud.api import AuxNetworkError
from custom_components.aux_cloud.api.errors import AuxDeviceError
from custom_components.aux_cloud.api.models import DeviceUpdate
from custom_components.aux_cloud.devices import (
    AC_MODE_SPECIAL,
    DM_CHILD_LOCK,
    DM_ERROR_CODE,
    DM_FAN_SPEED,
    DM_FILTER,
    DM_HEALTH,
    DM_HUMIDITY_AMBIENT,
    DM_HUMIDITY_TARGET,
    DM_MODE,
    DM_MODEL,
    DM_POWER,
    DM_STATUS,
    DM_SUPPORT,
    DM_WATER_PUMP,
    STANDARD_AC_PRODUCT_IDS,
    CommandRefusedError,
    DeviceType,
    decode_dehumidifier_status,
    dehumidifier_fan_speeds,
    dehumidifier_modes,
    dehumidifier_protection_active,
    dehumidifier_supported_functions,
    get_product_profile,
    normalize_device_params,
)
from custom_components.aux_cloud.dna import DnaClient
from custom_components.aux_cloud.dna.codec import build_device_params_directive
from custom_components.aux_cloud.dna.inventory import DeviceInventory
from custom_components.aux_cloud.humidifier import (
    DEHUMIDIFIER_DESCRIPTION,
    AuxDehumidifierEntity,
)

from .api_helpers import (
    FakeInitialParamsControl,
    FakeInventorySession,
    mock_device,
    planned,
)
from .test_entities import _ac_device, _coordinator

DM_PRODUCT_ID = "00000000000000000000000082af0000"
# The sample state bundled with AC Freedom: on, manual mode, mid fan, 40 %.
APP_SAMPLE_STATUS = "01030328000500000000"


def _dehumidifier(**params):
    return {
        "endpointId": "dm1",
        "friendlyName": "Basement",
        "productId": DM_PRODUCT_ID,
        "state": 1,
        "params": {
            DM_POWER: 1,
            DM_MODE: 3,
            DM_FAN_SPEED: 3,
            DM_HUMIDITY_TARGET: 50,
            DM_HUMIDITY_AMBIENT: 62,
            DM_CHILD_LOCK: 0,
            DM_WATER_PUMP: 0,
            DM_HEALTH: 0,
            DM_FILTER: 0,
            DM_SUPPORT: "FFFFFF",
            DM_ERROR_CODE: "",
            **params,
        },
    }


def _unload(entry):
    for call in entry.async_on_unload.call_args_list:
        call.args[0]()


def _api_dehumidifier():
    device = mock_device()
    device["endpointId"] = "device1"
    device["productId"] = DM_PRODUCT_ID
    return device


def test_dehumidifier_has_its_own_profile():
    """The product is no longer treated as an air conditioner (issue #96)."""
    assert DM_PRODUCT_ID not in STANDARD_AC_PRODUCT_IDS
    profile = get_product_profile(DM_PRODUCT_ID)
    assert profile.device_type is DeviceType.DEHUMIDIFIER
    assert profile.model_name == "AUX Dehumidifier"
    device = _api_dehumidifier()
    assert profile.initial_param_queries(device) == [
        [DM_STATUS],
        [DM_SUPPORT],
        [DM_ERROR_CODE],
    ]


def test_dehumidifier_queries_and_commands_carry_the_model():
    """AC Freedom adds `model: 7` to every dehumidifier GET and command."""
    device = _api_dehumidifier()
    profile = get_product_profile(DM_PRODUCT_ID)

    params, vals = profile.prepare_query(device, [DM_STATUS])
    assert params == [DM_STATUS, DM_MODEL]
    assert vals == [[{"idx": 1, "val": 0}], [{"idx": 1, "val": 7}]]
    directive = build_device_params_directive(device, "get", params, vals)
    assert directive["payload"]["params"] == [DM_STATUS, DM_MODEL]
    assert directive["payload"]["vals"] == vals

    params, vals = profile.prepare_command(device, [DM_POWER], [[{"idx": 1, "val": 1}]])
    assert params == [DM_POWER, DM_MODEL]
    assert vals[-1] == [{"idx": 1, "val": 7}]

    ac_profile = get_product_profile(STANDARD_AC_PRODUCT_IDS[0])
    assert ac_profile.prepare_query(mock_device(), [AC_MODE_SPECIAL]) == (
        [AC_MODE_SPECIAL],
        None,
    )


async def test_client_sends_the_dehumidifier_query_values():
    """The HTTP GET for a dehumidifier carries the profile's query values."""
    client = DnaClient(region="eu", session=MagicMock(closed=False))
    client._act_http = AsyncMock(return_value={DM_STATUS: APP_SAMPLE_STATUS})

    await client.get_device_params(_api_dehumidifier(), [DM_SUPPORT])

    assert client._act_http.await_args.args[1:] == (
        "get",
        [DM_SUPPORT, DM_MODEL],
        [[{"idx": 1, "val": 0}], [{"idx": 1, "val": 7}]],
    )


@pytest.mark.parametrize(
    ("values", "invalid"),
    [
        ({DM_MODE: 4}, DM_MODE),
        ({DM_FAN_SPEED: 2}, DM_FAN_SPEED),
        ({DM_HUMIDITY_TARGET: 85}, DM_HUMIDITY_TARGET),
        ({DM_HUMIDITY_TARGET: 50.5}, DM_HUMIDITY_TARGET),
        ({"ac_mode": 0}, "ac_mode"),
        ({DM_MODE: 5, DM_FAN_SPEED: 5, DM_HUMIDITY_TARGET: 30}, None),
    ],
)
def test_dehumidifier_command_validation(values, invalid):
    """Only the modes, fan speeds and humidity range the app offers are sent."""
    profile = get_product_profile(DM_PRODUCT_ID)
    assert profile.invalid_command_parameter(values) == invalid


def test_status_data_decoding():
    """Each packed byte maps to the parameter AC Freedom derives from it."""
    assert decode_dehumidifier_status(APP_SAMPLE_STATUS) == {
        DM_POWER: 1,
        DM_MODE: 3,
        DM_FAN_SPEED: 3,
        DM_HUMIDITY_TARGET: 40,
        DM_CHILD_LOCK: 0,
        DM_WATER_PUMP: 0,
        DM_HEALTH: 0,
        DM_HUMIDITY_AMBIENT: 5,
        DM_FILTER: 0,
    }
    # Upper bits are masked; byte 4 carries the three switches and the filter flag.
    decoded = decode_dehumidifier_status("FEF9FD3C0F41AA")
    assert decoded == {
        DM_POWER: 0,
        DM_MODE: 1,
        DM_FAN_SPEED: 5,
        DM_HUMIDITY_TARGET: 60,
        DM_CHILD_LOCK: 1,
        DM_WATER_PUMP: 1,
        DM_HEALTH: 1,
        DM_HUMIDITY_AMBIENT: 65,
        DM_FILTER: 0x80 | 0x2A,
    }
    for invalid in (None, "", "0103", "zz030328000500", 5):
        assert decode_dehumidifier_status(invalid) is None


def test_normalization_replaces_status_data_only_for_dehumidifiers():
    """The blob is consumed so it cannot overwrite later optimistic values."""
    device = _dehumidifier()
    device["params"] = {DM_STATUS: APP_SAMPLE_STATUS, DM_SUPPORT: "FFFFFF"}
    params = device["params"]
    normalize_device_params(device)
    assert device["params"] is params
    assert DM_STATUS not in params
    assert params[DM_HUMIDITY_TARGET] == 40
    assert params[DM_SUPPORT] == "FFFFFF"

    invalid = _dehumidifier()
    invalid["params"] = {DM_POWER: 1, DM_STATUS: "bad"}
    normalize_device_params(invalid)
    assert invalid["params"] == {DM_POWER: 1}

    ac = _ac_device()
    ac["params"][DM_STATUS] = APP_SAMPLE_STATUS
    normalize_device_params(ac)
    assert ac["params"][DM_STATUS] == APP_SAMPLE_STATUS


def test_support_func_narrows_modes_fan_speeds_and_switches():
    """`support_func` bytes 0-2 list modes, fan speeds and optional switches."""
    everything = _dehumidifier()
    assert dehumidifier_modes(everything) == (3, 1, 5)
    assert dehumidifier_fan_speeds(everything) == (1, 3, 5)
    assert dehumidifier_supported_functions(everything) == {
        DM_CHILD_LOCK,
        DM_WATER_PUMP,
        DM_HEALTH,
    }

    # Modes 1 and 3; fan speeds 1 and 5; only the water pump.
    partial = _dehumidifier(**{DM_SUPPORT: "0A2202"})
    assert dehumidifier_modes(partial) == (3, 1)
    assert dehumidifier_fan_speeds(partial) == (1, 5)
    assert dehumidifier_supported_functions(partial) == {DM_WATER_PUMP}

    unknown = _dehumidifier()
    del unknown["params"][DM_SUPPORT]
    assert dehumidifier_modes(unknown) == (3, 1, 5)
    assert dehumidifier_fan_speeds(unknown) == (1, 3, 5)
    assert dehumidifier_supported_functions(unknown) is None


@pytest.mark.parametrize(
    ("errcode", "flood", "refrigerant"),
    [
        (None, None, None),
        ("", False, False),
        (0, False, False),
        ("00", False, False),
        # Byte 0 is a header and is never read as a code.
        ("27", False, False),
        ("0127", True, False),
        ("011A", False, True),
        ("02271A", True, True),
    ],
)
def test_protection_conditions(errcode, flood, refrigerant):
    """Codes 39 (flood) and 26 (refrigerant) follow the dm_errcode header."""
    device = _dehumidifier()
    if errcode is None:
        del device["params"][DM_ERROR_CODE]
    else:
        device["params"][DM_ERROR_CODE] = errcode
    assert dehumidifier_protection_active(device["params"], 39) is flood
    assert dehumidifier_protection_active(device["params"], 26) is refrigerant


def test_drying_mode_also_sets_high_fan_speed():
    """Selecting drying forces the high fan speed unless it is already set."""
    profile = get_product_profile(DM_PRODUCT_ID)
    assert planned(profile, _dehumidifier(), {DM_MODE: 5}) == [
        {DM_MODE: 5, DM_FAN_SPEED: 5}
    ]
    assert planned(profile, _dehumidifier(**{DM_FAN_SPEED: 5}), {DM_MODE: 5}) == [
        {DM_MODE: 5}
    ]
    assert planned(profile, _dehumidifier(), {DM_MODE: 1}) == [{DM_MODE: 1}]


@pytest.mark.parametrize(
    ("params", "command", "reason"),
    [
        ({DM_ERROR_CODE: "0127"}, {DM_HEALTH: 1}, "flood_protection"),
        ({DM_ERROR_CODE: "0127"}, {DM_WATER_PUMP: 1}, None),
        ({DM_ERROR_CODE: "011A"}, {DM_WATER_PUMP: 1}, "refrigerant_protection"),
        ({DM_ERROR_CODE: "011A"}, {DM_POWER: 0}, None),
        ({DM_MODE: 5}, {DM_FAN_SPEED: 1}, "fan_speed_fixed"),
        ({DM_MODE: 1}, {DM_HUMIDITY_TARGET: 45}, "humidity_fixed"),
        ({DM_MODE: 5}, {DM_HUMIDITY_TARGET: 45}, "humidity_fixed"),
        ({DM_POWER: 0}, {DM_MODE: 1}, "off"),
        ({DM_POWER: 0}, {DM_HUMIDITY_TARGET: 45}, None),
        ({DM_CHILD_LOCK: 1}, {DM_POWER: 0}, "child_lock"),
        ({DM_CHILD_LOCK: 1}, {DM_CHILD_LOCK: 0}, None),
        ({DM_CHILD_LOCK: 1}, {DM_CHILD_LOCK: 0, DM_POWER: 0}, "child_lock"),
        ({}, {DM_MODE: 1}, None),
    ],
)
def test_blocked_commands_follow_the_app(params, command, reason):
    """Commands AC Freedom greys out are refused with the app's reason."""
    profile = get_product_profile(DM_PRODUCT_ID)
    device = _dehumidifier(**params)
    if reason is None:
        assert planned(profile, device, command) == [command]
        return
    with pytest.raises(CommandRefusedError) as err:
        profile.plan_commands(device, command)
    assert err.value.translation_key == f"dehumidifier_{reason}"


async def test_bootstrap_reads_each_special_param_and_decodes_status():
    """Inventory sends one GET per special param and expands the status blob."""
    control = FakeInitialParamsControl(
        {
            (DM_STATUS,): {DM_STATUS: APP_SAMPLE_STATUS, DM_MODEL: 7},
            (DM_SUPPORT,): {DM_SUPPORT: "FFFFFF", DM_MODEL: 7},
            (DM_ERROR_CODE,): {DM_ERROR_CODE: "0000", DM_MODEL: 7},
        }
    )
    devices = await DeviceInventory(
        FakeInventorySession(_api_dehumidifier()), control
    ).get_devices("family1")

    assert control.queries == [[DM_STATUS], [DM_SUPPORT], [DM_ERROR_CODE]]
    params = devices[0]["params"]
    assert DM_STATUS not in params
    assert params[DM_POWER] == 1
    assert params[DM_HUMIDITY_TARGET] == 40
    assert params[DM_ERROR_CODE] == "0000"


async def test_pushed_status_is_expanded_and_commands_stay_optimistic(hass):
    """A pushed blob updates fields; a later command is not reverted by it."""
    coordinator = _coordinator(hass, _dehumidifier())
    coordinator._handle_websocket_updates(
        (DeviceUpdate("dm1", {DM_STATUS: "00010132000400"}),)
    )
    params = coordinator.get_device_by_endpoint_id("dm1")["params"]
    assert DM_STATUS not in params
    assert params[DM_POWER] == 0
    assert params[DM_MODE] == 1
    assert params[DM_HUMIDITY_AMBIENT] == 4

    await coordinator.async_set_device_params("dm1", {DM_POWER: 1})
    assert coordinator.get_device_by_endpoint_id("dm1")["params"][DM_POWER] == 1


async def test_dehumidifier_entity_state_and_commands(hass):
    """The humidifier entity maps power, modes and humidity both ways."""
    coordinator = _coordinator(hass, _dehumidifier())
    entity = AuxDehumidifierEntity(coordinator, "dm1", DEHUMIDIFIER_DESCRIPTION)
    entity.async_write_ha_state = MagicMock()

    assert entity.device_class is HumidifierDeviceClass.DEHUMIDIFIER
    assert entity.is_on is True
    assert entity.mode == "manual"
    assert entity.available_modes == ["manual", "continuous", "drying"]
    assert entity.target_humidity == 50
    assert entity.current_humidity == 62
    assert (entity.min_humidity, entity.max_humidity) == (30, 80)
    assert entity.target_humidity_step == 5

    api = coordinator.api.set_device_params
    await entity.async_set_humidity(57)
    assert api.await_args.args[1] == {DM_HUMIDITY_TARGET: 55}
    await entity.async_set_humidity(99)
    assert api.await_args.args[1] == {DM_HUMIDITY_TARGET: 80}
    await entity.async_set_mode("drying")
    assert api.await_args.args[1] == {DM_MODE: 5, DM_FAN_SPEED: 5}
    entity._handle_coordinator_update()
    assert entity.mode == "drying"
    with pytest.raises(ServiceValidationError) as err:
        await entity.async_set_humidity(40)
    assert err.value.translation_key == "dehumidifier_humidity_fixed"
    with pytest.raises(HomeAssistantError):
        await entity.async_set_mode("eco")
    await entity.async_turn_off()
    assert api.await_args.args[1] == {DM_POWER: 0}
    await entity.async_turn_on()
    assert api.await_args.args[1] == {DM_POWER: 1}

    params = entity._device["params"]
    params.update({DM_MODE: 2})
    assert entity.mode == "eco"
    for key in (DM_POWER, DM_MODE, DM_HUMIDITY_TARGET, DM_HUMIDITY_AMBIENT):
        params.pop(key)
    assert entity.is_on is None
    assert entity.mode is None
    assert entity.target_humidity is None
    assert entity.current_humidity is None


async def test_platform_factories_create_dehumidifier_entities(hass):
    """Each platform adds the dehumidifier entities its support bits allow."""
    device = _dehumidifier(**{DM_SUPPORT: "2A2A02", DM_FILTER: 0x80 | 37})
    coordinator = _coordinator(hass, device)
    entry = SimpleNamespace(runtime_data=coordinator, async_on_unload=MagicMock())

    added = {}
    for name, platform in (
        ("humidifier", humidifier_platform),
        ("climate", climate_platform),
        ("select", select_platform),
        ("switch", switch_platform),
        ("sensor", sensor_platform),
        ("binary_sensor", binary_sensor_platform),
    ):
        add_entities = MagicMock()
        await platform.async_setup_entry(hass, entry, add_entities)
        added[name] = {
            entity.entity_description.key: entity
            for call in add_entities.call_args_list
            for entity in call.args[0]
        }

    assert list(added["humidifier"]) == ["dehumidifier"]
    assert added["climate"] == {}
    assert set(added["switch"]) == {DM_WATER_PUMP}
    assert set(added["sensor"]) == {DM_HUMIDITY_AMBIENT, DM_FILTER}
    assert set(added["binary_sensor"]) == {
        "filter_needs_cleaning",
        "flood_protection",
        "refrigerant_protection",
    }

    fan = added["select"][DM_FAN_SPEED]
    fan.async_write_ha_state = MagicMock()
    assert fan.options == ["low", "medium", "high"]
    assert fan.current_option == "medium"
    await fan.async_select_option("high")
    assert coordinator.api.set_device_params.await_args.args[1] == {DM_FAN_SPEED: 5}

    assert added["sensor"][DM_HUMIDITY_AMBIENT].native_value == 62
    assert added["sensor"][DM_FILTER].native_value == 37
    assert added["binary_sensor"]["filter_needs_cleaning"].is_on is True
    assert added["binary_sensor"]["flood_protection"].is_on is False

    pump = added["switch"][DM_WATER_PUMP]
    pump.async_write_ha_state = MagicMock()
    await pump.async_turn_on()
    assert coordinator.api.set_device_params.await_args.args[1] == {DM_WATER_PUMP: 1}
    _unload(entry)


async def test_fan_select_follows_support_and_reports_unknown(hass):
    """The fan select lists only supported speeds and tolerates missing state."""
    device = _dehumidifier(**{DM_SUPPORT: "2A2200"})
    device["params"].pop(DM_FILTER)
    coordinator = _coordinator(hass, device)
    entry = SimpleNamespace(runtime_data=coordinator, async_on_unload=MagicMock())
    selects = MagicMock()
    binary_sensors = MagicMock()
    await select_platform.async_setup_entry(hass, entry, selects)
    await binary_sensor_platform.async_setup_entry(hass, entry, binary_sensors)

    fan = selects.call_args.args[0][0]
    assert fan.options == ["low", "high"]
    assert fan.current_option is None
    filter_sensor = next(
        entity
        for entity in binary_sensors.call_args.args[0]
        if entity.entity_description.key == "filter_needs_cleaning"
    )
    assert filter_sensor.is_on is None
    _unload(entry)


async def test_offline_start_waits_for_reported_support(hass):
    """Optional controls are decided by the unit, not by an empty snapshot."""
    offline = _dehumidifier()
    offline.update(state=0, params={})
    coordinator = _coordinator(hass, offline)
    entry = SimpleNamespace(runtime_data=coordinator, async_on_unload=MagicMock())
    switches, selects = MagicMock(), MagicMock()
    await switch_platform.async_setup_entry(hass, entry, switches)
    await select_platform.async_setup_entry(hass, entry, selects)
    switches.assert_not_called()
    selects.assert_not_called()

    coordinator._state.reconcile(
        [_dehumidifier(**{DM_SUPPORT: "080202"})],
        complete=True,
        scan_revision=coordinator._state.revision,
    )
    coordinator._publish_devices()
    assert [e.entity_description.key for e in switches.call_args.args[0]] == [
        DM_WATER_PUMP
    ]
    assert selects.call_args.args[0][0].options == ["low"]
    _unload(entry)


async def _scan(coordinator, support):
    """Run one inventory scan whose support query has the given outcome."""
    control = FakeInitialParamsControl(
        {
            (DM_STATUS,): {DM_STATUS: APP_SAMPLE_STATUS},
            (DM_SUPPORT,): support,
            (DM_ERROR_CODE,): {DM_ERROR_CODE: "0000"},
        }
    )
    devices = await DeviceInventory(
        FakeInventorySession(_api_dehumidifier()), control
    ).get_devices("family1")
    coordinator._state.reconcile(
        devices, complete=True, scan_revision=coordinator._state.revision
    )
    coordinator._publish_devices()


async def _optional_controls(hass, coordinator):
    """Set up both platforms and return a reader for the controls they added."""
    entry = SimpleNamespace(runtime_data=coordinator, async_on_unload=MagicMock())
    added = MagicMock()
    await switch_platform.async_setup_entry(hass, entry, added)
    await select_platform.async_setup_entry(hass, entry, added)

    def controls():
        entities = [entity for call in added.call_args_list for entity in call.args[0]]
        return {
            entity.entity_description.key: getattr(entity, "_attr_options", None)
            for entity in entities
        }

    return entry, controls


ALL_CONTROLS = {
    DM_CHILD_LOCK: None,
    DM_WATER_PUMP: None,
    DM_HEALTH: None,
    DM_FAN_SPEED: ["low", "medium", "high"],
}


@pytest.mark.parametrize(
    "failure", [AuxNetworkError("timeout"), AuxDeviceError(code=-3)]
)
async def test_failed_support_query_is_retried_before_adding_controls(hass, failure):
    """One failed query must not add controls the unit does not have."""
    offline = _api_dehumidifier()
    offline.update(state=0, params={})
    coordinator = _coordinator(hass, offline)
    entry, controls = await _optional_controls(hass, coordinator)

    await _scan(coordinator, failure)
    assert controls() == {}
    await _scan(coordinator, {DM_SUPPORT: "080202"})
    expected = {DM_WATER_PUMP: None, DM_FAN_SPEED: ["low"]}
    assert controls() == expected
    # A later failure neither removes nor duplicates them.
    await _scan(coordinator, failure)
    assert controls() == expected
    _unload(entry)


async def test_pushed_error_code_does_not_decide_support(hass):
    """A push before the first scan says nothing about optional controls."""
    offline = _api_dehumidifier()
    offline.update(state=0, params={})
    coordinator = _coordinator(hass, offline)
    entry, controls = await _optional_controls(hass, coordinator)

    coordinator._state.apply_updates(
        [DeviceUpdate(offline["endpointId"], {DM_ERROR_CODE: "0000"}, available=True)]
    )
    coordinator._publish_devices()
    params = coordinator.get_device_by_endpoint_id(offline["endpointId"])["params"]
    assert params == {DM_ERROR_CODE: "0000"}
    assert controls() == {}
    await _scan(coordinator, {DM_SUPPORT: "080202"})
    assert controls() == {DM_WATER_PUMP: None, DM_FAN_SPEED: ["low"]}
    _unload(entry)


@pytest.mark.parametrize("answer", [{}, AuxDeviceError(code=-49025)])
async def test_unit_without_support_bitmap_keeps_all_controls(hass, answer):
    """A unit that answers without a bitmap keeps every optional control."""
    offline = _api_dehumidifier()
    offline.update(state=0, params={})
    coordinator = _coordinator(hass, offline)
    entry, controls = await _optional_controls(hass, coordinator)
    await _scan(coordinator, answer)
    assert controls() == ALL_CONTROLS
    _unload(entry)
