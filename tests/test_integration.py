"""End-to-end tests against a mocked Atomberg API."""

from __future__ import annotations

from datetime import UTC, date, time
from zoneinfo import ZoneInfo

from homeassistant import config_entries
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.atomberg_home import sleep_window
from custom_components.atomberg_home.const import DOMAIN

from .conftest import BASE, DEV, FAN, LOCK

DATA = {"api_key": "k", "refresh_token": "r"}


def _calls(mock, path):
    return [c for c in mock.mock_calls if c[1].path.endswith(path)]


async def _setup(hass: HomeAssistant) -> MockConfigEntry:
    entry = MockConfigEntry(
        domain=DOMAIN, data=DATA, unique_id="x", options={"local_udp": False}
    )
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
        f"{BASE}/get_access_token",
        status=401,
        json={"status": "Error", "message": "bad"},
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
    assert (
        hass.states.get("binary_sensor.kitchen_purifier_system_problem").state == "off"
    )
    assert (
        hass.states.get("select.kitchen_purifier_purification_mode").state == "adaptive"
    )
    assert (
        hass.states.get("select.kitchen_purifier_fallback_mode").state
        == "tastetune_75_125"
    )
    assert hass.states.get("number.kitchen_purifier_tds_threshold").state == "180"
    assert hass.states.get("switch.kitchen_purifier_sleep_window").state == "on"
    assert hass.states.get("switch.kitchen_purifier_display_idle_sleep").state == "off"

    # Quota: setup used token + device list + state + analytics = 4 calls (all devices).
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
        "switch",
        "turn_off",
        {"entity_id": "switch.kitchen_purifier_sleep_window"},
        blocking=True,
    )
    assert _calls(api_mock, "send_command")[-1][2]["command"] == {"sleep_mode": 0}

    await hass.services.async_call(
        "switch",
        "turn_on",
        {"entity_id": "switch.kitchen_purifier_sleep_window"},
        blocking=True,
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


async def test_fan_and_lock(hass: HomeAssistant, api_mock) -> None:
    await _setup(hass)
    fan = hass.states.get("fan.bedroom_fan")
    assert fan.state == "on"
    assert fan.attributes["percentage"] == 66  # speed 4 of 6
    light = hass.states.get("light.bedroom_fan_light")
    assert light.state == "on"
    assert light.attributes["color_temp_kelvin"] == 6500
    assert light.attributes["brightness"] == 204
    assert hass.states.get("select.bedroom_fan_timer").state == "1h"
    assert hass.states.get("sensor.bedroom_fan_timer_remaining").state == "48"
    assert hass.states.get("sensor.bedroom_fan_energy").state == "41.2"

    await hass.services.async_call(
        "fan",
        "set_percentage",
        {"entity_id": "fan.bedroom_fan", "percentage": 100},
        blocking=True,
    )
    assert _calls(api_mock, "send_command")[-1][2] == {
        "device_id": FAN,
        "command": {"speed": 6},
    }
    await hass.services.async_call(
        "light",
        "turn_on",
        {
            "entity_id": "light.bedroom_fan_light",
            "color_temp_kelvin": 3900,
            "brightness_pct": 50,
        },
        blocking=True,
    )
    assert _calls(api_mock, "send_command")[-1][2]["command"] == {
        "brightness": 50,
        "light_mode": "daylight",
    }
    await hass.services.async_call(
        "select",
        "select_option",
        {"entity_id": "select.bedroom_fan_timer", "option": "6h"},
        blocking=True,
    )
    assert _calls(api_mock, "send_command")[-1][2]["command"] == {"timer": 4}
    assert hass.states.get("sensor.bedroom_fan_timer_remaining").state == "360"

    # Lock
    assert hass.states.get("sensor.front_door_battery").state == "87"
    assert hass.states.get("sensor.front_door_unlocks").state == "412"
    assert hass.states.get("binary_sensor.front_door_auto_lock").state == "on"
    await hass.services.async_call(
        "button",
        "press",
        {"entity_id": "button.front_door_create_guest_pin"},
        blocking=True,
    )
    pin = _calls(api_mock, "get_lock_dynamic_pin")[-1]
    assert pin[2] == {"device_id": LOCK}
    from homeassistant.components import persistent_notification as pn

    texts = [n["message"] for n in pn._async_get_or_create_notifications(hass).values()]
    assert any("0482913455" in t for t in texts)

    from homeassistant.helpers import device_registry as dr

    dev = dr.async_get(hass).async_get_device(identifiers={(DOMAIN, LOCK)})
    resp = await hass.services.async_call(
        DOMAIN,
        "create_guest_pin",
        {"device_id": dev.id},
        blocking=True,
        return_response=True,
    )
    assert resp["pin"] == "0482913455"


def test_local_udp_decoding() -> None:
    from custom_components.atomberg_home.local import LocalFans

    got = []
    lf = LocalFans(lambda d, s: got.append((d, s)))
    lf.handle(b"6867258b9d78I1", "192.168.0.50")
    assert lf.ip_for("6867258B9D78") == "192.168.0.50"
    # power on (0x10), led (0x20), speed 3, brightness 60 (0x3C00), cool (0x08) + warm (0x8000)
    value = 0x10 | 0x20 | 3 | (60 << 8) | 0x08 | 0x8000
    payload = (
        '{"device_id":"6867258b9d78","message_id":"m1","state_string":"%d,1,B,END"}'
        % value
    )
    lf.handle(payload.encode().hex().encode(), "192.168.0.50")
    lf.handle(payload.encode().hex().encode(), "192.168.0.50")  # duplicate ignored
    assert len(got) == 1
    dev, st = got[0]
    assert dev == "6867258b9d78"
    assert st["power"] and st["led"] and not st["sleep_mode"]
    assert st["last_recorded_speed"] == 3
    assert st["last_recorded_brightness"] == 60
    assert st["last_recorded_color"] == "daylight"


async def test_fan_command_goes_local_when_seen(hass: HomeAssistant, api_mock) -> None:
    entry = await _setup(hass)
    coordinator = entry.runtime_data
    from custom_components.atomberg_home.local import LocalFans

    sent = []

    class FakeTransport:
        def sendto(self, data, addr):
            sent.append((data, addr))

    coordinator.local = LocalFans(coordinator._on_local_state)
    coordinator.local._transport = FakeTransport()
    coordinator.local.handle(b"6867258b9d78I1", "192.168.0.50")
    before = len(_calls(api_mock, "send_command"))
    await hass.services.async_call(
        "fan", "turn_off", {"entity_id": "fan.bedroom_fan"}, blocking=True
    )
    assert sent == [(b'{"power": false}', ("192.168.0.50", 5600))]
    assert len(_calls(api_mock, "send_command")) == before  # no cloud call, no quota
    assert hass.states.get("fan.bedroom_fan").state == "off"

    # A UDP state broadcast updates HA immediately.
    value = 0x10 | 0x20 | 2
    msg = (
        '{"device_id":"6867258b9d78","message_id":"x","state_string":"%d,END"}' % value
    )
    coordinator.local.handle(msg.encode().hex().encode(), "192.168.0.50")
    await hass.async_block_till_done()
    assert hass.states.get("fan.bedroom_fan").state == "on"
    assert hass.states.get("fan.bedroom_fan").attributes["percentage"] == 33


def _purifier_state_string(bypass: int = 0) -> str:
    vals = ["0"] * 61
    vals[5] = "1"  # mode ADAPTIVE
    vals[6] = "212"  # input TDS
    vals[8] = "48"  # tank TDS
    vals[16] = "600000"
    vals[19] = "1555100"  # lifetime mL
    vals[26] = "143640"  # UV seconds -> 39.9 h
    vals[44] = "933613"
    vals[45] = str(bypass)
    return ",".join(vals)


def test_local_purifier_decoding() -> None:
    from custom_components.atomberg_home.local import LocalDevices

    got = []
    ld = LocalDevices(lambda d, s: got.append((d, s)), purifiers={"A0764EE4210C"})
    msg = '{"device_id":"a0764ee4210c","message_id":"p1","state_string":"%s"}' % (
        _purifier_state_string(1)
    )
    ld.handle(msg.encode().hex().encode(), "192.168.0.149")
    noise = '{"device_id":"a0764ee4210c","message_id":"p2","state_string":"No command detected in the message"}'
    ld.handle(noise.encode().hex().encode(), "192.168.0.149")
    assert len(got) == 1
    st = got[0][1]
    assert st["bypass_water_check"] is True
    assert st["mode"] == 1 and st["input_tds"] == 212 and st["tank_tds"] == 48
    assert st["local_uv_runtime_hours"] == 39.9
    assert st["local_lifetime_liters"] == 1555.1
    assert st["local_water_saved_liters"] == round(
        (3 * 600000 + 1.5 * 933613) / 1000, 2
    )


async def test_skip_flow_check_local(hass: HomeAssistant, api_mock) -> None:
    from unittest.mock import patch

    from custom_components.atomberg_home.local import LocalDevices

    sent = []

    class FakeTransport:
        def sendto(self, data, addr):
            sent.append((data, addr))

        def close(self):
            pass

    async def fake_start(self, port=5625):
        self._transport = FakeTransport()

    entry = MockConfigEntry(
        domain=DOMAIN, data=DATA, unique_id="x", options={"local_udp": True}
    )
    entry.add_to_hass(hass)
    with patch.object(LocalDevices, "start", fake_start):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
    coordinator = entry.runtime_data
    sw = "switch.kitchen_purifier_skip_flow_check"
    assert hass.states.get(sw).state == "unavailable"  # not heard on the LAN yet

    msg = '{"device_id":"%s","message_id":"q1","state_string":"%s"}' % (
        DEV,
        _purifier_state_string(0),
    )
    coordinator.local.handle(msg.encode().hex().encode(), "192.168.0.149")
    await hass.async_block_till_done()
    assert hass.states.get(sw).state == "off"
    assert (
        hass.states.get("sensor.kitchen_purifier_lifetime_water_consumption").state
        == "1555.1"
    )
    assert hass.states.get("sensor.kitchen_purifier_uv_lamp_runtime").state == "39.9"

    before = len(_calls(api_mock, "send_command"))
    await hass.services.async_call(
        "switch", "turn_on", {"entity_id": sw}, blocking=True
    )
    assert sent == [(b'{"bypass_water_check": true}', ("192.168.0.149", 5600))]
    assert len(_calls(api_mock, "send_command")) == before  # never goes to the cloud
    assert hass.states.get(sw).state == "on"

    # A cloud poll must not wipe the local-only value.
    await coordinator.async_refresh()
    await hass.async_block_till_done()
    assert hass.states.get(sw).state == "on"
