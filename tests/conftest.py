"""Fixtures."""

from __future__ import annotations

import pytest

pytest_plugins = "pytest_homeassistant_custom_component"

BASE = "https://api.developer.atomberg-iot.com/v2"
DEV = "a0764ee4210c"

DEVICES = {
    "status": "Success",
    "message": {
        "devices_list": [
            {
                "device_id": "6867258b9d78",
                "name": "Bedroom Fan",
                "series": "I1",
                "device_type": "fan",
                "supported_commands": [],
            },
            {
                "device_id": DEV,
                "name": "Kitchen Purifier",
                "series": "W2",
                "model": "Intellon",
                "room": "Kitchen",
                "device_type": "water_purifier",
                "supported_commands": [],
            },
        ]
    },
}

STATE = {
    "status": "Success",
    "message": {
        "device_state": [
            {
                "device_id": DEV,
                "is_online": True,
                "ts_epoch_seconds": 1765000000,
                "mode": 1,
                "fallback_mode": 3,
                "idle_sleep": 0,
                "tds_threshold": 180,
                "sleep_mode": 1,
                "start_utc": 63000,
                "stop_utc": 88200,
                "input_tds": 412.0,
                "tank_tds": 96.5,
                "choking_faults": {
                    "raw": 9,
                    "healthy": False,
                    "codes": ["RO_CHOKE", "POST_RO_CHOKE"],
                    "descriptions": ["RO membrane choked", "Post-RO / common path choked"],
                    "filter_choke": True,
                    "sv_fault": False,
                    "unknown_bits": 0,
                },
                "system_faults": {
                    "raw": 0,
                    "healthy": True,
                    "codes": [],
                    "descriptions": [],
                    "unknown_bits": 0,
                },
            }
        ]
    },
}

ANALYTICS = {
    "status": "Success",
    "message": {
        "device_state": [{"device_id": DEV, "water_saved_liters": 1284.5, "uv_runtime_hours": 219}]
    },
}


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    yield


@pytest.fixture
def api_mock(aioclient_mock):
    aioclient_mock.get(
        f"{BASE}/get_access_token",
        json={"status": "Success", "message": {"access_token": "acc"}},
    )
    aioclient_mock.get(f"{BASE}/get_list_of_devices", json=DEVICES)
    aioclient_mock.get(f"{BASE}/get_device_state", json=STATE)
    aioclient_mock.get(f"{BASE}/get_device_analytics", json=ANALYTICS)
    aioclient_mock.post(f"{BASE}/send_command", json={"status": "Success", "message": "ok"})
    return aioclient_mock
