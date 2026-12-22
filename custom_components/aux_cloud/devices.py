"""Public AUX device definitions, capabilities, and parameter rules."""

from __future__ import annotations

from collections.abc import Collection, Mapping
from dataclasses import dataclass
from enum import StrEnum
from typing import Any

from .api.models import AuxDevice
from .device_metadata import AUX_SUPPORT_UNREPORTED, get_protocol_version

# Common constants
AUX_MODE = "ac_mode"

AUX_ECOMODE = "ecomode"
AUX_ECOMODE_OFF = {AUX_ECOMODE: 0}
AUX_ECOMODE_ON = {AUX_ECOMODE: 1}
AUX_ERROR_FLAG = "err_flag"

# AC constants
AC_POWER = "pwr"
AC_POWER_OFF = {AC_POWER: 0}
AC_POWER_ON = {AC_POWER: 1}

AC_TEMPERATURE_TARGET = "temp"
AC_TEMPERATURE_AMBIENT = "envtemp"
AC_TEMPERATURE_UNIT = "tempunit"
AC_TEMPERATURE_DECIMAL = "ac_tempdec"
AC_TEMPERATURE_CONVERSION = "ac_tempconvert"

AC_MODE_COOLING = 0
AC_MODE_HEATING = 1
AC_MODE_DRY = 2
AC_MODE_FAN = 3
AC_MODE_AUTO = 4

AC_SWING_VERTICAL = "ac_vdir"
AC_SWING_VERTICAL_ON = {AC_SWING_VERTICAL: 1}
AC_SWING_VERTICAL_OFF = {AC_SWING_VERTICAL: 0}

AC_SWING_HORIZONTAL = "ac_hdir"
AC_SWING_HORIZONTAL_ON = {AC_SWING_HORIZONTAL: 1}
AC_SWING_HORIZONTAL_OFF = {AC_SWING_HORIZONTAL: 0}

AC_AUXILIARY_HEAT = "ac_astheat"

AC_CLEAN = "ac_clean"

AC_HEALTH = "ac_health"

AC_CHILD_LOCK = "childlock"

AC_COMFORTABLE_WIND = "comfwind"

AC_MILDEW_PROOF = "mldprf"

AC_SLEEP = "ac_slp"
AC_SLEEP_DIY = "sleepdiy"

# Function-support bitmap reported by newer split ACs, as a hex byte string.
AC_SUPPORT_FUNC = "support_func"
# Indoor-unit function frame: bits 5-4 of the first byte hold the 8°C heating state.
AC_INDOOR_FUNC4 = "set_indoor_func4"
# Frame marker AC Freedom attaches to every indoor-function write.
AC_INDOOR_FUNC_FRAME = "set_indoor_func9"
AC_INDOOR_FUNC_FRAME_SYNC = "09"
AC_ANTI_FREEZE_ON = 2
AC_ANTI_FREEZE_OFF = 1
# AC Freedom restores this target after leaving 8°C heating.
AC_ANTI_FREEZE_EXIT_TEMPERATURE_C = 25.0

AC_SCREEN_DISPLAY = "scrdisp"

AC_POWER_LIMIT = "pwrlimit"
AC_POWER_LIMIT_SWITCH = "pwrlimitswitch"

# This is a special parameter that allows for fetching envtemp from the AC.
AC_MODE_SPECIAL = "mode"

AC_FAN_SPEED = "ac_mark"
AC_FAN_AUTO = 0
AC_FAN_LOW = 1
AC_FAN_MEDIUM = 2
AC_FAN_HIGH = 3
AC_FAN_TURBO = 4
AC_FAN_MUTE = 5
AC_FAN_MEDIUM_LOW = 6
AC_FAN_MEDIUM_HIGH = 7


# Heat Pump constants
HP_MODE_COOLING = 1
HP_MODE_HEATING = 4

HP_HEATER_POWER = "ac_pwr"
HP_HEATER_POWER_OFF = {HP_HEATER_POWER: 0}
HP_HEATER_POWER_ON = {HP_HEATER_POWER: 1}

HP_HEATER_TEMPERATURE_TARGET = "ac_temp"

HP_HEATER_AUTO_WATER_TEMP = "hp_auto_wtemp"
"""
Auto water temperature control for heat pump.
    0 - Off
    1...8 - Predefined controls
    9 - User defined control - set manually on heat pump
"""

HP_WATER_POWER = "hp_pwr"
HP_WATER_POWER_OFF = {HP_WATER_POWER: 0}
HP_WATER_POWER_ON = {HP_WATER_POWER: 1}

HP_QUIET_MODE = "qtmode"

HP_HOT_WATER_TANK_TEMPERATURE = "hp_water_tank_temp"
HP_HOT_WATER_TEMPERATURE_TARGET = "hp_hotwater_temp"

HP_WATER_FAST_HOTWATER = "hp_fast_hotwater"
HP_WATER_FAST_HOTWATER_ON = {HP_WATER_FAST_HOTWATER: 1}
HP_WATER_FAST_HOTWATER_OFF = {HP_WATER_FAST_HOTWATER: 0}

# Newer heat pumps report these controls as hex frames instead of plain numbers.
# Byte 0 is the on/off flag, byte 1 the level, and the rest holds the timers.
HP_ECO_FRAME = "eco"
HP_MUTE_FRAME = "mute"
HP_CONTROL_FRAMES = {AUX_ECOMODE: HP_ECO_FRAME, HP_QUIET_MODE: HP_MUTE_FRAME}
HP_KEY_STATES = "key_states"

