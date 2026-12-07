"""End-to-end tests against a mocked Atomberg API."""

from __future__ import annotations

from datetime import UTC, date, time
from zoneinfo import ZoneInfo

from homeassistant import config_entries
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.atomberg_intellon import sleep_window
from custom_components.atomberg_intellon.const import DOMAIN

from .conftest import BASE, DEV

DATA = {"api_key": "k", "refresh_token": "r"}


def _calls(mock, path):
    return [c for c in mock.mock_calls if c[1].path.endswith(path)]


async def _setup(hass: HomeAssistant) -> MockConfigEntry:
    entry = MockConfigEntry(domain=DOMAIN, data=DATA, unique_id="x")
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


async def test_config_flow(hass: HomeAssistant, api_mock) -> None:
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    assert result["type"] is FlowResultType.FORM
    result = await hass.config_entries.flow.async_configure(result["flow_id"], DATA)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"]["access_token"] == "acc"


async def test_config_flow_bad_auth(hass: HomeAssistant, aioclient_mock) -> None:
    aioclient_mock.get(
        f"{BASE}/get_access_token", status=401, json={"status": "Error", "message": "bad"}
    )
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(result["flow_id"], DATA)
    assert result["errors"] == {"base": "invalid_auth"}


async def test_entities(hass: HomeAssistant, api_mock) -> None:
    entry = await _setup(hass)

    assert hass.states.get("sensor.kitchen_purifier_input_tds").state == "412.0"
    assert hass.states.get("sensor.kitchen_purifier_tank_tds").state == "96.5"
    assert hass.states.get("sensor.kitchen_purifier_current_mode").state == "adaptive"
    choke = hass.states.get("sensor.kitchen_purifier_choking_faults")
    assert choke.state == "RO_CHOKE, POST_RO_CHOKE"
    assert choke.attributes["descriptions"][0] == "RO membrane choked"
    assert hass.states.get("sensor.kitchen_purifier_system_faults").state == "ok"
    assert hass.states.get("sensor.kitchen_purifier_water_saved").state == "1284.5"
    assert hass.states.get("binary_sensor.kitchen_purifier_filter_choked").state == "on"
    assert hass.states.get("binary_sensor.kitchen_purifier_valve_fault").state == "off"
    assert hass.states.get("binary_sensor.kitchen_purifier_system_problem").state == "off"
    assert hass.states.get("select.kitchen_purifier_purification_mode").state == "adaptive"
    assert hass.states.get("select.kitchen_purifier_fallback_mode").state == "tastetune_75_125"
    assert hass.states.get("number.kitchen_purifier_tds_threshold").state == "180"
    assert hass.states.get("switch.kitchen_purifier_sleep_window").state == "on"
    assert hass.states.get("switch.kitchen_purifier_display_idle_sleep").state == "off"
    # Fans are ignored.
    assert not [s for s in hass.states.async_entity_ids() if "bedroom" in s]

    # Quota: setup used token + device list + state + analytics = 4 calls.
    assert len(api_mock.mock_calls) == 4
    # Access token was cached into the entry.
    assert entry.data["access_token"] == "acc"


async def test_commands(hass: HomeAssistant, api_mock) -> None:
    await _setup(hass)

    await hass.services.async_call(
        "select",
        "select_option",
        {"entity_id": "select.kitchen_purifier_purification_mode", "option": "vacay"},
        blocking=True,
    )
    sent = _calls(api_mock, "send_command")
    assert sent[-1][2] == {"device_id": DEV, "command": {"mode": 10}}
    # Optimistic update, no extra poll.
    assert hass.states.get("select.kitchen_purifier_purification_mode").state == "vacay"
    assert len(_calls(api_mock, "get_device_state")) == 1

    await hass.services.async_call(
        "number",
        "set_value",
        {"entity_id": "number.kitchen_purifier_tds_threshold", "value": 220},
        blocking=True,
    )
    assert _calls(api_mock, "send_command")[-1][2]["command"] == {"tds_threshold": 220}

    await hass.services.async_call(
        "switch", "turn_off", {"entity_id": "switch.kitchen_purifier_sleep_window"}, blocking=True
    )
    assert _calls(api_mock, "send_command")[-1][2]["command"] == {"sleep_mode": 0}

    await hass.services.async_call(
        "switch", "turn_on", {"entity_id": "switch.kitchen_purifier_sleep_window"}, blocking=True
    )
    assert _calls(api_mock, "send_command")[-1][2]["command"] == {
        "sleep_mode": 1,
        "start_utc": 63000,
        "stop_utc": 88200,
    }


def test_sleep_window_roundtrip() -> None:
    ist = ZoneInfo("Asia/Kolkata")
    d = date(2026, 12, 7)
    # 23:00 IST = 17:30 UTC = 63000 s
    assert sleep_window.to_api(time(23, 0), ist, d) == 63000
    assert sleep_window.from_api(63000, ist, d) == time(23, 0)
    # Raw epoch values work too (only time of day is used).
    assert sleep_window.from_api(1767304800, UTC, d) == time(22, 0)
    assert sleep_window.from_api(None, ist) is None
