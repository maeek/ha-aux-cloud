"""Behavior-focused AUX Cloud coordinator tests."""

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from homeassistant.const import CONF_EMAIL, CONF_PASSWORD, CONF_REGION
from homeassistant.exceptions import ConfigEntryAuthFailed, HomeAssistantError
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import update_coordinator

import custom_components.aux_cloud.state as state_module
from custom_components.aux_cloud import FALLBACK_SCAN_INTERVAL, AuxCloudCoordinator
from custom_components.aux_cloud.api.errors import (
    AuxAuthError,
    AuxNetworkError,
    AuxServerError,
)
from custom_components.aux_cloud.api.models import (
    DeviceUpdate,
    EnergyStatistics,
    InventorySnapshot,
)
from custom_components.aux_cloud.const import DOMAIN
from custom_components.aux_cloud.coordinator import TOPOLOGY_SCAN_INTERVAL
from custom_components.aux_cloud.devices import (
    HP_HOT_WATER_TEMPERATURE_TARGET,
)
from custom_components.aux_cloud.dna.codec import extract_websocket_updates
from custom_components.aux_cloud.entity import BaseEntity
from tests.ha_helpers import MockConfigEntry


@pytest.fixture
def mock_aux_cloud_api():
    """Create a minimal API double."""
    api = MagicMock()
    api.is_logged_in.return_value = True
    api.login = AsyncMock()
    api.scan_devices = AsyncMock(
        return_value=InventorySnapshot((_device(),), complete=True)
    )
    api.run_realtime = AsyncMock()
    api.close = AsyncMock()
    api.update_realtime_devices = AsyncMock()
    api.set_device_params = AsyncMock(return_value={"pwr": 1})
    api.get_energy_statistics = AsyncMock(return_value=EnergyStatistics("device1", ()))
    api.user_id = None
    return api


@pytest.fixture
def coordinator(hass, mock_aux_cloud_api):
    """Create a coordinator with canonical account credentials."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={
            CONF_EMAIL: "test@example.com",
            CONF_PASSWORD: "password123",
            CONF_REGION: "eu",
        },
    )
    entry.add_to_hass(hass)
    return AuxCloudCoordinator(hass, mock_aux_cloud_api, config_entry=entry)


def _device(**changes):
    return {
        "endpointId": "device1",
        "friendlyName": "AC Unit 1",
        "productId": "000000000000000000000000c0620000",
        "state": 1,
        "params": {"pwr": 1},
        **changes,
    }


def _seed(coordinator, devices) -> None:
    coordinator._state.reconcile(
        devices,
        complete=True,
        scan_revision=coordinator._state.revision,
    )
    coordinator._publish_devices()


async def test_refresh_isolates_partial_failures_and_auth_errors(
    coordinator, mock_aux_cloud_api
):
    """A usable account result wins; authentication failures still trigger reauth."""
    mock_aux_cloud_api.scan_devices.return_value = InventorySnapshot(
        (_device(),), complete=True
    )
    assert list(await coordinator._async_update_data()) == ["device1"]

    mock_aux_cloud_api.scan_devices.return_value = InventorySnapshot(
        (_device(),), complete=False
    )
    assert (await coordinator._async_update_data())["device1"]["params"] == {"pwr": 1}

    mock_aux_cloud_api.scan_devices.side_effect = AuxAuthError(code=-1006)
    with pytest.raises(ConfigEntryAuthFailed):
        await coordinator._async_update_data()


@pytest.mark.parametrize(
    ("error", "expected"),
    [
        (
            AuxNetworkError,
            getattr(
                update_coordinator,
                "UpdateFailedUnreachable",
                update_coordinator.UpdateFailed,
            ),
        ),
        (AuxServerError, update_coordinator.UpdateFailed),
    ],
)
async def test_refresh_failure_type(coordinator, mock_aux_cloud_api, error, expected):
    """Only connectivity failures use the specialized error when core supports it."""
    cause = error("cloud failure")
    mock_aux_cloud_api.scan_devices.side_effect = cause
    with pytest.raises(expected, match="cloud failure") as raised:
        await coordinator._async_update_data()
    assert type(raised.value) is expected
    assert raised.value.__cause__ is cause


def test_registered_endpoints_are_scoped_to_the_config_entry(coordinator, hass):
    """Inventory reconciliation only considers this entry's AUX devices."""
    registry = dr.async_get(hass)
    other_entry = MockConfigEntry(domain=DOMAIN)
    other_entry.add_to_hass(hass)
    registry.async_get_or_create(
        config_entry_id=coordinator.config_entry.entry_id,
        identifiers={(DOMAIN, "owned"), ("other_domain", "unrelated")},
    )
    registry.async_get_or_create(
        config_entry_id=other_entry.entry_id,
        identifiers={(DOMAIN, "other-account")},
    )

    assert coordinator._registered_endpoint_ids() == {"owned"}