# Lifetime electricity counters: little-endian uint32 hex values in kWh.
HP_ENERGY_TOTAL = "current_total_elec"
HP_ENERGY_HEATING = "hot_total_elec"
HP_ENERGY_COOLING = "cold_total_elec"
HP_ENERGY_HOT_WATER = "hotwater_total_elec"
HP_ENERGY_MODULE_HEATER = "watermodule_heat_total_elec"
HP_ENERGY_TANK_HEATER = "watertank_heat_total_elec"
HP_ENERGY_WATER_PUMP = "water_pump_use_elec"
# Six little-endian uint16 values in hundredths.
HP_PERFORMANCE = "ability_effi_value"
HP_ERROR_CODE = "ac_errcode2"
# AC Freedom names the unit to read in a cascade; 1 is the main machine.
HP_SUB_MACHINE = "sub_machine_num"
HP_MAIN_MACHINE = 1
HP_STATISTICS_PARAMS = (
    HP_ENERGY_TOTAL,
    HP_ENERGY_HEATING,
    HP_ENERGY_COOLING,
    HP_ENERGY_HOT_WATER,
    HP_ENERGY_MODULE_HEATER,
    HP_ENERGY_TANK_HEATER,
    HP_PERFORMANCE,
)

# Dehumidifier constants
# The dehumidifier reports its state packed into the hex `status_data` blob,
# which normalization expands into the plain parameters commands use.
DM_POWER = "dm_pwr"
DM_MODE = "dm_mode"
DM_FAN_SPEED = "dm_mark"
DM_HUMIDITY_TARGET = "dm_humidity"
DM_HUMIDITY_AMBIENT = "env_humidity"
DM_WATER_PUMP = "water_pump"
DM_HEALTH = "health"
DM_CHILD_LOCK = AC_CHILD_LOCK
# AC Freedom spells the filter parameter this way.
DM_FILTER = "filer_warn"
DM_STATUS = "status_data"
DM_SUPPORT = AC_SUPPORT_FUNC
DM_ERROR_CODE = "dm_errcode"
# AC Freedom adds this to every dehumidifier command and status query.
DM_MODEL = "model"
DM_MODEL_VALUE = 7

DM_MODE_SMART = 0
DM_MODE_CONTINUOUS = 1
DM_MODE_ECO = 2
DM_MODE_MANUAL = 3
DM_MODE_QUIET = 4
DM_MODE_DRYING = 5

DM_FAN_LOW = 1
DM_FAN_MEDIUM = 3
DM_FAN_HIGH = 5

DM_HUMIDITY_MIN = 30
DM_HUMIDITY_MAX = 80
DM_HUMIDITY_STEP = 5

# Modes where AC Freedom locks the target humidity or the fan speed.
DM_FIXED_HUMIDITY_MODES = (DM_MODE_CONTINUOUS, DM_MODE_DRYING)
DM_FIXED_FAN_MODES = (DM_MODE_DRYING,)

DM_ERROR_REFRIGERANT_PROTECTION = 26
DM_ERROR_FLOOD_PROTECTION = 39

DM_FILTER_NEEDS_CLEANING = 0x80
DM_FILTER_RUNTIME_MASK = 0x7F

HEAT_PUMP_PRODUCT_IDS = ("000000000000000000000000c3aa0000",)
DEHUMIDIFIER_PRODUCT_IDS = ("00000000000000000000000082af0000",)

STANDARD_AC_PRODUCT_IDS = (
    "000000000000000000000000c0620000",
    "0000000000000000000000002a4e0000",
    "0000000000000000000000007faf0000",
)
TEMPDEC_AC_PRODUCT_IDS = ("0000000000000000000000001f620000",)
EXTENDED_FAN_AC_PRODUCT_IDS = (
    "00000000000000000000000028620000",
    "000000000000000000000000c5510000",
)
VRV_AC_PRODUCT_IDS = (
    "00000000000000000000000056ac0000",
    "000000000000000000000000a44e0000",
)
MULTI_SPLIT_AC_PRODUCT_IDS = ("00000000000000000000000045620000",)
# Non-VRV products whose AC Freedom page queries the function-support bitmap.
FUNCTION_FRAME_AC_PRODUCT_IDS = (
    "000000000000000000000000c0620000",
    "00000000000000000000000028620000",
)
SUBDEVICE_AC_PRODUCT_IDS = ("000000000000000000000000c9100100",)

AC_PARAMS = (
    AC_AUXILIARY_HEAT,
    AC_CLEAN,
    AC_SWING_HORIZONTAL,
    AC_HEALTH,
    AC_FAN_SPEED,
    AUX_MODE,
    AC_SLEEP,
    AC_SWING_VERTICAL,
    AUX_ECOMODE,
    AUX_ERROR_FLAG,
    AC_MILDEW_PROOF,
    AC_POWER,
    AC_SCREEN_DISPLAY,
    AC_TEMPERATURE_TARGET,
    AC_TEMPERATURE_AMBIENT,
    AC_POWER_LIMIT,
    AC_POWER_LIMIT_SWITCH,
    AC_CHILD_LOCK,
    AC_COMFORTABLE_WIND,
    "new_type",
    AC_TEMPERATURE_CONVERSION,
    AC_TEMPERATURE_DECIMAL,
    AC_SLEEP_DIY,
    "ac_errcode1",
    AC_TEMPERATURE_UNIT,
    "tenelec",
)
AC_SPECIAL_PARAMS = (AC_MODE_SPECIAL,)
FUNCTION_FRAME_AC_SPECIAL_PARAMS = (*AC_SPECIAL_PARAMS, AC_SUPPORT_FUNC)

HP_PARAMS = (
    "ac_errcode1",
    AUX_MODE,
    HP_HEATER_POWER,
    HP_HEATER_TEMPERATURE_TARGET,
    AUX_ECOMODE,
    AUX_ERROR_FLAG,
    HP_HEATER_AUTO_WATER_TEMP,
    HP_WATER_FAST_HOTWATER,
    HP_HOT_WATER_TEMPERATURE_TARGET,
    HP_WATER_POWER,
    HP_QUIET_MODE,
)
HP_SPECIAL_PARAMS = (HP_HOT_WATER_TANK_TEMPERATURE,)

