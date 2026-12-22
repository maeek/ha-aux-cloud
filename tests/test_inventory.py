"""Behavior-level DNA inventory tests."""

from unittest.mock import AsyncMock, MagicMock

from custom_components.aux_cloud.api import AuxDeviceError
from custom_components.aux_cloud.device_metadata import (
    AUX_PROTOCOL_VERSION,
    AUX_QUERY_FAILURES,
)
from custom_components.aux_cloud.devices import (
    AC_INDOOR_FUNC4,
    AC_MODE_SPECIAL,
    AC_SUPPORT_FUNC,
    HP_ENERGY_TOTAL,
    HP_ENERGY_WATER_PUMP,
    HP_HOT_WATER_TANK_TEMPERATURE,
    HP_STATISTICS_PARAMS,
    HP_SUB_MACHINE,
    V3_HEAT_PUMP_QUERIES,
    DeviceType,
)
from custom_components.aux_cloud.dna.inventory import DeviceInventory

from .api_helpers import (
    FakeInitialParamsControl,
    FakeInventorySession,
    mock_device,
    mock_heat_pump,
)


async def test_empty_device_list_skips_state_and_bootstrap_queries() -> None:
    """Do not send querystate requests for empty personal or shared lists."""
    session = MagicMock(userid="user")
    session.make_request = AsyncMock(
        return_value={"status": 0, "data": {"endpoints": []}}
    )
    control = FakeInitialParamsControl({})

    devices = await DeviceInventory(session, control).get_devices("family1")

    assert devices == []
    session.make_request.assert_awaited_once()
    assert control.queries == []


async def test_profiles_drive_bootstrap_while_offline_and_unknown_devices_are_safe():
    """Only audited, online devices receive their profile-owned query plan."""
    device = mock_device()
    control = FakeInitialParamsControl(
        {
            (): {"pwr": 1},
            (AC_MODE_SPECIAL,): {"mode": 4},
            (AC_SUPPORT_FUNC,): {AC_SUPPORT_FUNC: "0000000000"},
        }
    )
    devices = await DeviceInventory(FakeInventorySession(device), control).get_devices(
        "family1"
    )
    assert control.queries == [[], [AC_MODE_SPECIAL], [AC_SUPPORT_FUNC]]
    assert devices[0]["params"] == {
        "pwr": 1,
        "mode": 4,
        AC_SUPPORT_FUNC: "0000000000",
    }
    assert devices[0]["profile"].device_type is DeviceType.AIR_CONDITIONER

    for safe_device, online in ((mock_device(), False), (mock_device(), True)):
        if online:
            safe_device["productId"] = "unknown-product"
        safe_control = FakeInitialParamsControl({})
        devices = await DeviceInventory(
            FakeInventorySession(safe_device, online=online), safe_control
        ).get_devices("family1")
        assert safe_control.queries == []
        assert devices[0]["params"] == {}


async def test_successful_query_batches_are_merged_independently():
    """A failed general or special query cannot discard the successful batch."""
    for responses, expected in (
        (
            {
                (): {"pwr": 1},
                (AC_MODE_SPECIAL,): ValueError("special failed"),
                (AC_SUPPORT_FUNC,): ValueError("special failed"),
            },
            {"pwr": 1},
        ),
        (
            {
                (): ValueError("primary failed"),
                (AC_MODE_SPECIAL,): {"mode": 4},
                (AC_SUPPORT_FUNC,): {},
            },
            {"mode": 4},
        ),
    ):
        device = mock_device()
        devices = await DeviceInventory(
            FakeInventorySession(device), FakeInitialParamsControl(responses)
        ).get_devices("family1")
        assert devices[0]["params"] == expected