def test_modern_registry_cleanup_avoids_deprecated_apis(coordinator, monkeypatch):
    """Modern devices need no mapping access, config-entry shim or global lookup."""
    registry = MagicMock(spec=["async_remove_device", "async_update_device"])
    devices = [
        SimpleNamespace(
            id="stale",
            config_entry_id=coordinator.config_entry.entry_id,
            identifiers={(DOMAIN, "removed")},
        ),
        SimpleNamespace(
            id="active",
            config_entry_id=coordinator.config_entry.entry_id,
            identifiers={(DOMAIN, "active")},
        ),
        SimpleNamespace(
            id="unrelated",
            config_entry_id=coordinator.config_entry.entry_id,
            identifiers={("other_domain", "removed")},
        ),
    ]
    entries = MagicMock(return_value=devices)
    monkeypatch.setattr(dr, "async_get", lambda _hass: registry)
    monkeypatch.setattr(dr, "async_entries_for_config_entry", entries)

    assert coordinator._registered_endpoint_ids() == {"removed", "active"}
    coordinator._async_remove_stale_devices({"removed"})

    entries.assert_called_with(registry, coordinator.config_entry.entry_id)
    registry.async_remove_device.assert_called_once_with("stale")
    registry.async_update_device.assert_not_called()


def test_stale_registry_cleanup_preserves_other_accounts(coordinator, hass):
    """Removing a cloud device must not remove another entry's registry device."""
    registry = dr.async_get(hass)
    other_entry = MockConfigEntry(domain=DOMAIN)
    other_entry.add_to_hass(hass)
    stale = registry.async_get_or_create(
        config_entry_id=coordinator.config_entry.entry_id,
        identifiers={(DOMAIN, "removed")},
    )
    other = registry.async_get_or_create(
        config_entry_id=other_entry.entry_id,
        identifiers={(DOMAIN, "other-account")},
    )

    coordinator._async_remove_stale_devices({"removed", "other-account"})

    assert registry.async_get(stale.id) is None
    assert registry.async_get(other.id) is not None


def test_legacy_shared_device_cleanup_only_detaches_our_entry(coordinator, monkeypatch):
    """Before HA 2026.8, preserve registry devices shared with other entries."""
    registry = MagicMock(spec=["async_remove_device", "async_update_device"])
    shared = SimpleNamespace(
        id="shared",
        config_entries={coordinator.config_entry.entry_id, "other-entry"},
        identifiers={(DOMAIN, "removed")},
    )
    monkeypatch.setattr(dr, "async_get", lambda _hass: registry)
    monkeypatch.setattr(
        dr, "async_entries_for_config_entry", lambda _registry, _entry_id: [shared]
    )

    coordinator._async_remove_stale_devices({"removed"})

    registry.async_update_device.assert_called_once_with(
        device_id="shared", remove_config_entry_id=coordinator.config_entry.entry_id
    )
    registry.async_remove_device.assert_not_called()