MULTI_SPLIT_PARAMS = tuple(
    param for param in AC_PARAMS if param not in {AC_POWER_LIMIT, AC_POWER_LIMIT_SWITCH}
)
SUBDEVICE_PARAMS = (
    AC_FAN_SPEED,
    AUX_MODE,
    AC_POWER,
    AC_SCREEN_DISPLAY,
    AC_SWING_HORIZONTAL,
    AC_SWING_VERTICAL,
    AC_TEMPERATURE_AMBIENT,
    AC_TEMPERATURE_TARGET,
    AC_TEMPERATURE_UNIT,
    AC_TEMPERATURE_DECIMAL,
    AC_TEMPERATURE_CONVERSION,
)

AC_WRITABLE_PARAMS = (
    AC_AUXILIARY_HEAT,
    AC_CHILD_LOCK,
    AC_CLEAN,
    AC_COMFORTABLE_WIND,
    AC_FAN_SPEED,
    AC_HEALTH,
    AC_INDOOR_FUNC4,
    AC_MILDEW_PROOF,
    AC_POWER,
    AC_POWER_LIMIT,
    AC_POWER_LIMIT_SWITCH,
    AC_SCREEN_DISPLAY,
    AC_SLEEP,
    AC_SLEEP_DIY,
    AC_SWING_HORIZONTAL,
    AC_SWING_VERTICAL,
    AC_TEMPERATURE_CONVERSION,
    AC_TEMPERATURE_DECIMAL,
    AC_TEMPERATURE_TARGET,
    AC_TEMPERATURE_UNIT,
    AUX_ECOMODE,
    AUX_MODE,
)
HP_WRITABLE_PARAMS = (
    HP_ECO_FRAME,
    HP_MUTE_FRAME,
    AUX_ECOMODE,
    AUX_MODE,
    HP_HEATER_AUTO_WATER_TEMP,
    HP_HEATER_POWER,
    HP_HEATER_TEMPERATURE_TARGET,
    HP_HOT_WATER_TEMPERATURE_TARGET,
    HP_QUIET_MODE,
    HP_WATER_FAST_HOTWATER,
    HP_WATER_POWER,
)

DM_PARAMS = (
    DM_POWER,
    DM_MODE,
    DM_FAN_SPEED,
    DM_HUMIDITY_TARGET,
    DM_HUMIDITY_AMBIENT,
    DM_CHILD_LOCK,
    DM_WATER_PUMP,
    DM_HEALTH,
    DM_FILTER,
    DM_ERROR_CODE,
)
DM_SPECIAL_PARAMS = (DM_STATUS, DM_SUPPORT, DM_ERROR_CODE)
DM_WRITABLE_PARAMS = (
    DM_POWER,
    DM_MODE,
    DM_FAN_SPEED,
    DM_HUMIDITY_TARGET,
    DM_CHILD_LOCK,
    DM_WATER_PUMP,
    DM_HEALTH,
    DM_FILTER,
)
# The modes and fan speeds AC Freedom offers, in its order. `support_func`
# narrows them per unit.
DM_MODES = (DM_MODE_MANUAL, DM_MODE_CONTINUOUS, DM_MODE_DRYING)
DM_FAN_SPEEDS = (DM_FAN_LOW, DM_FAN_MEDIUM, DM_FAN_HIGH)
# Bits of `support_func` byte 2.
DM_SUPPORT_FUNCTION_BITS = {DM_CHILD_LOCK: 0, DM_WATER_PUMP: 1, DM_HEALTH: 2}

STANDARD_AC_MODES = (0, 1, 2, 3, 4)
NO_AUTO_AC_MODES = (0, 1, 2, 3)
STANDARD_FAN_SPEEDS = (0, 1, 2, 3, 4, 5)
EXTENDED_FAN_SPEEDS = (0, 1, 6, 2, 7, 3, 4, 5)
VRV_FAN_SPEEDS = (1, 2, 3)

V3_HEAT_PUMP_QUERIES = (
    ("ver",),
    ("ver", "key_states", "common_states"),
    ("ver", "hp_auto_wtemp", "water_tank_dif", "eco"),
    ("ver", "mute"),
)


class DeviceType(StrEnum):
    """Device families exposed by the public AUX client contract."""

    AIR_CONDITIONER = "ac"
    DEHUMIDIFIER = "dehumidifier"
    HEAT_PUMP = "heat_pump"
    UNKNOWN = "unknown"


@dataclass(frozen=True, slots=True)
class PlannedWrite:
    """One cloud write of a planned command."""

    values: dict[str, Any]
    # A failed best-effort write does not stop the writes after it.
    best_effort: bool = False


