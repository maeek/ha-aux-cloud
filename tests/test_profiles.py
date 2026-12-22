"""Device-profile and normalization regression tests."""

import pytest

from custom_components.aux_cloud.devices import (
    AC_ANTI_FREEZE_OFF,
    AC_FAN_SPEED,
    AC_INDOOR_FUNC4,
    AC_INDOOR_FUNC_FRAME,
    AC_MODE_COOLING,
    AC_MODE_HEATING,
    AC_MODE_SPECIAL,
    AC_POWER,
    AC_POWER_LIMIT,
    AC_POWER_LIMIT_SWITCH,
    AC_SLEEP,
    AC_SLEEP_DIY,
    AC_SUPPORT_FUNC,
    AC_TEMPERATURE_CONVERSION,
    AC_TEMPERATURE_DECIMAL,
    AC_TEMPERATURE_TARGET,
    AC_TEMPERATURE_UNIT,
    AUX_MODE,
    HP_HOT_WATER_TANK_TEMPERATURE,
    V3_HEAT_PUMP_QUERIES,
    CommandRefusedError,
    DeviceType,
    anti_freeze_state,
    decode_v3_hp_tank_temp_from_key_states,
    encode_ac_temperature_command,
    encode_anti_freeze_command,
    get_product_profile,
    is_anti_freeze_active,
    normalize_device_params,
    supports_anti_freeze,
)

from .api_helpers import mock_device, mock_heat_pump, planned


def test_profiles_own_safe_query_plans_and_protocol_resolution():
    """Profiles select audited AC/HP queries without response-derived discovery."""
    ac = mock_device()
    ac_profile = get_product_profile(ac["productId"])
    assert ac_profile.device_type is DeviceType.AIR_CONDITIONER
    assert ac_profile.initial_param_queries(ac) == [
        [],
        [AC_MODE_SPECIAL],
        [AC_SUPPORT_FUNC],
    ]
    plain = {**ac, "productId": f"{'0' * 24}2a4e0000"}
    assert get_product_profile(plain["productId"]).initial_param_queries(plain) == [
        [],
        [AC_MODE_SPECIAL],
    ]
    assert AC_POWER in ac_profile.params

    legacy = mock_heat_pump(ver=2)
    legacy_profile = get_product_profile(legacy["productId"])
    assert legacy_profile.initial_param_queries(legacy) == [
        [],
        [HP_HOT_WATER_TANK_TEMPERATURE],
    ]
    v3 = mock_heat_pump(ver=4)
    assert legacy_profile.initial_param_queries(v3) == [
        list(query) for query in V3_HEAT_PUMP_QUERIES
    ]
    unknown_profile = get_product_profile("unknown")
    assert unknown_profile.device_type is DeviceType.UNKNOWN
    assert unknown_profile.initial_param_queries(mock_device()) == []


def test_profiles_enforce_product_specific_command_quirks():
    """Audited products expose only their verified modes and writable controls."""
    constraints = [
        ("28620000", False, True, True, True),
        ("45620000", False, True, True, False),
        ("56ac0000", True, False, False, True),
        ("a44e0000", True, False, False, True),
        ("c5510000", False, True, True, True),
        ("c9100100", False, True, True, False),
    ]
    for suffix, auto, extended_fan, horizontal, power_limit in constraints:
        profile = get_product_profile(f"{'0' * 24}{suffix}")
        assert (4 in profile.hvac_modes) is auto
        assert (6 in profile.fan_speeds and 7 in profile.fan_speeds) is extended_fan
        assert profile.horizontal_swing is horizontal
        assert (AC_POWER_LIMIT in profile.writable_params) is power_limit

    heat_pump = mock_heat_pump(ver=4)
    params, vals = get_product_profile(heat_pump["productId"]).prepare_command(
        heat_pump, ["hp_pwr"], [[{"idx": 1, "val": 1}]]
    )
    assert params == ["hp_pwr", "ver"]
    assert vals[-1] == [{"idx": 1, "val": 4}]


def test_ac_temperature_wire_formats_round_trip():
    """Standard, Fahrenheit and half-degree products retain exact targets."""
    assert encode_ac_temperature_command(mock_device(), 16.5) == {
        AC_TEMPERATURE_TARGET: 165
    }

    fahrenheit = mock_device()
    fahrenheit["params"] = {AC_TEMPERATURE_UNIT: 2}
    encoded = encode_ac_temperature_command(fahrenheit, 17.2)
    assert encoded == {
        AC_TEMPERATURE_TARGET: 170,
        AC_TEMPERATURE_UNIT: 2,
        AC_TEMPERATURE_DECIMAL: 0,
        AC_TEMPERATURE_CONVERSION: 2,
    }
    fahrenheit["params"] = encoded
    normalize_device_params(fahrenheit)
    assert fahrenheit["params"][AC_TEMPERATURE_TARGET] == 172
    assert (
        encode_ac_temperature_command(fahrenheit, (66 - 32) / 1.8)[
            AC_TEMPERATURE_CONVERSION
        ]
        == 8
    )

    half_degree = mock_device()
    half_degree["productId"] = f"{'0' * 24}1f620000"
    half_degree["params"] = encode_ac_temperature_command(half_degree, 16.5)
    assert half_degree["params"] == {
        AC_TEMPERATURE_TARGET: 160,
        AC_TEMPERATURE_DECIMAL: 1,
    }
    normalize_device_params(half_degree)
    assert half_degree["params"][AC_TEMPERATURE_TARGET] == 165