def test_push_updates_merge_and_explicit_offline_clears_state(
    coordinator, mock_aux_cloud_api
):
    """Push data merges normally, while an explicit offline event drops stale params."""
    _seed(coordinator, [_device(params={"pwr": 0, "temp": 245})])
    coordinator._async_unsub_refresh = MagicMock()
    coordinator._handle_websocket_updates((DeviceUpdate("device1", {"pwr": 1}),))
    assert coordinator.get_device_by_endpoint_id("device1")["params"]["pwr"] == 1
    coordinator._async_unsub_refresh.assert_not_called()

    entity = BaseEntity(coordinator, "device1", SimpleNamespace(key="pwr"))
    entity.async_write_ha_state = MagicMock()
    coordinator._handle_websocket_updates(
        (DeviceUpdate("device1", {}, available=False),)
    )
    entity._handle_coordinator_update()

    assert coordinator.get_device_by_endpoint_id("device1")["params"] == {}
    assert entity.available is False


@pytest.mark.parametrize("report", [{"pwr": 0}, {"online": "1"}])
async def test_device_recovers_on_a_healthy_websocket(
    coordinator, mock_aux_cloud_api, hass, request, report
):
    """Live reports restore the device and fetch missing values once per reconnect."""
    _seed(coordinator, [_device()])
    entity = BaseEntity(coordinator, "device1", SimpleNamespace(key="pwr"))
    entity.async_write_ha_state = MagicMock()
    full_snapshot_ready = asyncio.Event()

    async def scan_devices():
        await full_snapshot_ready.wait()
        device = _device(params={"pwr": 0, "envtemp": 245})
        return InventorySnapshot((device,), complete=True)

    mock_aux_cloud_api.scan_devices.side_effect = scan_devices
    request.addfinalizer(
        coordinator.async_add_listener(entity._handle_coordinator_update)
    )

    def push(params):
        coordinator._handle_websocket_updates(
            extract_websocket_updates(
                {
                    "msgtype": "push",
                    "topic": "devpush",
                    "data": {"endpointId": "device1", "data": params},
                }
            )
        )

    push({"online": 0, "pwr": 1})
    assert not entity.available
    coordinator._handle_websocket_updates(
        extract_websocket_updates(
            {
                "msgtype": "subresetk",
                "status": 0,
                "data": {"devList": [{"endpointId": "device1", "data": {"pwr": 1}}]},
            }
        )
    )
    push({"did": "device1", "pid": "product"})
    assert not entity.available
    assert coordinator.data["device1"]["params"] == {}
    push(report)
    push(report)
    assert coordinator.data["device1"]["state"] == 1
    assert entity.available == ("pwr" in report)

    full_snapshot_ready.set()
    await hass.async_block_till_done()
    mock_aux_cloud_api.scan_devices.assert_awaited_once()
    assert entity.available
    assert coordinator.data["device1"]["params"]["envtemp"] == 245


async def test_online_status_retries_empty_snapshot_once(
    coordinator, mock_aux_cloud_api, hass
):
    """An online device with no readings recovers even when status is unchanged."""
    _seed(coordinator, [_device(state=1, params={})])
    scan_started = asyncio.Event()
    finish_scan = asyncio.Event()

    async def scan_devices():
        scan_started.set()
        await finish_scan.wait()
        return InventorySnapshot((_device(),), complete=True)

    mock_aux_cloud_api.scan_devices.side_effect = scan_devices
    online = (DeviceUpdate("device1", {}, available=True),)
    coordinator._handle_websocket_updates(online)
    await asyncio.wait_for(scan_started.wait(), timeout=1)
    coordinator._handle_websocket_updates(online)
    finish_scan.set()
    await hass.async_block_till_done()
    await coordinator.async_shutdown()
    assert coordinator.data["device1"]["params"] == {"pwr": 1}
    mock_aux_cloud_api.scan_devices.assert_awaited_once()


def test_cached_subscription_does_not_replace_ambient_temperature(coordinator):
    """A late subscription acknowledgement cannot replace a fresh reading."""
    _seed(coordinator, [_device(params={"envtemp": 209, "pwr": 1})])
    coordinator._state.apply_updates(
        (
            DeviceUpdate(
                "device1", {"envtemp": 25, "pwr": 0}, available=True, cached=True
            ),
        )
    )
    assert coordinator._state.get("device1")["params"] == {"envtemp": 209, "pwr": 0}
    coordinator._state.apply_updates(
        (DeviceUpdate("device1", {"envtemp": 210}, available=True),)
    )
    assert coordinator._state.get("device1")["params"]["envtemp"] == 210