@dataclass(frozen=True, slots=True)
class ProductProfile:
    """Capabilities and quirks for an AUX product family."""

    product_ids: tuple[str, ...]
    model_name: str
    params: tuple[str, ...]
    special_params: tuple[str, ...] = ()
    device_type: DeviceType = DeviceType.UNKNOWN
    writable_params: tuple[str, ...] = ()
    hvac_modes: tuple[int, ...] = ()
    fan_speeds: tuple[int, ...] = ()
    horizontal_swing: bool = False
    vertical_swing: bool = False
    half_degree_via_flag: bool = False
    function_frames: bool = False

    def initial_param_queries(self, _device: AuxDevice) -> list[list[str]]:
        """Return HTTP parameter query batches used during device bootstrap."""
        if self.device_type is DeviceType.UNKNOWN:
            return []
        if self.device_type is DeviceType.HEAT_PUMP and is_v3_heat_pump(_device):
            return [list(query) for query in V3_HEAT_PUMP_QUERIES]
        # AC Freedom reads each special parameter in its own GET.
        special_queries = [[param] for param in self.special_params]
        if self.device_type is DeviceType.DEHUMIDIFIER:
            return special_queries
        return [[], *special_queries]

    def followup_param_queries(self, params: Mapping[str, Any]) -> list[list[str]]:
        """Return queries that depend on capabilities read during bootstrap."""
        if self.function_frames and supports_anti_freeze(params):
            return [[AC_INDOOR_FUNC4]]
        # Only heat pumps with the newer protocol answer with key_states.
        if self.device_type is DeviceType.HEAT_PUMP and HP_KEY_STATES in params:
            version = params.get("ver")
            pump = (
                [HP_ENERGY_WATER_PUMP]
                if isinstance(version, int) and version >= 4
                else []
            )
            return [[*HP_STATISTICS_PARAMS, *pump, HP_SUB_MACHINE, "ver"]]
        return []

    def read_param(self, params: Mapping[str, Any], param: str) -> Any:
        """Return a control's value, decoding it when the unit reports a frame."""
        if self.device_type is DeviceType.HEAT_PUMP:
            framed = _read_heat_pump_frame(params, param)
            if framed is not None:
                return framed
        return params.get(param)

    def plan_commands(
        self, device: AuxDevice, values: Mapping[str, Any]
    ) -> list[PlannedWrite]:
        """Expand one requested change into the writes AC Freedom sends for it.

        Raises CommandRefusedError when the device's state does not allow it.
        """
        if self.function_frames:
            return _plan_anti_freeze_commands(device, values)
        if self.device_type is DeviceType.DEHUMIDIFIER:
            return _plan_dehumidifier_commands(device, values)
        if self.device_type is DeviceType.HEAT_PUMP:
            return _plan_heat_pump_commands(device, values)
        return [PlannedWrite(dict(values))]

    def prepare_query(
        self, _device: AuxDevice, params: list[str]
    ) -> tuple[list[str], list[Any] | None]:
        """Apply product-specific adjustments to a parameter GET."""
        if self.device_type is DeviceType.DEHUMIDIFIER and params:
            return [*params, DM_MODEL], [
                *([{"idx": 1, "val": 0}] for _ in params),
                [{"idx": 1, "val": DM_MODEL_VALUE}],
            ]
        if HP_SUB_MACHINE in params:
            return list(params), [
                [{"idx": 1, "val": HP_MAIN_MACHINE if param == HP_SUB_MACHINE else ""}]
                for param in params
            ]
        return list(params), None

    def prepare_command(
        self,
        _device: AuxDevice,
        params: list[str],
        vals: list[Any],
    ) -> tuple[list[str], list[Any]]:
        """Apply product-specific command adjustments before transport serialization."""
        prepared_params = list(params)
        prepared_vals = list(vals)
        if self.device_type is DeviceType.HEAT_PUMP:
            version = get_protocol_version(_device)
            if version is not None and "ver" not in prepared_params:
                prepared_params.append("ver")
                prepared_vals.append([{"idx": 1, "val": version}])
        if (
            AC_INDOOR_FUNC4 in prepared_params
            and AC_INDOOR_FUNC_FRAME not in prepared_params
        ):
            prepared_params.append(AC_INDOOR_FUNC_FRAME)
            prepared_vals.append([{"idx": 1, "val": AC_INDOOR_FUNC_FRAME_SYNC}])
        if (
            self.device_type is DeviceType.DEHUMIDIFIER
            and DM_MODEL not in prepared_params
        ):
            prepared_params.append(DM_MODEL)
            prepared_vals.append([{"idx": 1, "val": DM_MODEL_VALUE}])
        return prepared_params, prepared_vals

    def fallback_param_queries(self, _device: AuxDevice) -> list[list[str]]:
        """Return alternate bootstrap queries after an unsupported primary GET."""
        if self.device_type is DeviceType.HEAT_PUMP and not is_v3_heat_pump(_device):
            return [list(query) for query in V3_HEAT_PUMP_QUERIES]
        return []

    def invalid_command_parameter(self, values: Mapping[str, Any]) -> str | None:
        """Return the first command parameter or value this profile rejects."""
        for param in values:
            if param not in self.writable_params:
                return param
        # AC Freedom always sends an indoor-function frame on its own.
        if AC_INDOOR_FUNC4 in values and len(values) > 1:
            return AC_INDOOR_FUNC4
        if self.device_type is DeviceType.AIR_CONDITIONER:
            return _invalid_ac_command_parameter(self, values)
        if self.device_type is DeviceType.DEHUMIDIFIER:
            return _invalid_dehumidifier_command_parameter(self, values)
        return None

    def capabilities_known(self, device: Mapping[str, Any]) -> bool:
        """Return whether a unit has answered which optional controls it has."""
        if self.device_type is not DeviceType.DEHUMIDIFIER:
            return True
        return (
            DM_SUPPORT in device.get("params", {})
            or device.get(AUX_SUPPORT_UNREPORTED) is True
        )

    def support_unreported(
        self, params: Mapping[str, Any], failed_params: Collection[str]
    ) -> bool:
        """Return whether a completed scan shows the unit reports no support bitmap."""
        return (
            self.device_type is DeviceType.DEHUMIDIFIER
            and DM_SUPPORT not in params
            and DM_SUPPORT not in failed_params
        )

    def supports_param(self, device: Mapping[str, Any], param: str) -> bool:
        """Return whether a unit reports support for an optional parameter."""
        if (
            self.device_type is not DeviceType.DEHUMIDIFIER
            or param not in DM_SUPPORT_FUNCTION_BITS
        ):
            return True
        functions = dehumidifier_supported_functions(device)
        return functions is None or param in functions