@pytest.mark.parametrize("version", [1, 2, 3, 4])
@pytest.mark.parametrize(
    "parameter,value", [("ac_temp", 410), ("ac_mode", 4), ("ac_pwr", 1)]
)
def test_heat_pump_commands_include_known_protocol_versions(version, parameter, value):
    """H16 protocol-v1 writes require ver just like newer heat pumps (#84)."""
    device = mock_heat_pump(ver=version)
    params = [parameter]
    vals = [[{"idx": 1, "val": value}]]

    prepared_params, prepared_vals = get_product_profile(
        device["productId"]
    ).prepare_command(device, params, vals)

    assert prepared_params == [parameter, "ver"]
    assert prepared_vals == [*vals, [{"idx": 1, "val": version}]]
    assert params == [parameter]
    assert vals == [[{"idx": 1, "val": value}]]


def test_command_protocol_version_is_not_guessed_or_duplicated():
    """Preserve explicit versions and leave AC/unknown-version commands unchanged."""
    unknown = mock_heat_pump()
    del unknown["extern"]
    for device in (mock_device(), unknown):
        assert get_product_profile(device["productId"]).prepare_command(
            device, ["pwr"], [[{"idx": 1, "val": 1}]]
        ) == (["pwr"], [[{"idx": 1, "val": 1}]])

    device = mock_heat_pump(ver=1)
    params = ["ac_pwr", "ver"]
    vals = [[{"idx": 1, "val": 1}], [{"idx": 1, "val": 1}]]
    assert get_product_profile(device["productId"]).prepare_command(
        device, params, vals
    ) == (params, vals)


def test_v3_heat_pump_tank_temperature_decoder_fails_closed():
    """The verified key-state byte is decoded; malformed values remain unknown."""
    device = mock_heat_pump(ver=3)
    device["params"] = {"key_states": "000044"}
    normalize_device_params(device)
    assert device["params"][HP_HOT_WATER_TANK_TEMPERATURE] == 360
    assert all(
        decode_v3_hp_tank_temp_from_key_states(value) is None
        for value in ("", "00", "zz", "000000", "0000ff")
    )


def test_anti_freeze_frame_matches_ac_freedom_bit_layout():
    """Bits 5-4 of the first frame byte carry 8°C heating; the rest is preserved."""
    assert supports_anti_freeze({AC_SUPPORT_FUNC: "0000000004"})
    assert not supports_anti_freeze({AC_SUPPORT_FUNC: "00000000fb"})
    assert not supports_anti_freeze({AC_SUPPORT_FUNC: "00000000"})
    assert not supports_anti_freeze({AC_SUPPORT_FUNC: "zz"})
    assert not supports_anti_freeze({})

    assert anti_freeze_state({AC_INDOOR_FUNC4: "10"}) == AC_ANTI_FREEZE_OFF
    assert is_anti_freeze_active({AC_INDOOR_FUNC4: "20ab"})
    assert anti_freeze_state({AC_INDOOR_FUNC4: ""}) is None

    assert encode_anti_freeze_command({AC_INDOOR_FUNC4: "10"}, True) == {
        AC_INDOOR_FUNC4: "20"
    }
    assert encode_anti_freeze_command({AC_INDOOR_FUNC4: "e53b"}, False) == {
        AC_INDOOR_FUNC4: "d53b"
    }
    assert encode_anti_freeze_command({}, True) is None