@pytest.mark.parametrize("cached_online", [{}, {"online": 1}])
@pytest.mark.parametrize("live_params", [{}, {"pwr": 1}])
async def test_cached_subscription_cannot_supply_reconnect_readings(
    coordinator, mock_aux_cloud_api, hass, cached_online, live_params
):
    """A cached ACK may confirm availability but cannot restore stale power."""
    _seed(coordinator, [_device(state=0, params={})])
    started = asyncio.Event()
    finish = asyncio.Event()

    async def scan_devices():
        started.set()
        await finish.wait()
        return InventorySnapshot((_device(),), complete=True)

    mock_aux_cloud_api.scan_devices.side_effect = scan_devices
    coordinator._handle_websocket_updates(
        (DeviceUpdate("device1", live_params, available=True),)
    )
    await asyncio.wait_for(started.wait(), timeout=1)
    coordinator._handle_websocket_updates(
        extract_websocket_updates(
            {
                "msgtype": "subresetk",
                "status": 0,
                "data": {
                    "devList": [
                        {"endpointId": "device1", "data": {"pwr": 0, **cached_online}}
                    ]
                },
            }
        )
    )
    entity = BaseEntity(coordinator, "device1", SimpleNamespace(key="pwr"))
    assert entity.available == bool(live_params)
    assert coordinator.data["device1"]["params"] == live_params
    finish.set()
    await hass.async_block_till_done()
    assert coordinator.data["device1"]["params"] == {"pwr": 1}
    mock_aux_cloud_api.scan_devices.assert_awaited_once()
    await coordinator.async_shutdown()


@pytest.mark.parametrize("final_online", [False, True])
async def test_recovery_follows_order_within_one_frame(
    coordinator, mock_aux_cloud_api, hass, final_online
):
    """Only a device that ends the frame online should trigger a recovery scan."""
    _seed(coordinator, [_device()])
    coordinator._handle_websocket_updates(
        extract_websocket_updates(
            {
                "msgtype": "push",
                "topic": "devpush",
                "data": {
                    "devList": [{"endpointId": "device1", "data": {"online": 0}}],
                    "endpointId": "device1",
                    "data": {"online": 1},
                    "payload": {"data": {"online": int(final_online)}},
                },
            }
        )
    )
    assert coordinator.data["device1"]["params"] == {}
    await hass.async_block_till_done()
    assert coordinator.data["device1"]["state"] == int(final_online)
    assert mock_aux_cloud_api.scan_devices.await_count == int(final_online)
    assert coordinator.data["device1"]["params"] == ({"pwr": 1} if final_online else {})
    await coordinator.async_shutdown()


async def test_unsupported_product_never_requests_snapshot(
    coordinator, mock_aux_cloud_api, hass
):
    """Repeated online reports for an unknown product need no account scans."""
    _seed(coordinator, [_device(productId="unknown", state=0, params={})])
    for _ in range(2):
        coordinator._handle_websocket_updates(
            (DeviceUpdate("device1", {}, available=True),)
        )
        await hass.async_block_till_done()
    assert coordinator.data["device1"]["state"] == 1
    mock_aux_cloud_api.scan_devices.assert_not_awaited()