def _ac_profile(
    product_ids: tuple[str, ...],
    *,
    model_name: str = "AUX Air Conditioner",
    params: tuple[str, ...] = AC_PARAMS,
    hvac_modes: tuple[int, ...] = STANDARD_AC_MODES,
    fan_speeds: tuple[int, ...] = STANDARD_FAN_SPEEDS,
    horizontal_swing: bool = True,
    vertical_swing: bool = True,
    half_degree_via_flag: bool = False,
    function_frames: bool = False,
) -> ProductProfile:
    """Build an AC profile from shared capabilities and explicit deviations."""
    if function_frames:
        params = (*params, AC_INDOOR_FUNC4)
    return ProductProfile(
        product_ids=product_ids,
        model_name=model_name,
        params=params,
        special_params=(
            FUNCTION_FRAME_AC_SPECIAL_PARAMS if function_frames else AC_SPECIAL_PARAMS
        ),
        device_type=DeviceType.AIR_CONDITIONER,
        writable_params=tuple(param for param in AC_WRITABLE_PARAMS if param in params),
        hvac_modes=hvac_modes,
        fan_speeds=fan_speeds,
        horizontal_swing=horizontal_swing,
        vertical_swing=vertical_swing,
        half_degree_via_flag=half_degree_via_flag,
        function_frames=function_frames,
    )


def _split_function_frame_ids(
    product_ids: tuple[str, ...],
) -> tuple[tuple[str, ...], tuple[str, ...]]:
    """Split product IDs into plain and function-frame capable groups."""
    return (
        tuple(pid for pid in product_ids if pid not in FUNCTION_FRAME_AC_PRODUCT_IDS),
        tuple(pid for pid in product_ids if pid in FUNCTION_FRAME_AC_PRODUCT_IDS),
    )


_STANDARD_PLAIN_IDS, _STANDARD_FUNCTION_IDS = _split_function_frame_ids(
    STANDARD_AC_PRODUCT_IDS
)
_EXTENDED_FAN_PLAIN_IDS, _EXTENDED_FAN_FUNCTION_IDS = _split_function_frame_ids(
    EXTENDED_FAN_AC_PRODUCT_IDS
)

STANDARD_AC_PROFILE = _ac_profile(_STANDARD_PLAIN_IDS)
STANDARD_FUNCTION_AC_PROFILE = _ac_profile(
    _STANDARD_FUNCTION_IDS,
    function_frames=True,
)
TEMPDEC_AC_PROFILE = _ac_profile(
    TEMPDEC_AC_PRODUCT_IDS,
    half_degree_via_flag=True,
)
EXTENDED_FAN_AC_PROFILE = _ac_profile(
    _EXTENDED_FAN_PLAIN_IDS,
    hvac_modes=NO_AUTO_AC_MODES,
    fan_speeds=EXTENDED_FAN_SPEEDS,
)
EXTENDED_FAN_FUNCTION_AC_PROFILE = _ac_profile(
    _EXTENDED_FAN_FUNCTION_IDS,
    hvac_modes=NO_AUTO_AC_MODES,
    fan_speeds=EXTENDED_FAN_SPEEDS,
    function_frames=True,
)
VRV_AC_PROFILE = _ac_profile(
    VRV_AC_PRODUCT_IDS,
    model_name="AUX VRV Air Conditioner",
    fan_speeds=VRV_FAN_SPEEDS,
    horizontal_swing=False,
)
MULTI_SPLIT_AC_PROFILE = _ac_profile(
    MULTI_SPLIT_AC_PRODUCT_IDS,
    model_name="AUX Multi-split Air Conditioner",
    params=MULTI_SPLIT_PARAMS,
    hvac_modes=NO_AUTO_AC_MODES,
    fan_speeds=EXTENDED_FAN_SPEEDS,
    half_degree_via_flag=True,
)
SUBDEVICE_AC_PROFILE = _ac_profile(
    SUBDEVICE_AC_PRODUCT_IDS,
    model_name="AUX Air Conditioner Sub-device",
    params=SUBDEVICE_PARAMS,
    hvac_modes=NO_AUTO_AC_MODES,
    fan_speeds=EXTENDED_FAN_SPEEDS,
    half_degree_via_flag=True,
)
HEAT_PUMP_PROFILE = ProductProfile(
    product_ids=HEAT_PUMP_PRODUCT_IDS,
    model_name="AUX Heat Pump",
    params=HP_PARAMS,
    special_params=HP_SPECIAL_PARAMS,
    device_type=DeviceType.HEAT_PUMP,
    writable_params=HP_WRITABLE_PARAMS,
)
DEHUMIDIFIER_PROFILE = ProductProfile(
    product_ids=DEHUMIDIFIER_PRODUCT_IDS,
    model_name="AUX Dehumidifier",
    params=DM_PARAMS,
    special_params=DM_SPECIAL_PARAMS,
    device_type=DeviceType.DEHUMIDIFIER,
    writable_params=DM_WRITABLE_PARAMS,
    hvac_modes=DM_MODES,
    fan_speeds=DM_FAN_SPEEDS,
)
DEFAULT_PROFILE = ProductProfile(
    product_ids=(),
    model_name="Unknown",
    params=(),
)

PRODUCT_PROFILES = (
    STANDARD_AC_PROFILE,
    STANDARD_FUNCTION_AC_PROFILE,
    TEMPDEC_AC_PROFILE,
    EXTENDED_FAN_AC_PROFILE,
    EXTENDED_FAN_FUNCTION_AC_PROFILE,
    VRV_AC_PROFILE,
    MULTI_SPLIT_AC_PROFILE,
    SUBDEVICE_AC_PROFILE,
    HEAT_PUMP_PROFILE,
    DEHUMIDIFIER_PROFILE,
)
PROFILE_BY_PRODUCT_ID = {
    product_id: profile
    for profile in PRODUCT_PROFILES
    for product_id in profile.product_ids
}


def get_product_profile(product_id: str | None) -> ProductProfile:
    """Return the product profile for a product ID."""
    if product_id is None:
        return DEFAULT_PROFILE
    return PROFILE_BY_PRODUCT_ID.get(product_id, DEFAULT_PROFILE)


def get_device_profile(device: Mapping[str, Any]) -> ProductProfile:
    """Return the profile attached by the client, with a safe lookup fallback."""
    profile = device.get("profile")
    if isinstance(profile, ProductProfile):
        return profile
    product_id = device.get("productId")
    return get_product_profile(product_id if isinstance(product_id, str) else None)


