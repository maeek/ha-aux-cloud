"""Set up every device family in a running Home Assistant and use its services."""

import json
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import entity_registry as er

from custom_components.aux_cloud.api.models import InventorySnapshot

from .ha_helpers import MockConfigEntry

AC = "000000000000000000000000c0620000"
HEAT_PUMP = "000000000000000000000000c3aa0000"
DEHUMIDIFIER = "00000000000000000000000082af0000"


def _device(endpoint_id, product_id, params, **metadata):
    return {
        "endpointId": endpoint_id,
        "friendlyName": endpoint_id,
        "productId": product_id,
        "mac": "aa:bb:cc:dd:ee:ff",
        "state": 1,
        "params": params,
        **metadata,
    }


def _devices():
    return [
        _device(
            "bedroom",
            AC,
            {
                "pwr": 1,
                "ac_mode": 1,
                "temp": 220,
                "envtemp": 205,
                "ac_mark": 0,
                "support_func": "0000000004",
                "set_indoor_func4": "10",
            },
        ),
        _device(
            "boiler",
            HEAT_PUMP,
            {
                "ver": 5,
                "ac_pwr": 1,
                "ac_mode": 4,
                "ac_temp": 350,
                "hp_pwr": 1,
                "hp_fast_hotwater": 0,
                "hp_hotwater_temp": 500,
                "eco": "0002010101000200010000010001",
                "mute": "00020101000200",
                "current_total_elec": "d2040000",
                "ability_effi_value": "840320038f0190018701f401",
                "ac_errcode2": "003030",
            },
            extern=json.dumps({"ver": 5}),
        ),
        _device(
            "basement",
            DEHUMIDIFIER,
            {
                "status_data": "0103033C003E25",
                "support_func": "2A2A07",
                "dm_errcode": "0000",
            },
        ),
    ]


@pytest.fixture
async def client(hass):
    """Set up the integration against a fake cloud client."""
    api = MagicMock(user_id="user")
    api.login = AsyncMock()
    api.scan_devices = AsyncMock(
        side_effect=lambda: InventorySnapshot(devices=tuple(_devices()), complete=True)
    )
    api.get_energy_statistics = AsyncMock(return_value=MagicMock(readings=()))
    api.set_device_params = AsyncMock(side_effect=lambda _device, params: params)
    api.update_realtime_devices = AsyncMock()
    api.close = AsyncMock()
    entry = MockConfigEntry(
        domain="aux_cloud",
        version=2,
        minor_version=1,
        data={"email": "user@example.com", "password": "secret", "region": "eu"},
    )
    entry.add_to_hass(hass)
    with (
        patch("custom_components.aux_cloud.DnaClient", return_value=api),
        patch("custom_components.aux_cloud.AuxCloudCoordinator.start_realtime"),
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
        yield api
        assert await hass.config_entries.async_unload(entry.entry_id)
        await hass.async_block_till_done()


def _entity_id(hass, domain, device, key):
    """Return the entity of one device and description key."""
    matches = [
        entry.entity_id
        for entry in er.async_get(hass).entities.values()
        if entry.domain == domain
        and device in entry.unique_id
        and entry.unique_id.endswith(key)
    ]
    assert len(matches) == 1, (domain, device, key, matches)
    return matches[0]


def _state(hass, domain, device, key):
    return hass.states.get(_entity_id(hass, domain, device, key))


async def test_all_families_set_up_without_problems(hass, client, caplog):
    """Home Assistant accepts every entity's classes, units and states."""
    assert _state(hass, "climate", "bedroom", "ac").state == "heat"
    assert _state(hass, "switch", "bedroom", "ac_8_deg").state == "off"

    energy = _state(hass, "sensor", "boiler", "current_total_elec")
    assert energy.state == "1234"
    assert energy.attributes["device_class"] == "energy"
    assert energy.attributes["state_class"] == "total_increasing"
    assert float(_state(hass, "sensor", "boiler", "hp_cop").state) == 3.91
    assert float(_state(hass, "sensor", "boiler", "hp_power_input").state) == 3.99
    assert _state(hass, "sensor", "boiler", "ac_errcode2").state == "00"
    assert _state(hass, "switch", "boiler", "ecomode").state == "off"
    assert _state(hass, "select", "boiler", "qtmode").state == "off"

    dehumidifier = _state(hass, "humidifier", "basement", "dehumidifier")
    assert dehumidifier.state == "on"
    assert dehumidifier.attributes["humidity"] == 60
    assert dehumidifier.attributes["current_humidity"] == 62
    assert dehumidifier.attributes["mode"] == "manual"
    assert _state(hass, "sensor", "basement", "env_humidity").state == "62"
    assert _state(hass, "sensor", "basement", "filer_warn").state == "37"
    assert _state(hass, "binary_sensor", "basement", "flood_protection").state == "off"

    problems = [
        record.getMessage()
        for record in caplog.records
        if record.levelname in ("WARNING", "ERROR")
        and "custom integration aux_cloud which has not" not in record.getMessage()
        and "aux_cloud" in record.getMessage()
    ]
    assert problems == []


async def test_services_reach_the_cloud_in_the_planned_order(hass, client):
    """Service calls run through the command plan and refusals reach the user."""

    async def call(domain, service, device, key, **data):
        await hass.services.async_call(
            domain,
            service,
            {"entity_id": _entity_id(hass, domain, device, key), **data},
            blocking=True,
        )

    def sent():
        commands = [call.args[1] for call in client.set_device_params.await_args_list]
        client.set_device_params.reset_mock()
        return commands

    await call("switch", "turn_on", "bedroom", "ac_8_deg")
    assert sent() == [
        {"set_indoor_func4": "20"},
        {"ac_mark": 0, "ac_slp": 0, "sleepdiy": 1},
    ]
    with pytest.raises(ServiceValidationError):
        await call("climate", "set_temperature", "bedroom", "ac", temperature=24)
    assert sent() == []
    await call("climate", "turn_off", "bedroom", "ac")
    assert sent() == [{"set_indoor_func4": "10"}, {"temp": 250, "pwr": 0}]
    assert _state(hass, "switch", "bedroom", "ac_8_deg").state == "off"

    await call("switch", "turn_on", "boiler", "ecomode")
    assert sent() == [{"eco": "0102010101000200010000010001"}]
    assert _state(hass, "switch", "boiler", "ecomode").state == "on"

    await call("humidifier", "set_mode", "basement", "dehumidifier", mode="drying")
    assert sent() == [{"dm_mode": 5, "dm_mark": 5}]
    with pytest.raises(ServiceValidationError):
        await call(
            "humidifier", "set_humidity", "basement", "dehumidifier", humidity=45
        )
    assert sent() == []