@pytest.mark.parametrize("reconnected", [False, True])
async def test_disconnect_invalidates_an_in_flight_scan(
    coordinator, mock_aux_cloud_api, hass, reconnected
):
    """A delayed snapshot cannot bring back readings from before a disconnect."""
    _seed(coordinator, [_device()])
    scan_started = asyncio.Event()
    finish_scan = asyncio.Event()
    finish_recovery = asyncio.Event()

    async def scan_devices():
        if scan_started.is_set():
            await finish_recovery.wait()
            return InventorySnapshot(
                (_device(params={"pwr": 0, "envtemp": 245}),), complete=True
            )
        scan_started.set()
        await finish_scan.wait()
        return InventorySnapshot(
            (_device(params={"pwr": 1, "envtemp": 220}),), complete=True
        )

    mock_aux_cloud_api.scan_devices.side_effect = scan_devices
    coordinator._debounced_refresh.cooldown = 0
    scan = asyncio.create_task(coordinator.async_refresh())
    await asyncio.wait_for(scan_started.wait(), timeout=1)
    coordinator._handle_websocket_updates(
        (DeviceUpdate("device1", {}, available=False),)
    )
    if reconnected:
        coordinator._handle_websocket_updates(
            (DeviceUpdate("device1", {"pwr": 0}, available=True),)
        )
    # Keep the scan locked beyond the debounce interval.
    await asyncio.sleep(0.01)
    finish_scan.set()
    await scan
    assert coordinator.data["device1"]["state"] == int(reconnected)
    assert coordinator.data["device1"]["params"] == ({"pwr": 0} if reconnected else {})
    finish_recovery.set()
    await hass.async_block_till_done()
    assert mock_aux_cloud_api.scan_devices.await_count == (2 if reconnected else 1)
    if reconnected:
        assert coordinator.data["device1"]["params"] == {"pwr": 0, "envtemp": 245}
    await coordinator.async_shutdown()


async def test_new_reconnect_can_request_refresh_during_recovery(
    coordinator, mock_aux_cloud_api, hass
):
    """Coalesce duplicate signals, but let a subsequent disconnect start a new recovery."""
    _seed(coordinator, [_device(state=0, params={})])
    started = asyncio.Event()
    finish = asyncio.Event()

    async def scan_devices():
        started.set()
        await finish.wait()
        return InventorySnapshot((_device(),), complete=True)

    mock_aux_cloud_api.scan_devices.side_effect = scan_devices
    coordinator._debounced_refresh.cooldown = 0
    online = (DeviceUpdate("device1", {}, available=True),)
    offline = (DeviceUpdate("device1", {}, available=False),)
    coordinator._handle_websocket_updates(online)
    await asyncio.wait_for(started.wait(), timeout=1)
    coordinator._handle_websocket_updates(online)
    coordinator._handle_websocket_updates(offline)
    coordinator._handle_websocket_updates(online)
    finish.set()
    await hass.async_block_till_done()
    assert mock_aux_cloud_api.scan_devices.await_count == 2
    assert coordinator.data["device1"]["params"] == {"pwr": 1}
    await coordinator.async_shutdown()


async def test_realtime_client_health_controls_fallback_polling(
    coordinator, mock_aux_cloud_api
):
    """The coordinator maps client relay health onto its polling interval."""
    ready = asyncio.Event()

    async def run_realtime(*_args, **kwargs):
        kwargs["connection_listener"](True)
        ready.set()
        await asyncio.Event().wait()

    mock_aux_cloud_api.run_realtime.side_effect = run_realtime
    coordinator.async_request_refresh = AsyncMock()
    coordinator.start_realtime()
    task = coordinator._websocket_task
    coordinator.start_realtime()
    await asyncio.wait_for(ready.wait(), timeout=1)

    assert coordinator._websocket_task is task
    mock_aux_cloud_api.run_realtime.assert_awaited_once()
    assert coordinator.update_interval == TOPOLOGY_SCAN_INTERVAL
    assert coordinator.websocket_degraded is False

    coordinator._set_websocket_connected(False)
    await asyncio.sleep(0)
    assert coordinator.update_interval == FALLBACK_SCAN_INTERVAL
    await coordinator.async_close()
    assert coordinator._websocket_task is None
    mock_aux_cloud_api.close.assert_awaited_once()