def _invalid_ac_command_parameter(
    profile: ProductProfile, values: Mapping[str, Any]
) -> str | None:
    """Return the first invalid AC-specific command value."""
    mode = values.get(AUX_MODE)
    if mode is not None and mode not in profile.hvac_modes:
        return AUX_MODE
    fan_speed = values.get(AC_FAN_SPEED)
    if fan_speed is not None and fan_speed not in profile.fan_speeds:
        return AC_FAN_SPEED
    if AC_SWING_HORIZONTAL in values and not profile.horizontal_swing:
        return AC_SWING_HORIZONTAL
    if AC_SWING_VERTICAL in values and not profile.vertical_swing:
        return AC_SWING_VERTICAL
    return None


def _invalid_dehumidifier_command_parameter(
    profile: ProductProfile, values: Mapping[str, Any]
) -> str | None:
    """Return the first invalid dehumidifier command value."""
    mode = values.get(DM_MODE)
    if mode is not None and mode not in profile.hvac_modes:
        return DM_MODE
    fan_speed = values.get(DM_FAN_SPEED)
    if fan_speed is not None and fan_speed not in profile.fan_speeds:
        return DM_FAN_SPEED
    humidity = values.get(DM_HUMIDITY_TARGET)
    if humidity is not None and (
        not isinstance(humidity, int)
        or not DM_HUMIDITY_MIN <= humidity <= DM_HUMIDITY_MAX
    ):
        return DM_HUMIDITY_TARGET
    return None


def _hex_bytes(value: object) -> bytes | None:
    """Decode an AUX hex byte string, or return None when it is malformed."""
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        return bytes.fromhex(value.strip())
    except ValueError:
        return None


def decode_dehumidifier_status(status_data: object) -> dict[str, int] | None:
    """Expand the dehumidifier `status_data` blob into plain parameters."""
    raw = _hex_bytes(status_data)
    if raw is None or len(raw) < 7:
        return None
    return {
        DM_POWER: raw[0] & 1,
        DM_MODE: raw[1] & 7,
        DM_FAN_SPEED: raw[2] & 7,
        DM_HUMIDITY_TARGET: raw[3],
        DM_CHILD_LOCK: raw[4] & 1,
        DM_WATER_PUMP: raw[4] >> 1 & 1,
        DM_HEALTH: raw[4] >> 2 & 1,
        DM_HUMIDITY_AMBIENT: raw[5],
        # Bit 7: the filter needs cleaning. Bits 0-6: filter runtime percent.
        DM_FILTER: (raw[4] >> 3 & 1) << 7 | raw[6] & DM_FILTER_RUNTIME_MASK,
    }


def expand_packed_params(
    device: Mapping[str, Any], params: Mapping[str, Any]
) -> dict[str, Any]:
    """Return params with a dehumidifier status blob replaced by its fields."""
    expanded = dict(params)
    if (
        DM_STATUS in expanded
        and get_device_profile(device).device_type is DeviceType.DEHUMIDIFIER
    ):
        decoded = decode_dehumidifier_status(expanded.pop(DM_STATUS))
        if decoded is not None:
            expanded.update(decoded)
    return expanded


def _dehumidifier_support_bits(
    device: Mapping[str, Any], index: int, bits: Mapping[Any, int]
) -> set[Any] | None:
    """Return the entries whose bit is set in one `support_func` byte."""
    raw = _hex_bytes(device.get("params", {}).get(DM_SUPPORT))
    if raw is None or len(raw) <= index:
        return None
    return {key for key, bit in bits.items() if raw[index] >> bit & 1}


def dehumidifier_modes(device: Mapping[str, Any]) -> tuple[int, ...]:
    """Return the dehumidifier modes this unit supports, in AC Freedom order."""
    profile = get_device_profile(device)
    supported = _dehumidifier_support_bits(
        device, 0, {mode: mode for mode in profile.hvac_modes}
    )
    return tuple(
        mode for mode in profile.hvac_modes if supported is None or mode in supported
    )


def dehumidifier_fan_speeds(device: Mapping[str, Any]) -> tuple[int, ...]:
    """Return the dehumidifier fan speeds this unit supports."""
    profile = get_device_profile(device)
    supported = _dehumidifier_support_bits(
        device, 1, {speed: speed for speed in profile.fan_speeds}
    )
    return tuple(
        speed for speed in profile.fan_speeds if supported is None or speed in supported
    )


def dehumidifier_supported_functions(device: Mapping[str, Any]) -> set[str] | None:
    """Return the optional switches a unit supports, or None when unknown."""
    return _dehumidifier_support_bits(device, 2, DM_SUPPORT_FUNCTION_BITS)


def dehumidifier_protection_active(
    params: Mapping[str, Any], error_code: int
) -> bool | None:
    """Return whether `dm_errcode` reports a protection condition."""
    value = params.get(DM_ERROR_CODE)
    if value is None:
        return None
    raw = _hex_bytes(value)
    if raw is None:
        # An empty or zero code means no fault.
        return False
    # Byte 0 is a header; AC Freedom checks the codes that follow it.
    return error_code in raw[1:]


def _dehumidifier_refusal(params: Mapping[str, Any], param: str) -> str | None:
    """Return why AC Freedom greys out one dehumidifier control, if it does."""
    mode = params.get(DM_MODE)
    if param not in (DM_POWER, DM_CHILD_LOCK, DM_WATER_PUMP) and (
        dehumidifier_protection_active(params, DM_ERROR_FLOOD_PROTECTION)
    ):
        return "dehumidifier_flood_protection"
    if param not in (DM_POWER, DM_CHILD_LOCK) and dehumidifier_protection_active(
        params, DM_ERROR_REFRIGERANT_PROTECTION
    ):
        return "dehumidifier_refrigerant_protection"
    if param == DM_FAN_SPEED and mode in DM_FIXED_FAN_MODES:
        return "dehumidifier_fan_speed_fixed"
    if param == DM_HUMIDITY_TARGET and mode in DM_FIXED_HUMIDITY_MODES:
        return "dehumidifier_humidity_fixed"
    if param in (DM_MODE, DM_FAN_SPEED) and params.get(DM_POWER) == 0:
        return "dehumidifier_off"
    if param != DM_CHILD_LOCK and params.get(DM_CHILD_LOCK) == 1:
        return "dehumidifier_child_lock"
    return None