def test_indoor_function_frames_are_sent_alone_with_their_frame_marker():
    """Frames get AC Freedom's marker and cannot ride along other controls."""
    device = mock_device()
    profile = get_product_profile(device["productId"])
    assert profile.followup_param_queries({AC_SUPPORT_FUNC: "0000000004"}) == [
        [AC_INDOOR_FUNC4]
    ]
    assert profile.followup_param_queries({AC_SUPPORT_FUNC: "0000000000"}) == []
    assert profile.invalid_command_parameter({AC_INDOOR_FUNC4: "20"}) is None
    assert (
        profile.invalid_command_parameter({AC_INDOOR_FUNC4: "20", AC_POWER: 1})
        == AC_INDOOR_FUNC4
    )
    assert profile.prepare_command(
        device, [AC_INDOOR_FUNC4], [[{"idx": 1, "val": "20"}]]
    ) == (
        [AC_INDOOR_FUNC4, AC_INDOOR_FUNC_FRAME],
        [[{"idx": 1, "val": "20"}], [{"idx": 1, "val": "09"}]],
    )

    plain = get_product_profile(f"{'0' * 24}c5510000")
    assert not plain.function_frames
    assert plain.invalid_command_parameter({AC_INDOOR_FUNC4: "20"}) == AC_INDOOR_FUNC4
    assert plain.followup_param_queries({AC_SUPPORT_FUNC: "0000000004"}) == []
    assert get_product_profile(f"{'0' * 24}28620000").function_frames


def _anti_freeze_device(frame, **params):
    device = mock_device()
    device["params"] = {
        AC_POWER: 1,
        AUX_MODE: AC_MODE_HEATING,
        AC_SUPPORT_FUNC: "0000000004",
        AC_INDOOR_FUNC4: frame,
        **params,
    }
    return device


@pytest.mark.parametrize(
    ("values", "expected"),
    [
        (
            {AC_POWER: 0},
            [{AC_INDOOR_FUNC4: "10"}, {AC_TEMPERATURE_TARGET: 250, AC_POWER: 0}],
        ),
        (
            {AUX_MODE: AC_MODE_COOLING, AC_TEMPERATURE_TARGET: 220},
            [
                {AC_INDOOR_FUNC4: "10"},
                {AUX_MODE: AC_MODE_COOLING, AC_TEMPERATURE_TARGET: 220},
            ],
        ),
        (
            {AC_SLEEP: 1},
            [{AC_INDOOR_FUNC4: "10"}, {AC_TEMPERATURE_TARGET: 250, AC_SLEEP: 1}],
        ),
        ({AC_TEMPERATURE_TARGET: 220}, "anti_freeze_active"),
        ({AC_FAN_SPEED: 3}, "anti_freeze_active"),
        (
            {AUX_MODE: AC_MODE_HEATING, AC_POWER: 1},
            [{AUX_MODE: AC_MODE_HEATING, AC_POWER: 1}],
        ),
        ({AC_INDOOR_FUNC4: "10"}, [{AC_INDOOR_FUNC4: "10"}]),
    ],
)
def test_running_anti_freeze_plans_exits_and_refuses_locked_controls(values, expected):
    """Leaving heating exits 8°C first and restores 25°C; locked controls are refused."""
    device = _anti_freeze_device("20")
    profile = get_product_profile(device["productId"])
    if isinstance(expected, str):
        with pytest.raises(CommandRefusedError) as err:
            profile.plan_commands(device, values)
        assert err.value.translation_key == expected
    else:
        assert planned(profile, device, values) == expected
    assert planned(profile, _anti_freeze_device("10"), values) == [values]


@pytest.mark.parametrize(
    ("params", "expected"),
    [
        (
            {},
            [{AC_INDOOR_FUNC4: "20"}, {AC_FAN_SPEED: 0, AC_SLEEP: 0, AC_SLEEP_DIY: 1}],
        ),
        ({AUX_MODE: AC_MODE_COOLING}, "anti_freeze_requires_heat"),
        ({AC_POWER: 0}, "anti_freeze_requires_heat"),
        ({AC_POWER_LIMIT_SWITCH: 1}, "anti_freeze_power_limit"),
    ],
)
def test_starting_anti_freeze_needs_heating_and_resets_fan_and_sleep(params, expected):
    """8°C heating starts only from heat mode, then AC Freedom resets fan and sleep."""
    device = _anti_freeze_device("10", **params)
    profile = get_product_profile(device["productId"])
    start = {AC_INDOOR_FUNC4: "20"}
    if isinstance(expected, str):
        with pytest.raises(CommandRefusedError) as err:
            profile.plan_commands(device, start)
        assert err.value.translation_key == expected
    else:
        assert planned(profile, device, start) == expected


def test_profiles_without_function_frames_send_commands_unchanged():
    device = _anti_freeze_device("20")
    device["productId"] = f"{'0' * 24}c5510000"
    profile = get_product_profile(device["productId"])
    assert planned(profile, device, {AC_POWER: 0}) == [{AC_POWER: 0}]


def test_anti_freeze_rules_need_reported_support():
    """A frame alone never locks a unit that has no 8°C switch to unlock it."""
    device = _anti_freeze_device("2000", **{AC_SUPPORT_FUNC: "0000000000"})
    profile = get_product_profile(device["productId"])
    for values in ({AC_TEMPERATURE_TARGET: 220}, {AC_POWER: 0}):
        assert planned(profile, device, values) == [values]