async def test_command_transactions_rollback_without_overwriting_newer_push(
    coordinator, mock_aux_cloud_api
):
    """Stale ACKs do not flicker; failures roll back and pushes remain authoritative."""
    target = HP_HOT_WATER_TEMPERATURE_TARGET
    _seed(coordinator, [_device(params={target: 410})])
    entity = BaseEntity(coordinator, "device1", SimpleNamespace(key=target))
    entity.async_write_ha_state = MagicMock()

    mock_aux_cloud_api.set_device_params.side_effect = None
    mock_aux_cloud_api.set_device_params.return_value = {target: 410}
    await entity._set_device_params({target: 420})
    assert coordinator.get_device_by_endpoint_id("device1")["params"] == {target: 420}

    mock_aux_cloud_api.set_device_params.side_effect = AuxServerError("failed")
    with pytest.raises(HomeAssistantError):
        await entity._set_device_params({target: 430, "new": 1})
    assert coordinator.get_device_by_endpoint_id("device1")["params"] == {target: 420}

    coordinator._handle_websocket_updates((DeviceUpdate("device1", {target: 440}),))
    coordinator._handle_websocket_updates((DeviceUpdate("device1", {target: 420}),))
    assert coordinator.get_device_by_endpoint_id("device1")["params"] == {target: 420}

    started = asyncio.Event()

    async def wait_for_cancel(_device, _params):
        started.set()
        await asyncio.Event().wait()

    mock_aux_cloud_api.set_device_params.side_effect = wait_for_cancel
    command = asyncio.create_task(
        coordinator.async_set_device_params("device1", {target: 430, "new": 1})
    )
    await started.wait()
    coordinator._handle_websocket_updates((DeviceUpdate("device1", {target: 440}),))
    command.cancel()
    with pytest.raises(asyncio.CancelledError):
        await command
    assert coordinator.get_device_by_endpoint_id("device1")["params"] == {target: 440}


async def test_rapid_commands_ignore_only_recent_superseded_pushes(
    coordinator, mock_aux_cloud_api, monkeypatch
):
    """Delayed command pushes cannot replace the latest optimistic value."""
    now = 0.0
    monkeypatch.setattr(state_module, "monotonic", lambda: now)
    target = HP_HOT_WATER_TEMPERATURE_TARGET
    _seed(coordinator, [_device(params={target: 410})])

    await coordinator.async_set_device_params("device1", {target: 420})
    await coordinator.async_set_device_params("device1", {target: 430})

    coordinator._handle_websocket_updates((DeviceUpdate("device1", {target: 420}),))
    assert coordinator.get_device_by_endpoint_id("device1")["params"][target] == 430

    coordinator._handle_websocket_updates((DeviceUpdate("device1", {target: 440}),))
    assert coordinator.get_device_by_endpoint_id("device1")["params"][target] == 440
    coordinator._handle_websocket_updates((DeviceUpdate("device1", {target: 420}),))
    assert coordinator.get_device_by_endpoint_id("device1")["params"][target] == 440

    coordinator._handle_websocket_updates((DeviceUpdate("device1", {target: 430}),))
    coordinator._handle_websocket_updates((DeviceUpdate("device1", {target: 420}),))
    assert coordinator.get_device_by_endpoint_id("device1")["params"][target] == 420

    await coordinator.async_set_device_params("device1", {target: 430})
    await coordinator.async_set_device_params("device1", {target: 440})
    coordinator._handle_websocket_updates((DeviceUpdate("device1", {target: 430}),))
    assert coordinator.get_device_by_endpoint_id("device1")["params"][target] == 440

    now = 11.0
    coordinator._handle_websocket_updates((DeviceUpdate("device1", {target: 430}),))
    assert coordinator.get_device_by_endpoint_id("device1")["params"][target] == 430

    async def delayed_success(_device, _params):
        nonlocal now
        now += 11
        return {}

    mock_aux_cloud_api.set_device_params.side_effect = delayed_success
    await coordinator.async_set_device_params("device1", {target: 440})
    mock_aux_cloud_api.set_device_params.side_effect = None
    await coordinator.async_set_device_params("device1", {target: 450})
    coordinator._handle_websocket_updates((DeviceUpdate("device1", {target: 440}),))
    assert coordinator.get_device_by_endpoint_id("device1")["params"][target] == 450

    now = 31.0
    await coordinator.async_set_device_params("device1", {target: 460})
    now = 33.0
    coordinator._handle_websocket_updates((DeviceUpdate("device1", {target: 440}),))
    assert coordinator.get_device_by_endpoint_id("device1")["params"][target] == 440