def _plan_dehumidifier_commands(
    device: AuxDevice, values: Mapping[str, Any]
) -> list[PlannedWrite]:
    """Apply AC Freedom's dehumidifier rules to one requested change."""
    params = device.get("params", {})
    for param in values:
        if refusal := _dehumidifier_refusal(params, param):
            raise CommandRefusedError(refusal)
    command = dict(values)
    if (
        command.get(DM_MODE) == DM_MODE_DRYING
        and params.get(DM_FAN_SPEED) != DM_FAN_HIGH
    ):
        # Drying runs at high fan speed. AC Freedom sends the speed as the hex
        # string "05" here; the integer matches its fan-speed command.
        command[DM_FAN_SPEED] = DM_FAN_HIGH
    return [PlannedWrite(command)]


def _heat_pump_frame(params: Mapping[str, Any], param: str) -> bytes | None:
    """Return the frame carrying a control on units that use one.

    Units answering with key_states use frames; a plain value there is only left
    over from a command sent before the frame was known.
    """
    frame = HP_CONTROL_FRAMES.get(param)
    if frame is None or (params.get(param) is not None and HP_KEY_STATES not in params):
        return None
    raw = _hex_bytes(params.get(frame))
    return raw if raw is not None and len(raw) > 1 else None


def _read_heat_pump_frame(params: Mapping[str, Any], param: str) -> int | None:
    """Decode a framed control into the plain value older heat pumps report."""
    raw = _heat_pump_frame(params, param)
    if raw is None:
        return None
    if not raw[0]:
        return 0
    return max(raw[1], 1) if param == HP_QUIET_MODE else 1


def _plan_heat_pump_commands(
    device: AuxDevice, values: Mapping[str, Any]
) -> list[PlannedWrite]:
    """Write controls through their frame on units that report one."""
    params = device.get("params", {})
    command: dict[str, Any] = {}
    for param, value in values.items():
        raw = _heat_pump_frame(params, param)
        if raw is None:
            command[param] = value
            continue
        level = value if param == HP_QUIET_MODE and value else raw[1]
        command[HP_CONTROL_FRAMES[param]] = bytes(
            [int(bool(value)), level, *raw[2:]]
        ).hex()
    return [PlannedWrite(command)]


def heat_pump_energy(params: Mapping[str, Any], counter: str) -> int | None:
    """Return a lifetime electricity counter in kWh."""
    value = params.get(counter)
    raw = _hex_bytes(value)
    if raw is not None:
        return int.from_bytes(raw[:4], "little") if len(raw) >= 4 else None
    # The cloud also pushes the counters it has already decoded.
    for number in (value, params.get(f"{counter}_num")):
        if isinstance(number, int) and not isinstance(number, bool):
            return number
    return None


def heat_pump_performance(params: Mapping[str, Any], index: int) -> float | None:
    """Return one of the live output, input and efficiency values."""
    raw = _hex_bytes(params.get(HP_PERFORMANCE))
    if raw is None or len(raw) < index * 2 + 2:
        return None
    return int.from_bytes(raw[index * 2 : index * 2 + 2], "little") / 100


def heat_pump_error_code(params: Mapping[str, Any]) -> str | None:
    """Return the two-character fault code; 00 means no fault."""
    raw = _hex_bytes(params.get(HP_ERROR_CODE))
    if raw is None or len(raw) < 3:
        return None
    code = raw[1:3].decode("ascii", "replace")
    return code if code.isalnum() and code.isascii() else None