async def test_heat_pump_metadata_and_compatibility_fallback_select_v3_queries():
    """v3 metadata is authoritative; -49025 only upgrades stale legacy metadata."""
    stale = mock_heat_pump(ver=2)
    stale_control = FakeInitialParamsControl(
        {
            (): AuxDeviceError(code=-49025),
            (HP_HOT_WATER_TANK_TEMPERATURE,): AuxDeviceError(code=-49025),
            ("ver",): {"ver": 4},
            ("ver", "key_states", "common_states"): {
                "ver": 4,
                "key_states": "000044",
            },
            ("ver", "hp_auto_wtemp", "water_tank_dif", "eco"): {"eco": 1},
            ("ver", "mute"): {"mute": 0},
            (*HP_STATISTICS_PARAMS, HP_ENERGY_WATER_PUMP, HP_SUB_MACHINE, "ver"): {
                HP_ENERGY_TOTAL: "d2040000"
            },
        }
    )
    inventory = DeviceInventory(FakeInventorySession(stale), stale_control)
    devices = await inventory.get_devices("family1")
    assert devices[0][AUX_PROTOCOL_VERSION] == 4
    assert devices[0]["params"][HP_HOT_WATER_TANK_TEMPERATURE] == 360
    assert devices[0][AUX_QUERY_FAILURES][0]["code"] == -49025
    assert stale_control.queries == [
        [],
        [HP_HOT_WATER_TANK_TEMPERATURE],
        *[list(query) for query in V3_HEAT_PUMP_QUERIES],
        [*HP_STATISTICS_PARAMS, HP_ENERGY_WATER_PUMP, HP_SUB_MACHINE, "ver"],
    ]
    assert devices[0]["params"][HP_ENERGY_TOTAL] == "d2040000"

    v3 = mock_heat_pump(ver=3)
    v3_control = FakeInitialParamsControl(
        {
            ("ver",): AuxDeviceError(code=-49025),
            ("ver", "key_states", "common_states"): {"key_states": "000044"},
            ("ver", "hp_auto_wtemp", "water_tank_dif", "eco"): {"eco": 1},
            ("ver", "mute"): {"mute": 0},
            # A unit that refuses the statistics query keeps everything else.
            (*HP_STATISTICS_PARAMS, HP_SUB_MACHINE, "ver"): AuxDeviceError(code=-1),
        }
    )
    devices = await DeviceInventory(FakeInventorySession(v3), v3_control).get_devices(
        "family1"
    )
    assert v3_control.queries == [
        *[list(query) for query in V3_HEAT_PUMP_QUERIES],
        [*HP_STATISTICS_PARAMS, HP_SUB_MACHINE, "ver"],
    ]
    assert devices[0]["params"][HP_HOT_WATER_TANK_TEMPERATURE] == 360
    assert [] not in v3_control.queries
    assert devices[0][AUX_QUERY_FAILURES][0]["code"] == -49025


async def test_legacy_heat_pumps_get_no_new_queries():
    """Heat pumps that never answer with key_states are read exactly as before."""
    control = FakeInitialParamsControl(
        {
            (): {"ac_pwr": 1, "ecomode": 0, "qtmode": 0},
            (HP_HOT_WATER_TANK_TEMPERATURE,): {HP_HOT_WATER_TANK_TEMPERATURE: 45},
        }
    )
    await DeviceInventory(
        FakeInventorySession(mock_heat_pump(ver=1)), control
    ).get_devices("family1")
    assert control.queries == [[], [HP_HOT_WATER_TANK_TEMPERATURE]]


async def test_anti_freeze_frame_is_read_only_when_the_unit_supports_it():
    """The 8°C frame follows the support bitmap, like AC Freedom's page load."""
    for support, expected_queries, expected_frame in (
        ("0000000004", [[AC_INDOOR_FUNC4]], "10"),
        ("00000000fb", [], None),
    ):
        control = FakeInitialParamsControl(
            {
                (): {"pwr": 1},
                (AC_MODE_SPECIAL,): {"mode": 4},
                (AC_SUPPORT_FUNC,): {AC_SUPPORT_FUNC: support},
                (AC_INDOOR_FUNC4,): {AC_INDOOR_FUNC4: "10"},
            }
        )
        devices = await DeviceInventory(
            FakeInventorySession(mock_device()), control
        ).get_devices("family1")
        assert control.queries[3:] == expected_queries
        assert devices[0]["params"].get(AC_INDOOR_FUNC4) == expected_frame
