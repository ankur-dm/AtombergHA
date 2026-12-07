"""Fixtures."""

from __future__ import annotations

import pytest

pytest_plugins = "pytest_homeassistant_custom_component"

BASE = "https://api.developer.atomberg-iot.com/v2"
DEV = "a0764ee4210c"
FAN = "6867258b9d78"
LOCK = "aabbccddee01"

DEVICES = {
    "status": "Success",
    "message": {
        "devices_list": [
            {
                "device_id": FAN,
                "name": "Bedroom Fan",
                "series": "I1",
                "model": "Aris Starlight",
                "room": "Bedroom",
                "device_type": "fan",
                "supported_commands": [
                    {"command": c, "accepts": ""}
                    for c in [
                        "power",
                        "speed",
                        "speedDelta",
                        "sleep",
                        "timer",
                        "led",
                        "brightness",
                        "brightnessDelta",
                        "light_mode",
                    ]
                ],
            },
            {
                "device_id": LOCK,
                "name": "Front Door",
                "series": "G1",
                "model": "Cypheo Elite",
                "device_type": "lock",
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
                "device_id": FAN,
                "series": "I1",
                "power": True,
                "last_recorded_speed": 4,
                "sleep_mode": False,
                "led": True,
                "is_online": True,
                "timer_hours": 1,
                "timer_time_elapsed_mins": 12,
                "ts_epoch_seconds": 1756200000,
                "last_recorded_brightness": 80,
                "last_recorded_color": "cool",
            },
            {
                "device_id": LOCK,
                "series": "G1",
                "is_online": True,
                "battery": 87,
                "last_battery_time": 1765000000,
                "esp_fw_version": "1.0.6",
                "n_unlocks": 412,
                "settings": {
                    "door_auto_lock": True,
                    "door_auto_lock_timer": 10,
                    "passage_mode": False,
                    "volume": 2,
                    "child_lock": False,
                },
            },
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
                    "descriptions": [
                        "RO membrane choked",
                        "Post-RO / common path choked",
                    ],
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
            },
        ]
    },
}

ANALYTICS = {
    "status": "Success",
    "message": {
        "device_state": [
            {"device_id": DEV, "water_saved_liters": 1284.5, "uv_runtime_hours": 219},
            {"device_id": FAN, "power_consumption": 41.2, "runtime": 613.5},
        ]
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
    aioclient_mock.post(
        f"{BASE}/send_command", json={"status": "Success", "message": "ok"}
    )
    aioclient_mock.post(
        f"{BASE}/get_lock_dynamic_pin",
        json={
            "status": "Success",
            "message": {
                "data": {
                    "otp": "0482913455",
                    "validStartTime": 1767304800,
                    "validEndTime": 1767305700,
                }
            },
        },
    )
    return aioclient_mock