def encode_ac_temperature_command(
    device: AuxDevice, temperature_c: float
) -> dict[str, int]:
    """Encode a logical Celsius target using the AC Freedom wire format."""
    profile = get_device_profile(device)
    current_params = device.get("params", {})
    if current_params.get(AC_TEMPERATURE_UNIT) == 2:
        # AC Freedom truncates the Celsius conversion of Fahrenheit targets.
        target_x10 = int(temperature_c * 10)
        base = (target_x10 // 10) * 10
        return {
            AC_TEMPERATURE_TARGET: base,
            AC_TEMPERATURE_UNIT: 2,
            AC_TEMPERATURE_DECIMAL: 0,
            AC_TEMPERATURE_CONVERSION: target_x10 - base,
        }

    target_x10 = round(temperature_c * 10)
    if profile.half_degree_via_flag:
        base = (target_x10 // 10) * 10
        return {
            AC_TEMPERATURE_TARGET: base,
            AC_TEMPERATURE_DECIMAL: int(target_x10 - base >= 5),
        }

    return {AC_TEMPERATURE_TARGET: target_x10}


def supports_anti_freeze(params: Mapping[str, Any]) -> bool:
    """Return whether the function-support bitmap advertises 8°C heating."""
    support = _hex_bytes(params.get(AC_SUPPORT_FUNC))
    return support is not None and len(support) > 4 and bool(support[4] >> 2 & 1)


def anti_freeze_state(params: Mapping[str, Any]) -> int | None:
    """Return the 8°C heating field from the indoor-function frame."""
    frame = _hex_bytes(params.get(AC_INDOOR_FUNC4))
    return frame[0] >> 4 & 3 if frame else None


def is_anti_freeze_active(params: Mapping[str, Any]) -> bool:
    """Return whether 8°C heating is currently running."""
    return anti_freeze_state(params) == AC_ANTI_FREEZE_ON


def encode_anti_freeze_command(
    params: Mapping[str, Any], enabled: bool
) -> dict[str, str] | None:
    """Rewrite the 8°C heating bits of the current indoor-function frame."""
    current = params.get(AC_INDOOR_FUNC4)
    frame = _hex_bytes(current)
    if not frame or not isinstance(current, str):
        return None
    state = AC_ANTI_FREEZE_ON if enabled else AC_ANTI_FREEZE_OFF
    first = (frame[0] & 0b11001111) | (state << 4)
    return {AC_INDOOR_FUNC4: f"{first:02x}{current.strip()[2:]}"}


class CommandRefusedError(Exception):
    """A command the device's current state does not allow."""

    def __init__(self, translation_key: str) -> None:
        """Initialize the refusal with the translation key that explains it."""
        super().__init__(translation_key)
        self.translation_key = translation_key


# AC Freedom rejects these controls while 8°C heating holds the unit.
ANTI_FREEZE_LOCKED_PARAMS = (
    AC_AUXILIARY_HEAT,
    AC_FAN_SPEED,
    AC_POWER_LIMIT,
    AC_POWER_LIMIT_SWITCH,
    AC_TEMPERATURE_TARGET,
)
# AC Freedom resets these after 8°C heating starts.
ANTI_FREEZE_START_PARAMS = {AC_FAN_SPEED: AC_FAN_AUTO, AC_SLEEP: 0, AC_SLEEP_DIY: 1}


def _ends_anti_freeze(values: Mapping[str, Any]) -> bool:
    """Return whether a command makes AC Freedom leave 8°C heating first."""
    mode = values.get(AUX_MODE)
    return (
        values.get(AC_POWER) == 0
        or (mode is not None and mode != AC_MODE_HEATING)
        or values.get(AC_SLEEP) == 1
    )


def _plan_anti_freeze_commands(
    device: AuxDevice, values: Mapping[str, Any]
) -> list[PlannedWrite]:
    """Apply AC Freedom's 8°C heating rules to one requested change."""
    params = device.get("params", {})
    # Without reported support there is no switch to leave 8°C heating with.
    active = supports_anti_freeze(params) and is_anti_freeze_active(params)
    if AC_INDOOR_FUNC4 in values:
        if active or not is_anti_freeze_active(values):
            return [PlannedWrite(dict(values))]
        if params.get(AC_POWER) != 1 or params.get(AUX_MODE) != AC_MODE_HEATING:
            raise CommandRefusedError("anti_freeze_requires_heat")
        if params.get(AC_POWER_LIMIT_SWITCH) == 1:
            raise CommandRefusedError("anti_freeze_power_limit")
        return [
            PlannedWrite(dict(values)),
            PlannedWrite(dict(ANTI_FREEZE_START_PARAMS)),
        ]
    if not active:
        return [PlannedWrite(dict(values))]
    if _ends_anti_freeze(values) and (
        leave := encode_anti_freeze_command(params, False)
    ):
        restore = (
            {}
            if AC_TEMPERATURE_TARGET in values
            else encode_ac_temperature_command(
                device, AC_ANTI_FREEZE_EXIT_TEMPERATURE_C
            )
        )
        # Turning the unit off must not depend on the frame being accepted.
        return [
            PlannedWrite(dict(leave), best_effort=True),
            PlannedWrite({**restore, **values}),
        ]
    if any(param in values for param in ANTI_FREEZE_LOCKED_PARAMS):
        raise CommandRefusedError("anti_freeze_active")
    return [PlannedWrite(dict(values))]


def is_v3_heat_pump(device: Mapping[str, Any]) -> bool:
    """Determine if a device is a v3 or later heat pump based on its metadata."""
    version = get_protocol_version(device)
    return bool(
        version is not None
        and version >= 3
        and device.get("productId") in HEAT_PUMP_PRODUCT_IDS
    )


def decode_v3_hp_tank_temp_from_key_states(key_states_hex: str) -> int | None:
    """Decode v3 heat-pump tank temperature from key_states into x10 Celsius."""
    if not key_states_hex or not isinstance(key_states_hex, str):
        return None

    try:
        raw = bytes.fromhex(key_states_hex)
        if len(raw) < 3:
            return None

        temp_c = raw[2] - 32
        if temp_c < -20 or temp_c > 120:
            return None

        return int(temp_c) * 10
    except ValueError:
        return None


def normalize_device_params(device: AuxDevice) -> None:
    """Normalize decoded parameters in-place."""
    params = device.get("params", {})
    profile = get_device_profile(device)
    _normalize_ac_temperature(params, profile.half_degree_via_flag, profile.device_type)
    _normalize_heat_pump_tank_temperature(device, params)
    if DM_STATUS in params:
        expanded = expand_packed_params(device, params)
        params.clear()
        params.update(expanded)


def _normalize_ac_temperature(
    params: dict[str, object], half_degree_via_flag: bool, device_type: DeviceType
) -> None:
    """Normalize product-specific AC target-temperature encodings."""
    target = params.get(AC_TEMPERATURE_TARGET)
    if device_type is DeviceType.AIR_CONDITIONER and isinstance(target, (int, float)):
        base = (int(target) // 10) * 10
        conversion = params.get(AC_TEMPERATURE_CONVERSION)
        if (
            params.get(AC_TEMPERATURE_UNIT) == 2
            and isinstance(conversion, (int, float))
            and 0 <= int(conversion) <= 9
        ):
            params[AC_TEMPERATURE_TARGET] = base + int(conversion)
        elif half_degree_via_flag and params.get(AC_TEMPERATURE_DECIMAL) == 1:
            params[AC_TEMPERATURE_TARGET] = base + 5


def _normalize_heat_pump_tank_temperature(
    device: AuxDevice, params: dict[str, object]
) -> None:
    """Decode the v3 heat-pump tank temperature when available."""
    if not is_v3_heat_pump(device):
        return
    key_states = params.get("key_states")
    decoded = (
        decode_v3_hp_tank_temp_from_key_states(key_states)
        if isinstance(key_states, str)
        else None
    )
    if decoded is not None:
        params[HP_HOT_WATER_TANK_TEMPERATURE] = decoded
